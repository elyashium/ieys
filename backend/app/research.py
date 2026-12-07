"""Product research: what a startup builds, what is hard for them, and what I could offer. Every point cites a source.

Steps (a small agent with fixed tools, not an open loop):
  1. gather   their own pages from sources.json, the YC listing, and up to 3 more pages from their site
              (product, docs, blog, changelog, pricing...) through the polite fetcher; GitHub org repos if linked
  2. snippet  split into numbered snippets [S1..Sn], keep the ones closest to their product and my skills
  3. think    the model writes a brief: product, customers, signals, challenges, offers. Each item must cite
              a snippet id (theirs) and, for offers, one of my fact ids [M1..Mk]
  4. check    items with a missing or unknown citation are dropped, not repaired
Without a model, step 3 is a deterministic brief from the YC description, my hard question and theme overlap.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time

import httpx

from . import config, db, llm
from .vocab import themes_in
from .web import UA, PoliteFetcher, links_in, visible_text

MORE = re.compile(r"product|platform|feature|solution|use-?case|docs|documentation|blog|changelog|pricing|customer|case-stud|how-it-works|api", re.I)
SKIP = re.compile(r"login|signin|sign-in|signup|register|privacy|terms|legal|cookie|status|careers|jobs", re.I)
_SOURCES: dict | None = None
# Homepage copy that sells, rather than says what they build: "90% faster", "trusted by fortune 500", "10x".
# A cold email that opens by repeating it reads as pasted, so these never become signals.
MARKETING = re.compile(r"\d+(?:\.\d+)?\s*%|\b\d+(?:\.\d+)?\s*x\b|\bx\s*\d+\b|fortune\s*\d+|trusted by|loved by|used by (?:over|more)|"
                       r"\bworld'?s (?:first|best|leading|fastest)|#\s*1\b|\bthe leading\b|best[- ]in[- ]class|industry[- ]leading|"
                       r"cutting[- ]edge|state[- ]of[- ]the[- ]art|revolutioni[sz]|\bseamless|supercharge|game[- ]chang", re.I)


def is_marketing(text: str) -> bool:
    return bool(MARKETING.search(text or ""))


def _work_words(t: str) -> set[str]:
    """Words that say what a project or an offer is about (tools, domains), not glue words."""
    stop = {"built", "build", "worked", "work", "with", "that", "this", "from", "their", "they", "your", "could", "would",
            "using", "used", "into", "more", "small", "first", "month", "help", "make", "add", "adding", "improve", "team",
            "app", "tool", "system", "platform", "project", "projects", "side", "them", "about", "over", "data"}
    return {w for w in re.findall(r"[a-z][a-z0-9.+-]{3,}", (t or "").lower())} - stop

BRIEF_SCHEMA = {"type": "object", "properties": {
    "product": {"type": "string"},
    "customers": {"type": "string"},
    "signals": {"type": "array", "items": {"type": "object", "properties": {
        "point": {"type": "string"}, "source": {"type": "string"}}, "required": ["point", "source"]}},
    "challenges": {"type": "array", "items": {"type": "object", "properties": {
        "point": {"type": "string"}, "source": {"type": "string"}}, "required": ["point", "source"]}},
    "offers": {"type": "array", "items": {"type": "object", "properties": {
        "offer": {"type": "string"}, "for_challenge": {"type": "string"}, "because": {"type": "string"},
        "my_fact": {"type": "string"}}, "required": ["offer", "because", "my_fact"]}},
}, "required": ["product", "customers", "signals", "challenges", "offers"]}


def _sources() -> dict:
    global _SOURCES
    if _SOURCES is None:
        p = config.DATA / "sources.json"
        _SOURCES = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _SOURCES


def _chunks(text: str, size: int = 520) -> list[str]:
    sents = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text).strip())
    out, cur = [], ""
    for s in sents:
        if len(cur) + len(s) > size and cur:
            out.append(cur.strip())
            cur = ""
        cur += s + " "
    if cur.strip():
        out.append(cur.strip())
    return [c for c in out if len(c) > 60]


# --- 1. gather ---------------------------------------------------------------------------------------------
def gather(startup: dict, live: bool = True) -> tuple[list[dict], list[str]]:
    """Returns pages [{url, text, kind}] and notes on what was read or skipped."""
    rec = _sources().get(startup["slug"], {})
    pages, notes = [], []
    yc = (rec.get("yc") or {}).get("data") or {}
    if yc:
        desc = " ".join(x for x in [yc.get("one_liner"), yc.get("long_description")] if x)
        if desc:
            pages.append({"url": rec["yc"]["url"], "text": desc, "kind": "yc listing"})
        for j in (yc.get("jobs") or [])[:3]:
            jt = " ".join(str(j.get(k, "")) for k in ("title", "description", "salary") if j.get(k))
            if jt.strip():
                pages.append({"url": rec["yc"]["url"], "text": "hiring: " + jt, "kind": "yc job post"})
    for p in rec.get("pages", []):
        if len(p.get("text") or "") > 80:
            pages.append({"url": p["url"], "text": p["text"], "kind": "their site"})
    if live and startup.get("website"):
        f = PoliteFetcher()
        home = f.get(startup["website"])                    # cached from the sourcing run, so usually free
        extra = [u for u in links_in(home.text or "", startup["website"]) if MORE.search(u) and not SKIP.search(u)]
        for u in extra[:3]:
            pg = f.get(u)
            if pg.status == 200 and pg.text:
                pages.append({"url": u, "text": visible_text(pg.text)[:5000], "kind": "their site"})
                notes.append(f"read {u}")
            else:
                notes.append(f"skipped {u} ({pg.robots}, status {pg.status})")
        gh = yc.get("github_url") or next(iter(re.findall(r"https://github\.com/[A-Za-z0-9-]+", home.text or "")), "")
        if gh:
            org = gh.rstrip("/").split("/")[-1]
            try:
                r = httpx.get(f"https://api.github.com/users/{org}/repos", params={"sort": "pushed", "per_page": 5},
                              headers={"User-Agent": UA, **({"Authorization": f"Bearer {config.GITHUB_TOKEN}"} if config.GITHUB_TOKEN else {})},
                              timeout=15)
                repos = [x for x in r.json() if isinstance(x, dict) and x.get("description")] if r.status_code == 200 else []
                if repos:
                    pages.append({"url": f"https://github.com/{org}", "kind": "their github",
                                  "text": " ".join(f"{x['name']}: {x['description']} ({x.get('language') or ''}, "
                                                   f"{x.get('stargazers_count', 0)} stars)." for x in repos)})
                    notes.append(f"read github.com/{org} ({len(repos)} repos)")
            except (httpx.HTTPError, ValueError):
                notes.append(f"github {org}: not reachable")
    return pages, notes


# --- 2. snippets -------------------------------------------------------------------------------------------
def snippets(pages: list[dict], focus: str, k: int = 12) -> list[dict]:
    focus_words = set(re.findall(r"[a-z]{4,}", focus.lower()))
    seen, out = set(), []
    for p in pages:
        for i, c in enumerate(_chunks(p["text"])):
            key = c[:80].lower()
            if key in seen:
                continue
            seen.add(key)
            words = set(re.findall(r"[a-z]{4,}", c.lower()))
            score = len(words & focus_words) + (3 if i == 0 else 0) + (2 if p["kind"] == "yc listing" else 0) \
                + (1 if p["kind"] in ("their github", "yc job post") else 0)
            out.append({"url": p["url"], "kind": p["kind"], "text": c, "score": score})
    out.sort(key=lambda s: -s["score"])
    out = out[:k]
    for n, s in enumerate(out, 1):
        s["id"] = f"S{n}"
    return out


def my_facts(con: sqlite3.Connection, pv_id: int) -> list[dict]:
    rows = db.rows(con, """SELECT id, kind, phrasing, text, source_url, value_json FROM facts WHERE profile_version_id=?
                           AND kind IN ('project','experience','award') ORDER BY id""", pv_id)
    out = []
    for n, r in enumerate(rows, 1):
        v = db.unj(r["value_json"], {}) or {}
        detail = (v.get("details") or "")[:220] if isinstance(v, dict) else ""
        out.append({"id": f"M{n}", "fact_id": r["id"], "kind": r["kind"], "phrasing": r["phrasing"] or r["text"],
                    "text": r["text"] + (f". {detail}" if detail else ""), "url": r["source_url"]})
    return out


# --- 3 + 4. brief ---------------------------------------------------------------------------------------------
def _fallback(startup: dict, snips: list[dict], mine: list[dict]) -> dict:
    themes = set(db.unj(startup["themes_json"]))
    s1 = snips[0]["id"] if snips else None
    offers = []
    for m in mine:
        if m["kind"] != "project":
            continue
        shared = themes & set(themes_in(m["text"])) - {"llm"}
        if shared:
            offers.append({"offer": f"help on the {sorted(shared)[0]} side of {startup['subject_topic']}",
                           "for_challenge": startup["hard_question"], "because": m["phrasing"], "my_fact": m["id"]})
    seen, uniq = set(), []
    for o in offers:
        if o["offer"] not in seen:
            seen.add(o["offer"])
            uniq.append(o)
    offers = uniq
    plain = next((re.split(r"(?<=[.!?])\s+", s["text"])[0][:200] for s in snips
                  if not is_marketing(re.split(r"(?<=[.!?])\s+", s["text"])[0])), None)
    sig_src = next((s["id"] for s in snips if not is_marketing(re.split(r"(?<=[.!?])\s+", s["text"])[0])), None)
    return {"product": startup["one_liner"] or startup["subject_topic"], "customers": "",
            "signals": [{"point": plain, "source": sig_src}] if plain and s1 else [],
            "challenges": [{"point": startup["hard_question"], "source": "hard question (mine)"}],
            "offers": offers[:2]}


def _check(brief: dict, snips: list[dict], mine: list[dict]) -> tuple[dict, list[str]]:
    sids = {s["id"] for s in snips} | {"hard question (mine)"}
    mids = {m["id"] for m in mine}
    dropped = []
    for key in ("signals", "challenges"):
        keep = []
        for it in brief.get(key, []):
            src = re.findall(r"S\d+", it.get("source", "")) or ([it.get("source")] if it.get("source") in sids else [])
            if key == "signals" and is_marketing(it.get("point", "")):
                dropped.append(f"signals: \"{it.get('point', '')[:60]}\" (marketing copy, not something they built)")
                continue
            if src and all(x in sids for x in src):
                it["source"] = src[0]
                keep.append(it)
            else:
                dropped.append(f"{key}: \"{it.get('point', '')[:60]}\" cited {it.get('source')!r}")
        brief[key] = keep[:4]
    offers = []
    their_themes = set(themes_in(" ".join(s["text"] for s in snips))) - {"llm"}
    for o in brief.get("offers", []):
        mid =(re.findall(r"M\d+", o.get("my_fact", "") + " " + o.get("because", "")) or [None])[0]
        fact = next((m for m in mine if m["id"] == mid), None)
        words = lambda t: {w for w in re.findall(r"[a-z][a-z0-9.+-]{3,}", t.lower())} - {"built", "worked", "with", "that", "this", "from"}  # noqa: E731
        grounded = fact and len(words(o.get("because", "")) & words(fact["text"])) >= 2
        # an offer is backed by something you made, not by where you worked: "add unit tests, because i worked at
        # acme labs" is not a reason. The project must also share what the offer is about (a tool, a domain, a theme).
        made = fact and fact["kind"] == "project"
        made_themes = set(themes_in(fact["text"])) - {"llm"} if made else set()
        overlap = made and (_work_words(o.get("offer", "")) & _work_words(fact["text"]) or
                            made_themes & set(themes_in(o.get("offer", "") + " " + o.get("for_challenge", ""))) or
                            made_themes & their_themes)
        ow = words(o.get("offer", ""))
        theirs = any(ow and len(ow & words(sn["text"])) / len(ow) >= 0.6 for sn in snips)   # restating their own feature
        if grounded and made and overlap and not theirs and len(o.get("offer", "").split()) <= 30:
            o["my_fact"] = mid
            offers.append(o)
        else:
            why = ("no valid fact id" if not fact else "'because' does not quote your fact" if not grounded
                   else "backed by a job title, not by something you built" if not made
                   else "nothing in that project matches the offer" if not overlap
                   else "restates a feature they already have" if theirs else "too long")
            dropped.append(f"offer: \"{o.get('offer', '')[:60]}\" ({why})")
    brief["offers"] = offers[:3]
    return brief, dropped


def research(con: sqlite3.Connection, startup: dict, pv: dict, live: bool = True, force: bool = False) -> dict:
    row = db.one(con, "SELECT * FROM research WHERE startup_id=? AND profile_version_id=?", startup["id"], pv["id"])
    if row and not force:
        return db.unj(row["brief_json"]) | {"cached": True}
    t0 = time.time()
    mine = my_facts(con, pv["id"])
    pages, notes = gather(startup, live=live)
    snips = snippets(pages, " ".join([startup["subject_topic"] or "", startup["one_liner"] or "",
                                      " ".join(db.unj(startup["themes_json"])), " ".join(m["text"] for m in mine)]))
    src = "\n".join(f"[{s['id']}] ({s['kind']}) {s['text']}" for s in snips)
    me = "\n".join(f"[{m['id']}] {m['text']}" for m in mine)
    prompt = (f"startup: {startup['name']}. you are researching it for a job seeker who wants to pitch how they can help.\n\n"
              f"sources about {startup['name']} (cite by id):\n{src}\n\nthe job seeker's own work (cite by id):\n{me}\n\n"
              f"write a brief:\n- product: what they build, in one plain sentence\n- customers: who pays for it\n"
              f"- signals: 2 to 4 specific, concrete things they built or did, from the sources (a feature, a launch, an open "
              f"source repo, a hire), each with its source id. not marketing claims: no percentages, speedups, customer "
              f"logos or 'trusted by' lines from their homepage\n"
              f"- challenges: 2 or 3 hard technical or product problems this product must face, each grounded in a source id\n"
              f"- offers: 1 to 3 small, concrete things the job seeker could ship for them in their first month (under 20 "
              f"words each; modest, not their whole product). each must follow from a PROJECT the job seeker built that uses "
              f"the same tools or domain: my_fact = its M id, and 'because' copies the words of that project that show the "
              f"skill. a job title or employer alone is not a reason. if no project fits, return no offers. say which "
              f"challenge it helps.\n"
              f"use only the sources. if something is not in them, leave it out.")
    out, run = llm.generate_json(prompt, BRIEF_SCHEMA, step="research", system=(
        "you are a careful analyst. every point must cite the id of the source it came from. never invent numbers, "
        "customers or features."), timeout=180)
    from . import ledger
    run["seconds"] = run.get("seconds") or round(time.time() - t0, 2)
    origin = "model" if out else "deterministic"
    brief, dropped = _check(out, snips, mine) if out else (_fallback(startup, snips, mine), [])
    if out and not brief["offers"]:
        brief["offers"] = _fallback(startup, snips, mine)["offers"]
        dropped.append("model offers had no valid citation; used the theme-overlap offers instead")
    run["note"] = (run.get("note") or "") + f"; {len(snips)} snippets; dropped {len(dropped)} uncited items"
    ledger.record(con, run, person_id=None, retrieved=[{"id": s["id"], "url": s["url"]} for s in snips], depth="research")
    result = {"startup_id": startup["id"], "origin": origin, "model": run["model"], "brief": brief, "snippets": snips,
              "mine": mine, "dropped": dropped, "notes": notes, "seconds": round(time.time() - t0, 1),
              "pages_read": len(pages)}
    con.execute("""INSERT INTO research(startup_id, profile_version_id, brief_json) VALUES(?,?,?)
                   ON CONFLICT(startup_id, profile_version_id) DO UPDATE SET brief_json=excluded.brief_json,
                   created_at=datetime('now')""", (startup["id"], pv["id"], db.j(result)))
    return result


def claims_from(result: dict) -> list[dict]:
    """Turn a brief into draft claims, so the existing checks (sources, names, numbers) apply to pitch emails."""
    snip = {s["id"]: s for s in result["snippets"]}
    mine = {m["id"]: m for m in result["mine"]}
    claims = []
    for key in ("signals", "challenges"):
        for n, it in enumerate(result["brief"].get(key, []), 1):
            s = snip.get(it["source"])
            claims.append({"id": f"r{key[0]}{n}", "side": "them", "kind": key[:-1], "phrasing": it["point"],
                           "text": (s["text"] if s else it["point"]), "url": s["url"] if s else None,
                           "excerpt": s["text"][:300] if s else None, "note": f"{key[:-1]} from {it['source']}"})
    for n, o in enumerate(result["brief"].get("offers", []), 1):
        m = mine.get(o["my_fact"])
        if m and m["kind"] == "project" and not any(c["id"] == f"m{m['fact_id']}" for c in claims):
            claims.append({"id": f"m{m['fact_id']}", "side": "me", "kind": "project", "phrasing": m["phrasing"],
                           "text": m["text"], "url": m["url"], "source": "your confirmed project"})
        claims.append({"id": f"ro{n}", "side": "me", "kind": "offer", "phrasing": o["offer"],
                       "proof_id": f"m{m['fact_id']}" if m and m["kind"] == "project" else None,
                       "text": f"{o['offer']}. {o.get('because', '')}. {m['text'] if m else ''}",
                       "url": m["url"] if m else None, "source": f"offer grounded in {o['my_fact']}",
                       "for_challenge": o.get("for_challenge", "")})
    return claims
