"""Draft writer. Evidence is selected in code; the writer (model or template) only arranges it.

Graph (LangGraph, because this loop really is a graph):

    select -> write -> validate --ok--------------------------> done
                 ^        |--fail, attempts left, model up--> write (with the failure reasons)
                 |        '--fail, no attempts / no model---> template -> validate -> done
    planner said "light": select -> template -> validate -> done

The template is not a lesser path: it passes the same validators, and it is what runs when no
model is installed, so the whole product works on any laptop.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from . import config, db, llm
from .matching import THEME_LABEL
from .research import is_marketing
from .validation import footer_lines, validate
from .vocab import themes_in

MAX_ATTEMPTS = 3   # one attempt and at most two rewrites


class DraftState(TypedDict, total=False):
    person: dict
    startup: dict
    kernel: dict
    voice: dict
    depth: str
    claims: list[dict]
    question: str
    close: str
    entities: list[str]
    attempts: int
    subject: str
    body: str
    origin: str
    report: dict
    failures: list[str]
    runs: list[dict]
    t0: float
    pitch: bool


def _first_name(name: str) -> str:
    if not name or name.lower().startswith("hiring team"):     # a hiring inbox from an HN post
        return "there"
    return name.split()[0].lower()


def select_claims(con: sqlite3.Connection, person: dict, startup: dict, kernel: dict, pv_id: int,
                  ranked: dict | None) -> list[dict]:
    """Pick 1-2 facts about them and up to 2 of my projects that fit. Each claim gets an id."""
    claims: list[dict] = []
    s_facts = db.rows(con, "SELECT * FROM facts WHERE startup_id=?", startup["id"])
    product = next((f for f in s_facts if f["kind"] == "product"), None)
    if product:
        claims.append({"id": f"t{product['id']}", "side": "them", "kind": "product", "text": product["text"],
                       "phrasing": f"{startup['name'].lower()} is building {startup['subject_topic']}",
                       "url": product["source_url"], "excerpt": product["excerpt"],
                       "note": "paraphrase of the company's own description"})
    # one founder-side fact if the ranker found a shared school or employer
    for comp in (ranked or {}).get("components", []):
        if comp["key"] in ("education_place", "shared_org") and comp["points"] > 0:
            for ev in comp["evidence"]:
                f = db.one(con, "SELECT * FROM facts WHERE id=?", ev["fact_id"])
                if f and ev["side"] == "them":
                    claims.append({"id": f"t{f['id']}", "side": "them", "kind": f["kind"], "text": f["text"],
                                   "phrasing": f"you were at {f['phrasing']} too" if f["kind"] == "past_company"
                                   else f"you studied at {f['phrasing']} too", "url": f["source_url"], "excerpt": f["excerpt"]})
                elif f and ev["side"] == "me":
                    claims.append({"id": f"m{f['id']}", "side": "me", "kind": f["kind"], "text": f["text"],
                                   "phrasing": f["phrasing"], "url": f["source_url"], "source": f["source_ref"]})
    # my projects: the ones the ranker cited for this match first (so the email gives the same reason as
    # the score), then by how many of their themes each one shares
    themes = set(db.unj(startup["themes_json"]))
    projects = db.rows(con, "SELECT * FROM facts WHERE profile_version_id=? AND kind='project'", pv_id)
    skills = next((c for c in (ranked or {}).get("components", []) if c["key"] == "skills_stack"), {})
    cited = [e["fact_id"] for e in skills.get("evidence", []) if e["side"] == "me"]
    projects.sort(key=lambda p: (cited.index(p["id"]) if p["id"] in cited else len(cited),
                                 -len(themes & set(db.unj(p["themes_json"])) - {"llm"}), p["id"]))
    for p in projects[:2]:
        if not (themes & set(db.unj(p["themes_json"]))) and len(claims) > 1:
            continue
        claims.append({"id": f"m{p['id']}", "side": "me", "kind": "project", "text": p["text"], "phrasing": p["phrasing"],
                       "url": p["source_url"], "source": p["source_ref"],
                       "themes": sorted(themes & set(db.unj(p["themes_json"])))})
    return claims


URL = re.compile(r"https?://\S+")


def normalize_style(text: str) -> str:
    """Voice rules that are pure style: lowercase outside links, no dashes as punctuation. Facts are untouched."""
    parts = URL.split(text)
    urls = URL.findall(text)
    parts = [re.sub(r"\s*[—–]\s*|\s+-\s+", ", ", p).lower() for p in parts]
    out = parts[0]
    for u, p in zip(urls, parts[1:]):
        out += u + p
    return re.sub(r",\s*,", ",", out)


CLAIM_ID = re.compile(r"\[?\b(?:r[sco]\d+|m\d+|S\d+|M\d+|t\d+)\b\]?:?\s*")


def _sentence(t: str) -> str:
    t = normalize_style(CLAIM_ID.sub("", t.strip()))
    t = re.sub(r"\s+([.,!?;:])", r"\1", t).strip()       # "cameras ." -> "cameras."
    return t if not t or t[-1] in ".?!" else t + "."


def _offer_line(t: str) -> str:
    t = _sentence(t)
    return t if re.match(r"(i|i'd|i'm|i could|one thing)\b", t) else f"one thing i could take on: {t}"


def proof_line(claims: list[dict], pid: str | None = None) -> str:
    """The proof sentence is never written by the model: it is your confirmed project fact, word for word."""
    projects = [c for c in claims if c["kind"] == "project"]
    offer = next((c for c in claims if c["kind"] == "offer"), None)
    p = next((c for c in projects if c["id"] == pid), None) or         next((c for c in projects if offer and c["id"] == offer.get("proof_id")), None) or (projects[0] if projects else None)
    if not p:
        return ""
    return f"{p['phrasing']} ({p['url']})." if p.get("url") else p["phrasing"] + "."


def render_pitch(state: DraftState) -> tuple[str, str]:
    s, k, v = state["startup"], state["kernel"], state["voice"]
    claims = state["claims"]
    signal = next((c for c in claims if c["kind"] == "signal" and not is_marketing(c["phrasing"])), None)
    product = next((c for c in claims if c["kind"] == "product"), None)
    offer = next((c for c in claims if c["kind"] == "offer"), None)
    projects = [c for c in claims if c["kind"] == "project"]
    lines = [f"hi {_first_name(state['person']['name'])},", ""]
    obs = (signal or product or {}).get("phrasing", "")
    lines.append(normalize_style(obs.rstrip(".") + ".") if obs else "")
    if offer:
        lines += ["", _offer_line(offer["phrasing"])]
    if projects:
        lines += ["", proof_line(claims)]
    lines += ["", state["close"], ""] + footer_lines(k, v)
    return f"a question about {s['subject_topic']}".lower(), "\n".join(lines)


def render_template(state: DraftState) -> tuple[str, str]:
    if state.get("pitch"):
        return render_pitch(state)
    s, k, v = state["startup"], state["kernel"], state["voice"]
    them = [c for c in state["claims"] if c["side"] == "them"]
    projects = [c for c in state["claims"] if c["kind"] == "project"]
    lines = [f"hi {_first_name(state['person']['name'])},", ""]
    opener = f"{them[0]['phrasing']}." if them else ""
    extra = next((c for c in them[1:]), None)
    if extra:
        opener += f" {extra['phrasing']}."
    lines.append(f"{opener} {state['question']}".strip())
    if projects:
        parts = [f"{p['phrasing']} ({p['url']})" if p.get("url") else p["phrasing"] for p in projects]
        second = (" and " + parts[1][2:]) if len(parts) > 1 else ""      # "i worked on x" -> "and worked on x"
        lines += ["", parts[0] + second + "."]
    lines += ["", state["close"], ""] + footer_lines(k, v)
    subject = f"a question about {s['subject_topic']}".lower()
    return subject, "\n".join(lines)


def _pitch_prompt(state: DraftState) -> tuple[str, str, dict]:
    k = state["kernel"]
    label = {"them": "about them", "me": "about me"}
    claims = "\n".join(f"- [{c['id']}] ({label[c['side']]}, {c['kind']}) {c['phrasing']}"
                       + (f" link: {c['url']}" if c['side'] == 'me' and c.get('url') and c['kind'] == 'project' else "")
                       for c in state["claims"])
    system = ("you write short, specific cold emails from a student engineer to a startup founder. all lowercase except "
              "links. no dashes. no buzzwords, no flattery. never state a fact that is not in the list. use links exactly as given.")
    prompt = (f"sender: {k.get('name')}. writing to {state['person']['name']} ({state['person']['role']}) at "
              f"{state['startup']['name']}.\n\nfacts you may use (and nothing else):\n{claims}\n\n"
              "write three short parts:\n"
              "1. observation: one sentence, in your own words, about something they built (use a 'signal' or 'product' fact "
              "about them). never repeat their marketing: no percentages, speedups, customer logos or 'trusted by' lines.\n"
              "2. offer: one or two sentences naming a concrete thing you would build or improve for them, from an 'offer' fact, "
              "tied to the challenge it helps.\n"
              "3. proof_project: the id of the 'project' fact that best backs your offer (just the id, e.g. m12).\n"
              "subject: 'a question about ...' naming their problem in a few words.\n"
              f"the email ends with: \"{state['close']}\" (do not write it yourself). keep the observation and offer under 55 words together.")
    if state.get("failures"):
        prompt += "\n\nyour last draft failed these checks, fix them:\n- " + "\n- ".join(state["failures"])
    schema = {"type": "object", "properties": {"subject": {"type": "string"}, "observation": {"type": "string"},
                                               "offer": {"type": "string"}, "proof_project": {"type": "string"}},
              "required": ["subject", "observation", "offer", "proof_project"]}
    return system, prompt, schema


def _prompt(state: DraftState) -> tuple[str, str, dict]:
    if state.get("pitch"):
        return _pitch_prompt(state)
    k = state["kernel"]
    claims = "\n".join(f"- [{c['id']}] ({'about them' if c['side'] == 'them' else 'about me'}) {c['phrasing']}"
                       + (f" link: {c['url']}" if c['side'] == 'me' and c.get('url') else "") for c in state["claims"])
    system = ("you write short cold emails for one person. rules: all lowercase except links; under 80 words; no dashes "
              "as punctuation; no buzzwords; never state a fact that is not in the list; use each link exactly as given.")
    prompt = (f"sender: {k.get('name')}. writing to {state['person']['name']} ({state['person']['role']}) "
              f"at {state['startup']['name']}.\n\nfacts you may use (and nothing else):\n{claims}\n\n"
              f"open by observing their product (use an 'about them' fact), then ask this question: "
              f"\"{state['question']}\"\nthen one short proof sentence using 1 or 2 'about me' facts with their links.\n"
              f"close with: \"{state['close']}\"\nsubject: a frank 'a question about ...' line about their problem.")
    if state.get("failures"):
        prompt += "\n\nyour last draft failed these checks, fix them:\n- " + "\n- ".join(state["failures"])
    schema = {"type": "object", "properties": {"subject": {"type": "string"}, "opening": {"type": "string"},
                                               "proof": {"type": "string"}},
              "required": ["subject", "opening", "proof"]}
    return system, prompt, schema


# --- graph nodes ----------------------------------------------------------------------------------
def node_write(state: DraftState) -> DraftState:
    system, prompt, schema = _prompt(state)
    out, run = llm.generate_json(prompt, schema, step="draft", system=system, timeout=config.DRAFT_TIME_BUDGET_S)
    run["depth"] = state["depth"]
    state["runs"].append(run)
    state["attempts"] = state.get("attempts", 0) + 1
    if not out:
        state["origin"] = "model_failed"
        return state
    if state.get("pitch"):
        parts = [_sentence(str(out.get("observation", ""))), _offer_line(str(out.get("offer", ""))),
                 proof_line(state["claims"], str(out.get("proof_project", "")).strip())]
        lines = [f"hi {_first_name(state['person']['name'])},", ""]
        for p in parts:
            if p:
                lines += [p, ""]
        body = "\n".join(lines + [state["close"], ""] + footer_lines(state["kernel"], state["voice"]))
        state.update(subject=normalize_style(out["subject"].strip()), body=body, origin="model")
        return state
    body = "\n".join([f"hi {_first_name(state['person']['name'])},", "", out["opening"].strip() + " " + state["question"],
                      "", out["proof"].strip(), "", state["close"], ""] + footer_lines(state["kernel"], state["voice"]))
    state.update(subject=out["subject"].strip().lower(), body=body, origin="model")
    return state


def node_template(state: DraftState) -> DraftState:
    t0 = time.time()
    subject, body = render_template(state)
    state.update(subject=subject, body=body, origin="template")
    state["runs"].append({"step": "draft", "model": "deterministic", "depth": state["depth"], "ok": 1,
                          "prompt": "template: greeting / observation from 'them' claim / their hard question / "
                                    "proof from 'me' project claims with links / close / footer",
                          "output": body, "seconds": round(time.time() - t0, 4),
                          "note": "template after model attempts" if state.get("attempts") else "template (planner or no model)"})
    return state


def link_strength(claims: list[dict], startup: dict) -> dict:
    """How strong the personal reason is. Every sentence can be sourced while the reason to write is still weak, and the
    draft must say which: strong when something you built shares their work, thin when it rests on a job title or nothing."""
    themes = set(db.unj(startup.get("themes_json"))) - {"llm"}
    mine = [c for c in claims if c["side"] == "me" and c["kind"] == "project"]
    shared = sorted({t for c in mine for t in (c.get("themes") or themes_in(c.get("text") or "")) if t in themes})
    backed_offer = any(c["kind"] == "offer" and c.get("proof_id") for c in claims)
    if shared or backed_offer:
        return {"level": "strong", "shared": shared,
                "why": f"your project shares {', '.join(shared)} with what they build" if shared else "your offer is backed by a project of yours"}
    if mine:
        return {"level": "thin", "shared": [], "why": "every line is sourced, but none of your projects overlaps what they build"}
    return {"level": "thin", "shared": [], "why": "every line is sourced, but nothing you built is in this email"}


def node_validate(state: DraftState) -> DraftState:
    if state.get("origin") == "model_failed":
        state["report"] = {"ok": False, "errors": [{"code": "model", "message": "model call failed"}]}
        return state
    rep = validate(state["subject"], state["body"], state["claims"], state["kernel"], state["voice"], state["entities"])
    rep["link"] = link_strength(state["claims"], state["startup"])
    if rep["link"]["level"] == "thin":
        rep["warnings"].append({"code": "thin_link", "message": rep["link"]["why"]})
    if is_marketing(state["body"].split("\n\n")[1] if "\n\n" in state["body"] else ""):
        rep["errors"].append({"code": "marketing", "message": "the opening repeats their marketing copy; say what they built instead"})
        rep["ok"] = False
    state["report"] = rep
    state["failures"] = [e["message"] for e in rep["errors"]] + [w["message"] for w in rep["warnings"] if w["code"] == "unsupported"]
    if state["runs"]:
        state["runs"][-1]["note"] = (state["runs"][-1].get("note") or "") + f"; validation {'passed' if rep['ok'] else 'failed: ' + '; '.join(state['failures'][:3])}"
    return state


def route_start(state: DraftState) -> str:
    return "write" if state["depth"] == "full" and llm.available() else "template"


def route_after_validate(state: DraftState) -> str:
    if state["report"].get("ok") or state.get("origin") == "template":
        return "done"
    if state.get("attempts", 0) < MAX_ATTEMPTS and time.time() - state["t0"] < config.DRAFT_TIME_BUDGET_S * 2:
        return "write"
    return "template"


def build_graph():
    g = StateGraph(DraftState)
    g.add_node("write", node_write)
    g.add_node("template", node_template)
    g.add_node("validate", node_validate)
    g.set_conditional_entry_point(route_start, {"write": "write", "template": "template"})
    g.add_edge("write", "validate")
    g.add_edge("template", "validate")
    g.add_conditional_edges("validate", route_after_validate, {"done": END, "write": "write", "template": "template"})
    return g.compile()


GRAPH = build_graph()


def known_entities(con: sqlite3.Connection, kernel: dict) -> list[str]:
    names = [r["name"] for r in db.rows(con, "SELECT name FROM startups")]
    names += [r["name"] for r in db.rows(con, "SELECT name FROM people")]
    names += [p.get("name", "") for p in kernel.get("projects", [])]
    names += [e.get("company", "") for e in kernel.get("experience", [])]
    return sorted({n for n in names if n and len(n) > 3})


def write_draft(con: sqlite3.Connection, person: dict, startup: dict, kernel: dict, pv_id: int,
                ranked: dict | None, depth: str | None = None, research_claims: list[dict] | None = None) -> dict[str, Any]:
    voice = config.voice()
    closes = voice.get("close_questions") or ["would a short call next week be useful?"]
    state: DraftState = {
        "person": person, "startup": startup, "kernel": kernel, "voice": voice,
        "depth": depth or (ranked or {}).get("plan", {}).get("depth", "light"),
        "claims": select_claims(con, person, startup, kernel, pv_id, ranked) + (research_claims or []),
        "pitch": bool(research_claims),
        "question": startup["hard_question"], "close": closes[person["id"] % len(closes)],
        "entities": known_entities(con, kernel), "attempts": 0, "runs": [], "t0": time.time(),
    }
    final = GRAPH.invoke(state)
    return {"subject": final["subject"], "body": final["body"], "origin": final["origin"],
            "claims": final["claims"], "report": final["report"], "runs": final["runs"],
            "depth": state["depth"], "attempts": final.get("attempts", 0)}


def body_hash(subject: str, body: str) -> str:
    return hashlib.sha256((subject + "\n" + body).encode()).hexdigest()[:16]
