"""ieys as a chat bot. One engine; the web chat, SMS and WhatsApp are thin adapters around `handle()`.

The bot does nothing the web app does not do. It calls the same services, so a draft made on WhatsApp is
the same draft on the Emails screen, checked by the same validators and sent through the same guard.

Commands are matched with plain rules, not a model, so every reply can be explained and nothing is guessed.
A conversation is a small state machine stored per sender:

    idle --(paste CV / send PDF)--> confirm --yes--> q1 -> q2 -> q3 --> idle (profile saved)
    idle: matches | more | <n> | draft <n> | send | edit ... | skip | sent | replied | status | help
"""
from __future__ import annotations

import re
import sqlite3

from . import config, db, matching, outreach, profile, services
from .vocab import themes_in

PAGE = 5
CONTACT_WORDS = {
    "verified": "mailbox checked: accepted, and a random address was rejected",
    "published_named": "published by the company with their name",
    "pattern_supported": "pattern taken from a published staff address, not checked",
    "catch_all": "their domain accepts any address, so this guess is unproven",
    "pattern_guess": "a pattern guess only",
    "unknown": "the mail server would not answer our check",
    "invalid": "the mail domain does not exist",
    "none": "no route found",
}


# --- state ------------------------------------------------------------------------------------------
def _load(con: sqlite3.Connection, sender: str) -> dict:
    row = db.one(con, "SELECT state_json FROM chat_sessions WHERE sender=?", sender)
    return db.unj(row["state_json"], {}) if row else {}


def _save(con: sqlite3.Connection, sender: str, state: dict) -> None:
    con.execute("""INSERT INTO chat_sessions(sender, state_json, updated_at) VALUES(?,?,datetime('now'))
                   ON CONFLICT(sender) DO UPDATE SET state_json=excluded.state_json, updated_at=excluded.updated_at""",
                (sender, db.j(state)))


def _log(con: sqlite3.Connection, sender: str, direction: str, text: str) -> None:
    con.execute("INSERT INTO chat_messages(sender, direction, text) VALUES(?,?,?)", (sender, direction, text))


def history(con: sqlite3.Connection, sender: str, limit: int = 200) -> list[dict]:
    return list(reversed(db.rows(con, "SELECT direction, text, at FROM chat_messages WHERE sender=? ORDER BY id DESC LIMIT ?",
                                 sender, limit)))


def reset(con: sqlite3.Connection, sender: str) -> None:
    con.execute("DELETE FROM chat_sessions WHERE sender=?", (sender,))
    con.execute("DELETE FROM chat_messages WHERE sender=?", (sender,))


# --- entry points -----------------------------------------------------------------------------------
def handle(con: sqlite3.Connection, sender: str, text: str) -> list[str]:
    """One incoming text message -> the bot's replies (each one is a separate chat bubble)."""
    _log(con, sender, "in", text)
    state = _load(con, sender)
    try:
        replies = _route(con, state, (text or "").strip())
    except Exception as e:  # a chat user should get a sentence, not a silent failure
        replies = [f"something broke on my side ({type(e).__name__}). the web app has the same data if you need it now."]
    _save(con, sender, state)
    for r in replies:
        _log(con, sender, "out", r)
    return replies


def handle_cv_pdf(con: sqlite3.Connection, sender: str, data: bytes, filename: str = "cv.pdf") -> list[str]:
    """A PDF sent as a WhatsApp/MMS attachment. Same parser as the upload screen."""
    _log(con, sender, "in", f"[attached {filename}]")
    state = _load(con, sender)
    try:
        pdf = profile.read_pdf(data)
        text = "\n".join(pdf["pages"])
        replies = (["that PDF has no readable text (probably scanned). paste your CV as text instead."]
                   if len(text.strip()) < 80 else _start_cv(state, pdf["pages"], pdf["links"]))
    except Exception as e:
        replies = [f"could not read that PDF ({type(e).__name__}). paste your CV as text instead."]
    _save(con, sender, state)
    for r in replies:
        _log(con, sender, "out", r)
    return replies


