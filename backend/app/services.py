"""Glue between the HTTP layer and the modules: profile versions, drafts and revisions, voice suggestions."""
from __future__ import annotations

import difflib
import re
import sqlite3
from typing import Any

from . import config, db, delivery, drafting, ledger, matching, outreach, research
from .profile import compile_kernel
from .validation import validate


# --- profile ---------------------------------------------------------------------------------------
def store_profile(con: sqlite3.Connection, facts: list[dict], answers: dict, prefs: dict, source_name: str) -> dict:
    kernel = compile_kernel(facts, answers, prefs)
    version = (con.execute("SELECT COALESCE(MAX(version),0) FROM profile_versions").fetchone()[0] or 0) + 1
    pv = con.execute("INSERT INTO profile_versions(version,status,kernel_json,source_name) VALUES(?,?,?,?)",
                     (version, "confirmed", db.j(kernel), source_name)).lastrowid

    def ref(f):
        o = f.get("origin", {})
        if o.get("type") == "answer":
            return o.get("section")
        page = f"p{o['page']} " if o.get("page") else ""
        return f"{o.get('type', 'cv')} {page}{o.get('section', '')}".strip()

    def add(kind, text, phrasing, f=None, url=None, themes=None, value=None, source_ref=None):
        con.execute("""INSERT INTO facts(profile_version_id,kind,about,text,phrasing,source_url,source_ref,excerpt,
                       value_json,themes_json) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (pv, kind, "me", text, phrasing, url, source_ref or (ref(f) if f else None),
                     (f or {}).get("origin", {}).get("excerpt"), db.j(value) if value is not None else None,
                     db.j(themes) if themes is not None else None))

    for f in facts:
        v = f["value"]
        if f["kind"] == "project":
            summary = (v.get("summary") or "").strip()
            short = re.sub(r"\s*\([^)]*\)", "", summary).strip()      # "(10-person team)" is carried by the role word
            art = "an" if summary[:1].lower() in "aeiou" else "a"
            role = v.get("role") or "built"
            phr = f"i {role} {v['name'].lower()}" + (f", {art} {short.lower()}" if short else "")
            add("project", f"I {role} {v['name']}" + (f": {summary}" if summary else ""), phr, f,
                url=v.get("url") or v.get("repo") or None, themes=v.get("themes", []), value=v)
        elif f["kind"] == "skill":
            add("skill", f"skill: {v}", str(v).lower(), f)
        elif f["kind"] == "education":
            add("education", f"I study at {v['institution']}" + (f" ({v.get('degree')})" if v.get("degree") else ""),
                v["institution"].lower(), f, value=v)
        elif f["kind"] == "experience":
            add("experience", f"{v.get('role') or 'worked'} at {v['company']} ({v.get('dates', '')})",
                f"i worked at {v['company'].lower()}", f, value=v)
        elif f["kind"] == "interest":
            add("interest", f"interested in {v}", str(v).lower(), f)
        elif f["kind"] == "award":
            add("award", str(v), str(v).lower(), f)
        elif f["kind"] == "location":
            add("place", f"based in {v}", str(v).lower(), f)
    for place in kernel["places"]:
        if place.lower() != str(kernel.get("location", "")).lower():
            add("place", f"connected to {place}", place.lower(), source_ref="answer q1")
    for t in kernel["answer_themes"]:
        if t not in [str(f["value"]).lower() for f in facts if f["kind"] == "interest"] and t != "llm":
            add("interest", f"interested in {t} (from my answers)", t, source_ref="answer q2/q3")
    for qid, text in answers.items():
        if text.strip():
            add("answer", text.strip(), None, source_ref=f"answer {qid}")
    return {"id": pv, "version": version, "kernel": kernel}


def active_profile(con: sqlite3.Connection) -> dict | None:
    pv = db.one(con, "SELECT * FROM profile_versions WHERE status='confirmed' ORDER BY id DESC LIMIT 1")
    if not pv:
        return None
    pv["kernel"] = db.unj(pv.pop("kernel_json"), {})
    return pv


# --- drafts ----------------------------------------------------------------------------------------
def _ranked_one(con, pv, person, startup):
    return matching.score_person(con, person, startup, matching.profile_facts(con, pv["id"]), pv["kernel"],
                                 config.weights())


def generate(con: sqlite3.Connection, person_id: int, pitch: bool = True, live: bool = True) -> dict:
    """pitch=True: research their product first, then write a pitch (observation, offer, proof).
    pitch=False: the shorter question email from the first version."""
    pv = active_profile(con)
    if not pv:
        raise ValueError("confirm your background first")
    person = db.one(con, "SELECT * FROM people WHERE id=?", person_id)
    startup = db.one(con, "SELECT * FROM startups WHERE id=?", person["startup_id"])
    ranked = _ranked_one(con, pv, person, startup)
    depth = ranked["plan"]["depth"]
    if depth == "skip":
        depth = "light"     # the user asked explicitly; the planner's "skip" only stops spending model time
    rclaims = None
    if pitch:
        res = research.research(con, startup, pv, live=live)
        rclaims = research.claims_from(res)
        if res.get("origin") == "model":
            depth = "full"            # we already spent model time on research; write with the model too
    out = drafting.write_draft(con, person, startup, pv["kernel"], pv["id"], ranked, depth, research_claims=rclaims)
    run_id = None
    for run in out["runs"]:
        run_id = ledger.record(con, run, person_id=person_id, retrieved=out["claims"], depth=out["depth"])
    d = db.one(con, "SELECT * FROM drafts WHERE person_id=?", person_id)
    draft_id = d["id"] if d else con.execute("INSERT INTO drafts(person_id) VALUES(?)", (person_id,)).lastrowid
    rev = _add_revision(con, draft_id, out["origin"], out["subject"], out["body"], pv["id"], out["claims"],
                        out["report"], run_id)
    return draft_detail(con, draft_id) | {"generated_revision": rev, "plan": ranked["plan"]}


def restore(con: sqlite3.Connection, person_id: int, subject: str, body: str, claims: list, brief: dict | None) -> dict:
    """Put back a draft the browser already has, without researching or writing again.
    Online, the server instance can change between clicks and its /tmp workspace starts empty."""
    pv = active_profile(con)
    if not pv:
        raise ValueError("confirm your background first")
    person = db.one(con, "SELECT * FROM people WHERE id=?", person_id)
    if not person:
        raise ValueError("no such founder")
    if brief and isinstance(brief.get("brief"), dict):
        con.execute("""INSERT OR IGNORE INTO research(startup_id, profile_version_id, brief_json) VALUES(?,?,?)""",
                    (person["startup_id"], pv["id"], db.j({k: v for k, v in brief.items() if k != "cached"})))
    d = db.one(con, "SELECT * FROM drafts WHERE person_id=?", person_id)
    if d:
        return draft_detail(con, d["id"])
    draft_id = con.execute("INSERT INTO drafts(person_id) VALUES(?)", (person_id,)).lastrowid
    _add_revision(con, draft_id, "restored", subject, body, pv["id"], claims, {}, None)
    report = check(con, draft_id, subject, body)
    con.execute("UPDATE draft_revisions SET report_json=? WHERE draft_id=?", (db.j(report), draft_id))
    return draft_detail(con, draft_id)


def _add_revision(con, draft_id, origin, subject, body, pv_id, claims, report, run_id) -> int:
    n = con.execute("SELECT COALESCE(MAX(rev),0) FROM draft_revisions WHERE draft_id=?", (draft_id,)).fetchone()[0] + 1
    rid = con.execute("""INSERT INTO draft_revisions(draft_id,rev,origin,subject,body,profile_version_id,claims_json,
                         report_json,run_id,body_hash) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (draft_id, n, origin, subject, body, pv_id, db.j(claims), db.j(report), run_id,
                       drafting.body_hash(subject, body))).lastrowid
    con.execute("UPDATE drafts SET current_revision_id=? WHERE id=?", (rid, draft_id))
    return rid


def _hashes_except(con, draft_id) -> dict[int, str]:
    rows = db.rows(con, """SELECT d.id, r.subject, r.body FROM drafts d JOIN draft_revisions r ON r.id=d.current_revision_id
                          WHERE d.id<>?""", draft_id)
    return {r["id"]: drafting.body_hash(r["subject"], r["body"]) for r in rows}


def check(con: sqlite3.Connection, draft_id: int, subject: str, body: str) -> dict:
    cur = current_revision(con, draft_id)
    pv = db.one(con, "SELECT * FROM profile_versions WHERE id=?", cur["profile_version_id"])
    rep = validate(subject, body, db.unj(cur["claims_json"]), db.unj(pv["kernel_json"], {}), config.voice(),
                   drafting.known_entities(con, db.unj(pv["kernel_json"], {})))
    d = db.one(con, "SELECT person_id FROM drafts WHERE id=?", draft_id)
    s = db.one(con, "SELECT s.* FROM startups s JOIN people p ON p.startup_id=s.id WHERE p.id=?", d["person_id"]) if d else None
    if s:                                   # edits keep the honest label: sourced is not the same as a strong reason
        rep["link"] = drafting.link_strength(db.unj(cur["claims_json"]), s)
    return rep


def save_edit(con: sqlite3.Connection, draft_id: int, subject: str, body: str) -> dict:
    cur = current_revision(con, draft_id)
    if cur["subject"] == subject and cur["body"] == body:
        return draft_detail(con, draft_id) | {"isolation": {"checked": 0, "unchanged": True}, "saved": False}
    before = _hashes_except(con, draft_id)
    report = check(con, draft_id, subject, body)
    rid = _add_revision(con, draft_id, "user_edit", subject, body, cur["profile_version_id"],
                        db.unj(cur["claims_json"]), report, None)
    con.execute("INSERT INTO draft_edits(draft_id,before_revision_id,after_revision_id,before,after) VALUES(?,?,?,?,?)",
                (draft_id, cur["id"], rid, cur["subject"] + "\n" + cur["body"], subject + "\n" + body))
    after = _hashes_except(con, draft_id)
    isolation = {"checked": len(before), "unchanged": before == after}
    suggestions = suggest_voice_rules(con)
    return draft_detail(con, draft_id) | {"isolation": isolation, "saved": True, "new_suggestions": suggestions}