# --- router -----------------------------------------------------------------------------------------
def _route(con: sqlite3.Connection, st: dict, text: str) -> list[str]:
    low = text.lower().strip(" .!?")
    stage = st.get("stage", "idle")

    if low in ("reset", "start over", "cancel") and stage != "idle":
        st.clear()
        return ["ok, dropped that. say *help* to see what i can do."]

    # onboarding: confirm parsed facts, then three questions
    if stage == "confirm":
        if low in ("yes", "y", "ok", "confirm", "looks good"):
            st["stage"], st["answers"] = "q1", {}
            return [f"thanks. three quick questions, so the emails sound like you.\n\n1/3 {profile.QUESTIONS[0]['text']}"]
        if low in ("no", "n"):
            st.clear()
            return ["no problem. paste a corrected version, or fix single facts on the web app's Background screen."]
        return ["reply *yes* to use these facts, or *no* to start again."]
    if stage in ("q1", "q2", "q3"):
        i = int(stage[1])
        st.setdefault("answers", {})[stage] = "" if low == "skip" else text
        if i < 3:
            st["stage"] = f"q{i + 1}"
            return [f"{i + 1}/3 {profile.QUESTIONS[i]['text']}"]
        return _finish_profile(con, st)

    if low.startswith("edit"):              # before the CV check: an edited email can be long too
        return _edit(con, st, text[4:].lstrip(" :\n"))
    # a long message is a pasted CV
    if len(text) > 400 or low.startswith("cv:"):
        return _start_cv(st, [re.sub(r"^cv:\s*", "", text, flags=re.I)], [])

    pv = services.active_profile(con)
    if low in ("hi", "hey", "hello", "help", "start", "menu", "?", "commands"):
        return [_help(pv)]
    if not pv:
        return ["i don't know you yet. paste your CV here as text (or send it as a PDF), and i'll read it first."]

    if low in ("matches", "people", "who", "top", "list", "find", "founders", "who should i write to"):
        st["ranked"] = [r["person_id"] for r in matching.rank(con, pv["id"], pv["kernel"])]
        st["offset"] = 0
        return [_page(con, pv, st)]
    if low in ("more", "next page"):
        if not st.get("ranked"):
            return ["say *matches* first."]
        st["offset"] = st.get("offset", 0) + PAGE
        return [_page(con, pv, st)]

    if m := re.fullmatch(r"(?:about|profile|who is|tell me about|open)?\s*#?(\d{1,3})", low):
        pid = _nth(con, pv, st, int(m.group(1)))
        if not pid:
            return ["that number is not on the list. say *matches* to see it."]
        st["person_id"] = pid
        return [_profile_card(con, pv, pid) + "\n\nsay *draft* to write to them."]

    if m := re.fullmatch(r"(?:draft|write|email|write to)\s*#?(\d{1,3})?", low):
        pid = _nth(con, pv, st, int(m.group(1))) if m.group(1) else st.get("person_id")
        if not pid:
            return ["who to? say *draft 1* for the top match."]
        st["person_id"] = pid
        return _draft(con, st, pid)

    if low in ("send", "test", "send test"):
        return _send(con, st)
    if low.startswith("edit"):
        return _edit(con, st, text[4:].lstrip(" :\n"))
    if low in ("skip", "next", "pass"):
        return _skip(con, pv, st)
    if low in ("sent", "i sent it", "mark sent"):
        return _mark(con, st, "marked_sent")
    if low in ("replied", "they replied", "bounced", "closed"):
        return _mark(con, st, low.split()[-1])
    if low in ("status", "tracker", "track", "follow ups", "follow-ups", "followups"):
        return [_status(con)]
    return ["i didn't get that. say *help* for the list of things i can do."]


# --- onboarding ---------------------------------------------------------------------------------------
def _start_cv(st: dict, pages: list[str], links: list[dict]) -> list[str]:
    parsed = profile.parse(pages, links)
    facts = parsed["facts"]
    st.clear()
    st.update(stage="confirm", facts=facts)
    by = lambda k: [f for f in facts if f["kind"] == k]  # noqa: E731
    name = next((f["value"] for f in by("name")), "")
    lines = [f"here is what i read{', ' + name.split()[0].lower() if name else ''}:"]
    for f in by("education"):
        v = f["value"]
        lines.append(f"• studied: {v.get('degree', '')} at {v.get('institution', '')}".replace("  ", " "))
    for f in by("experience"):
        v = f["value"]
        lines.append(f"• worked: {v.get('role', '')} at {v.get('company', '')}")
    for f in by("project"):
        v = f["value"]
        lines.append(f"• {v.get('role', 'built')} {v['name']}: {v.get('summary', '')}".rstrip(": "))
    skills = [str(f["value"]) for f in by("skill")]
    if skills:
        lines.append(f"• skills: {', '.join(skills[:10])}{' +' + str(len(skills) - 10) if len(skills) > 10 else ''}")
    if loc := next((f["value"] for f in by("location")), None):
        lines.append(f"• based in {loc}")
    if parsed["missing"]:
        lines.append(f"\ncould not find: {', '.join(parsed['missing'])}.")
    lines.append("\nonly facts you confirm are ever used in an email. reply *yes* to use these, or *no* to start again.")
    return ["\n".join(lines)]