class SendBlocked(Exception):
    """The current revision failed a check, or the send guard refused. `report` holds the validator output."""
    def __init__(self, message: str, report: dict | None = None):
        super().__init__(message)
        self.report = report


def test_send(con: sqlite3.Connection, draft_id: int, to: str | None = None) -> dict:
    """Validate the saved revision, then write a .eml (dry) or send it to TEST_RECIPIENT only (test).
    Used by the web screen and the chat bot, so both go through the same checks and the same guard."""
    detail = draft_detail(con, draft_id)
    cur = detail["current"]
    rep = check(con, draft_id, cur["subject"], cur["body"])
    if not rep["ok"]:
        raise SendBlocked("fix the errors before creating a test email", rep)
    pv = active_profile(con)
    p = detail["person"]
    try:
        res = delivery.deliver(cur["subject"], cur["body"], f"{p['name']} ({p['company']})", p["slug"],
                               (pv or {}).get("kernel", {}).get("name", ""), to=to)
    except delivery.SendGuardError as e:
        raise SendBlocked(str(e))
    outreach.add_event(con, p["id"], res["kind"], cur["id"], res["detail"], res["eml_path"])
    return res | {"draft": draft_detail(con, draft_id)}


def mark_sent(con: sqlite3.Connection, draft_id: int, detail: str = "") -> dict:
    d = draft_detail(con, draft_id)
    outreach.add_event(con, d["person"]["id"], "marked_sent", d["current"]["id"], detail or "sent by me from my own mail client")
    return draft_detail(con, draft_id)


def current_revision(con, draft_id) -> dict:
    return db.one(con, """SELECT r.* FROM drafts d JOIN draft_revisions r ON r.id=d.current_revision_id WHERE d.id=?""",
                  draft_id)


def draft_detail(con: sqlite3.Connection, draft_id: int) -> dict:
    d = db.one(con, "SELECT * FROM drafts WHERE id=?", draft_id)
    person = db.one(con, """SELECT p.*, s.name AS company, s.slug, s.subject_topic FROM people p
                           JOIN startups s ON s.id=p.startup_id WHERE p.id=?""", d["person_id"])
    revs = db.rows(con, "SELECT id, rev, origin, subject, body, created_at, run_id, body_hash FROM draft_revisions "
                        "WHERE draft_id=? ORDER BY rev", draft_id)
    cur = current_revision(con, draft_id)
    cur["claims"] = db.unj(cur.pop("claims_json"))
    cur["report"] = db.unj(cur.pop("report_json"), {})
    events = db.rows(con, "SELECT * FROM outreach_events WHERE person_id=? ORDER BY at, id", d["person_id"])
    return {"id": draft_id, "person": person, "current": cur, "revisions": revs, "events": events}