def _finish_profile(con: sqlite3.Connection, st: dict) -> list[str]:
    answers = st.get("answers", {})
    cities = {r["city"] for r in db.rows(con, "SELECT DISTINCT city FROM startups WHERE city IS NOT NULL")}
    q1 = answers.get("q1", "").lower()
    prefs = {"themes": themes_in(answers.get("q3", "") + " " + answers.get("q2", "")),
             "cities": sorted(c for c in cities if c.lower() in q1 or (c == "New Delhi" and "delhi" in q1)),
             "remote_ok": True, "max_team_size": 50, "pay_floor_month": 0}
    pv = services.store_profile(con, st["facts"], answers, prefs, "chat")
    st.clear()
    return [f"saved as profile v{pv['version']}. say *matches* to see who you have most in common with."]


# --- people -------------------------------------------------------------------------------------------
def _nth(con, pv, st, n: int) -> int | None:
    ranked = st.get("ranked") or [r["person_id"] for r in matching.rank(con, pv["id"], pv["kernel"])]
    st["ranked"] = ranked
    return ranked[n - 1] if 1 <= n <= len(ranked) else None


def _page(con, pv, st) -> str:
    ranked = {r["person_id"]: r for r in matching.rank(con, pv["id"], pv["kernel"])}
    ids, off = st["ranked"], st.get("offset", 0)
    if off >= len(ids):
        return "that's everyone. say *matches* to start from the top."
    lines = [f"founders ranked by what you share ({off + 1}-{min(off + PAGE, len(ids))} of {len(ids)}):"]
    for i, pid in enumerate(ids[off:off + PAGE], off + 1):
        r = ranked[pid]
        why = r["reasons"][0]["reason"] if r["reasons"] else "little in common"
        lines.append(f"\n*{i}. {r['name']}*, {r['role'].lower()} at {r['company']} ({r['score']}/100)\n   {why}")
    lines.append("\nsend a number to see why, *draft 1* to write, or *more*.")
    return "\n".join(lines)


def _profile_card(con, pv, pid: int) -> str:
    p = db.one(con, "SELECT * FROM people WHERE id=?", pid)
    s = db.one(con, "SELECT * FROM startups WHERE id=?", p["startup_id"])
    r = matching.score_person(con, p, s, matching.profile_facts(con, pv["id"]), pv["kernel"], config.weights())
    where = ", ".join(x for x in [s["city"], f"team of {s['team_size']}" if s["team_size"] else ""] if x)
    out = [f"*{p['name']}*, {p['role']} at {s['name']}" + (f" ({where})" if where else ""), s["one_liner"] or ""]
    if p["bio"]:
        out.append(f"\n\"{p['bio'][:220]}{'…' if len(p['bio']) > 220 else ''}\"")
    out.append(f"\nwhy them, {r['score']}/100:")
    out += [f"• {c['reason']} (+{c['points']})" for c in r["reasons"]] or ["• not much yet"]
    if r["unknowns"]:
        out.append(f"unknown: {', '.join(u if isinstance(u, str) else u.get('item', '') for u in r['unknowns'][:3])}")
    out.append(f"email: {CONTACT_WORDS.get(r['contact']['label'], r['contact']['label'])}")
    out.append(f"source: {p['confirm_url'] or s.get('source_url') or ''}")
    return "\n".join(x for x in out if x is not None)


# --- drafts -------------------------------------------------------------------------------------------
def _checks_line(rep: dict) -> str:
    if rep.get("ok"):
        return f"✓ passes all checks · {rep.get('words', '?')} words"
    return "✗ " + "; ".join(e["message"] for e in rep.get("errors", [])[:3])


def _show(detail: dict, rep: dict) -> list[str]:
    cur = detail["current"]
    return [f"*subject:* {cur['subject']}\n\n{cur['body']}",
            f"{_checks_line(rep)}\n\nreply *send* for a test copy to yourself, *edit* + your version to change it, "
            f"or *skip*. i never email the founder; you send it from your own mail."]


def _draft(con, st, pid: int) -> list[str]:
    d = db.one(con, "SELECT id FROM drafts WHERE person_id=?", pid)
    detail = services.draft_detail(con, d["id"]) if d else services.generate(con, pid, live=config.env("RESEARCH_LIVE", "on") != "off")
    st["draft_id"] = detail["id"]
    cur = detail["current"]
    rep = services.check(con, detail["id"], cur["subject"], cur["body"])
    return (["(you already have a draft for them, here it is)"] if d else []) + _show(detail, rep)


def _edit(con, st, new: str) -> list[str]:
    did = st.get("draft_id")
    if not did:
        return ["which draft? say *draft 1* first."]
    if not new.strip():
        return ["send *edit* followed by the whole new email. start with \"subject: ...\" on the first line to change the subject."]
    cur = services.draft_detail(con, did)["current"]
    subject, body = cur["subject"], new.strip()
    if m := re.match(r"subject:\s*(.+)\n+", body, flags=re.I):
        subject, body = m.group(1).strip(), body[m.end():]
    detail = services.save_edit(con, did, subject, body)
    rep = services.check(con, did, subject, body)
    return [f"saved as revision {len(detail['revisions'])}. {_checks_line(rep)}"
            + ("" if rep["ok"] else "\n\nfix those and send *edit* again, or *send* is blocked.")]


def _send(con, st) -> list[str]:
    did = st.get("draft_id")
    if not did:
        return ["nothing to send yet. say *draft 1* first."]
    try:
        res = services.test_send(con, did)
    except services.SendBlocked as e:
        msgs = "; ".join(x["message"] for x in (e.report or {}).get("errors", [])[:3])
        return [f"not sent: {e}{(' (' + msgs + ')') if msgs else ''}."]
    where = ("a test copy went to your own inbox only." if res["kind"] == "test_sent"
             else "dry mode: wrote a .eml file, nothing left this machine.")
    return [f"{where}\nwhen you have sent it to them yourself, reply *sent* and i'll remind you to follow up in "
            f"{outreach.FOLLOW_UP_DAYS} days."]


def _skip(con, pv, st) -> list[str]:
    ranked, cur = st.get("ranked") or [], st.get("person_id")
    if cur in ranked and ranked.index(cur) + 1 < len(ranked):
        nxt = ranked[ranked.index(cur) + 1]
        st["person_id"], st["draft_id"] = nxt, None
        return [f"skipped. next up, #{ranked.index(nxt) + 1}:\n\n" + _profile_card(con, pv, nxt) + "\n\nsay *draft* to write to them."]
    st["draft_id"] = None
    return ["skipped. say *matches* to pick someone else."]


def _mark(con, st, kind: str) -> list[str]:
    pid = st.get("person_id")
    if not pid:
        return ["which founder? open one with its number first."]
    d = db.one(con, "SELECT current_revision_id AS r FROM drafts WHERE person_id=?", pid)
    if kind == "marked_sent" and not d:
        return ["there is no draft for them yet, so there is nothing to mark as sent."]
    outreach.add_event(con, pid, kind, d["r"] if d else None, "logged from chat")
    name = db.one(con, "SELECT name FROM people WHERE id=?", pid)["name"]
    return [{"marked_sent": f"logged: you wrote to {name}. i'll flag a follow-up in {outreach.FOLLOW_UP_DAYS} days.",
             "replied": f"nice. logged that {name} replied.",
             "bounced": f"logged a bounce for {name}. their address was wrong.",
             "closed": f"closed {name}. they won't show up for follow-ups."}[kind]]


def _status(con) -> str:
    rows = outreach.table(con)
    s = outreach.stats(rows)
    out = [f"contacted {s['founders_contacted']} · replied {s['replied']} · bounced {s['bounced']} · "
           f"follow-ups due {s['follow_up_due']} · drafts {s['drafts']}"]
    due = [r for r in rows if r["status"] == "follow_up_due"]
    if due:
        out.append("\nfollow up with:\n" + "\n".join(f"• {r['name']} ({r['company']})" for r in due))
    waiting = [r for r in rows if r["status"] == "marked_sent"]
    if waiting:
        out.append("\nwaiting on:\n" + "\n".join(f"• {r['name']}, follow up {r['follow_up_due'][:10]}" for r in waiting))
    return "\n".join(out)


def _help(pv) -> str:
    intro = "hi, i'm ieys 👀 i find indian startup founders you have something real in common with, and help you write to them."
    if not pv:
        return intro + "\n\nto start, paste your CV here (or send it as a PDF)."
    return (intro + "\n\n"
            "*matches* · who to write to\n*3* · why founder #3\n*draft 3* · write to them\n"
            "*edit* + new text · change the draft\n*send* · test copy to yourself\n*sent* · you emailed them yourself\n"
            "*replied* / *bounced* · log what happened\n*status* · your outreach and follow-ups\n"
            "paste a new CV any time to update your profile.")