def list_drafts(con: sqlite3.Connection) -> list[dict]:
    from .outreach import status_for
    out = []
    for d in db.rows(con, """SELECT d.id, d.person_id, p.name, p.role, s.name AS company, r.subject, r.origin, r.rev,
                            r.report_json, r.created_at FROM drafts d JOIN people p ON p.id=d.person_id
                            JOIN startups s ON s.id=p.startup_id JOIN draft_revisions r ON r.id=d.current_revision_id
                            ORDER BY r.created_at DESC"""):
        rep = db.unj(d.pop("report_json"), {})
        d["ok"] = rep.get("ok")
        d["errors"] = len(rep.get("errors", []))
        d["status"] = status_for(db.rows(con, "SELECT * FROM outreach_events WHERE person_id=?", d["person_id"]))["status"]
        out.append(d)
    return out


# --- voice suggestions: learn from my edits, but ask first ------------------------------------------
def _removed_phrases(before: str, after: str) -> set[str]:
    a, b = re.findall(r"[a-z']+", before.lower()), re.findall(r"[a-z']+", after.lower())
    out = set()
    for tag, i1, i2, _, _ in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag in ("delete", "replace") and 1 <= i2 - i1 <= 8:
            phrase = " ".join(a[i1:i2])
            if len(phrase) > 3:
                out.add(phrase)
    return out


def suggest_voice_rules(con: sqlite3.Connection, min_edits: int = 3) -> list[dict]:
    edits = db.rows(con, "SELECT * FROM draft_edits ORDER BY id")
    counts: dict[str, list[dict]] = {}
    for e in edits:
        for p in _removed_phrases(e["before"], e["after"]):
            counts.setdefault(p, []).append({"edit_id": e["id"], "draft_id": e["draft_id"]})
    voice = config.voice()
    banned = {b.lower() for b in voice.get("banned_phrases", [])}
    existing = {r["value"] for r in db.rows(con, "SELECT value FROM voice_suggestions")}
    created = []
    for phrase, ev in counts.items():
        drafts = {x["draft_id"] for x in ev}
        if len(drafts) >= min_edits and phrase not in banned and phrase not in existing:
            sid = con.execute("INSERT INTO voice_suggestions(rule,value,evidence_json) VALUES(?,?,?)",
                              ("banned_phrase", phrase, db.j(ev))).lastrowid
            created.append({"id": sid, "rule": "banned_phrase", "value": phrase, "evidence": ev})
    return created


def decide_suggestion(con: sqlite3.Connection, sid: int, keep: bool) -> dict:
    s = db.one(con, "SELECT * FROM voice_suggestions WHERE id=?", sid)
    if not s or s["status"] != "pending":
        raise ValueError("suggestion not pending")
    if keep:
        v = config.voice()
        v.setdefault("banned_phrases", []).append(s["value"])
        config.save_voice(v)
    con.execute("UPDATE voice_suggestions SET status=? WHERE id=?", ("kept" if keep else "declined", sid))
    return db.one(con, "SELECT * FROM voice_suggestions WHERE id=?", sid)


def trace(con: sqlite3.Connection, draft_id: int) -> dict[str, Any]:
    """Inspector view of one draft: every revision with the run, claims and validation behind it."""
    revs = db.rows(con, "SELECT * FROM draft_revisions WHERE draft_id=? ORDER BY rev", draft_id)
    for r in revs:
        r["claims"] = db.unj(r.pop("claims_json"))
        r["report"] = db.unj(r.pop("report_json"), {})
        r["run"] = db.one(con, "SELECT * FROM runs WHERE id=?", r["run_id"]) if r["run_id"] else None
    d = db.one(con, "SELECT * FROM drafts WHERE id=?", draft_id)
    runs = db.rows(con, "SELECT * FROM runs WHERE person_id=? AND step='draft' ORDER BY id", d["person_id"])
    return {"draft_id": draft_id, "revisions": revs, "runs": runs}
