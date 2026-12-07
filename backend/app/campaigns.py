"""Campaigns: write to many founders at once, review every email, then send them and their follow-ups on a schedule.

A campaign is a list of founders and a list of days, e.g. [0, 4, 10]: the first email, a follow-up 4 days after it
and a last note 10 days after it.

* Step 0 is the founder's normal draft, so it has the research, claims, checks and revisions of the write page.
  Follow-ups are short and written by code from the same claims: one new proof, their hard question, a close.
  Every step runs the same validator before it can be approved, and again right before it goes out.
* Nothing goes out unapproved. "Approve" only takes messages whose checks pass.
* A reply, bounce or close logged for a founder stops every step of theirs that has not gone out.
* A follow-up is due N days after the first email actually went out, never before the step before it.
* Sending: with "send to founders" on (Settings, local only), due messages go by SMTP to the founder's verified or
  published address, threaded under the first email, within the daily limit. With it off (the default), due
  messages are written as .eml files for you to send yourself, then you mark them sent.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone

from . import config, db, delivery, drafting, matching, outreach, services
from .validation import footer_lines, validate

DEFAULT_STEPS = [0, 4, 10]
SENDABLE = {"verified", "published_named", "published_for_applicants"}    # addresses ieys may send to by itself
STOPPERS = {"replied", "bounced", "closed"}
SEQUENCE_CLAIMS = [   # the follow-up framing is a statement about my own emails, so it is a claim on my side
    {"id": "q1", "side": "me", "kind": "sequence", "text": "a follow-up to my earlier email",
     "phrasing": "following up on my earlier email"},
    {"id": "q2", "side": "me", "kind": "sequence", "text": "my last note on this",
     "phrasing": "this is my last note on this"},
]


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso(t: datetime) -> str:
    return t.isoformat(timespec="seconds")


# --- create and fill -----------------------------------------------------------------------------------------
def create(con: sqlite3.Connection, name: str, person_ids: list[int], steps: list[int] | None = None) -> dict:
    steps = sorted({int(d) for d in (steps or DEFAULT_STEPS)})
    if not steps or steps[0] != 0 or len(steps) > 4 or steps[-1] > 60:
        raise ValueError("steps are days after the first email: start at 0, at most 4 steps, within 60 days")
    if not name.strip():
        raise ValueError("give the campaign a name")
    cid = con.execute("INSERT INTO campaigns(name, steps_json) VALUES(?,?)", (name.strip()[:80], db.j(steps))).lastrowid
    add_members(con, cid, person_ids)
    return detail(con, cid)


def add_members(con: sqlite3.Connection, cid: int, person_ids: list[int]) -> None:
    steps = db.unj(_campaign(con, cid)["steps_json"])
    for pid in dict.fromkeys(int(p) for p in person_ids):
        if not db.one(con, "SELECT id FROM people WHERE id=? AND confirmed=1", pid):
            raise ValueError(f"person {pid} is not a confirmed founder or hiring contact")
        for step in range(len(steps)):
            con.execute("INSERT OR IGNORE INTO sequence_messages(campaign_id, person_id, step) VALUES(?,?,?)", (cid, pid, step))


def remove_member(con: sqlite3.Connection, cid: int, pid: int) -> None:
    sent = db.one(con, "SELECT id FROM sequence_messages WHERE campaign_id=? AND person_id=? AND status IN ('sent','exported')",
                  cid, pid)
    if sent:
        raise ValueError("an email to this founder already went out; skip the rest instead")
    con.execute("DELETE FROM sequence_messages WHERE campaign_id=? AND person_id=?", (cid, pid))


def prepare(con: sqlite3.Connection, cid: int, pid: int, live: bool = True) -> dict:
    """Write (or reuse) the first email, then write the follow-ups from its claims. One founder per call, so the
    browser can show progress across a long list and no single request runs for minutes."""
    msgs = _messages(con, cid, pid)
    if not msgs:
        raise ValueError("not in this campaign")
    d = db.one(con, "SELECT id FROM drafts WHERE person_id=?", pid)
    draft_id = d["id"] if d else services.generate(con, pid, pitch=True, live=live)["id"]
    con.execute("UPDATE sequence_messages SET draft_id=? WHERE campaign_id=? AND person_id=? AND step=0", (draft_id, cid, pid))
    first = services.current_revision(con, draft_id)
    claims = db.unj(first["claims_json"])
    steps = db.unj(_campaign(con, cid)["steps_json"])
    for m in msgs:
        if m["step"] == 0 or m["status"] not in ("pending",):
            continue
        subject, body, used = follow_up(con, pid, first["subject"], first["body"], claims, m["step"], len(steps) - 1)
        con.execute("UPDATE sequence_messages SET subject=?, body=?, claims_json=? WHERE id=?",
                    (subject, body, db.j(used + SEQUENCE_CLAIMS), m["id"]))
    return member(con, cid, pid)


def follow_up(con: sqlite3.Connection, pid: int, first_subject: str, first_body: str, claims: list[dict],
              step: int, last_step: int) -> tuple[str, str, list[dict]]:
    """Short, sourced follow-ups. The middle ones add one proof the first email did not use and ask their hard
    question; the last one is a one-line close. Same voice rules as every draft."""
    person = db.one(con, "SELECT * FROM people WHERE id=?", pid)
    startup = db.one(con, "SELECT * FROM startups WHERE id=?", person["startup_id"])
    pv = services.active_profile(con)
    kernel, voice = pv["kernel"], config.voice()
    claims = list(claims)
    product = next((c for c in claims if c["kind"] == "product"), None)
    observation = drafting.normalize_style((product or {}).get("phrasing", "").rstrip(".") + ".") if product else ""
    hello = f"hi {drafting._first_name(person['name'])},"
    subject = first_subject if first_subject.startswith("re: ") else f"re: {first_subject}"
    if step < last_step:
        projects = [c for c in claims if c["kind"] == "project"]
        unused = [c for c in projects if c["phrasing"] and c["phrasing"].split(",")[0] not in first_body.lower()]
        extra = _extra_project(con, pv, startup, first_body, claims)
        proof = (unused or ([extra] if extra else []) or projects or [None])[0]
        if extra and proof is extra:
            claims.append(extra)
        lines = [hello, "", f"{SEQUENCE_CLAIMS[0]['phrasing']}. {observation}".strip()]
        if proof:
            lines += ["", f"{proof['phrasing']} ({proof['url']})." if proof.get("url") else proof["phrasing"] + "."]
        lines += ["", startup["hard_question"] or voice.get("close_questions", ["open to a short chat about it?"])[0]]
    else:
        close = voice.get("close_questions", ["open to a short chat about it?"])[pid % max(1, len(voice.get("close_questions", [1])))]
        lines = [hello, "", f"{SEQUENCE_CLAIMS[1]['phrasing']}. {observation}".strip(), "", close]
    lines += [""] + footer_lines(kernel, voice)
    return subject, "\n".join(lines), claims


def _extra_project(con, pv, startup, first_body: str, claims: list[dict]) -> dict | None:
    """A project of mine the first email did not mention, preferring one that shares their themes."""
    used = {c["id"] for c in claims}
    themes = set(db.unj(startup["themes_json"]))
    rows = db.rows(con, "SELECT * FROM facts WHERE profile_version_id=? AND kind='project'", pv["id"])
    rows = [r for r in rows if f"m{r['id']}" not in used and (r["phrasing"] or "").split(",")[0] not in first_body.lower()]
    rows.sort(key=lambda r: (-len(themes & set(db.unj(r["themes_json"]))), r["id"]))
    if not rows:
        return None
    r = rows[0]
    return {"id": f"m{r['id']}", "side": "me", "kind": "project", "text": r["text"], "phrasing": r["phrasing"],
            "url": r["source_url"], "source": r["source_ref"]}


# --- edit and review -----------------------------------------------------------------------------------------
def check_message(con: sqlite3.Connection, m: dict) -> dict:
    if m["step"] == 0:
        if not m["draft_id"]:
            return {"ok": False, "errors": [{"code": "not_written", "message": "not written yet"}], "warnings": []}
        cur = services.current_revision(con, m["draft_id"])
        return services.check(con, m["draft_id"], cur["subject"], cur["body"])
    if not m["body"]:
        return {"ok": False, "errors": [{"code": "not_written", "message": "not written yet"}], "warnings": []}
    pv = services.active_profile(con)
    return validate(m["subject"], m["body"], db.unj(m["claims_json"]), pv["kernel"], config.voice(),
                    drafting.known_entities(con, pv["kernel"]))


def edit_message(con: sqlite3.Connection, mid: int, subject: str, body: str) -> dict:
    m = db.one(con, "SELECT * FROM sequence_messages WHERE id=?", mid)
    if not m:
        raise ValueError("no such message")
    if m["step"] == 0:
        raise ValueError("edit the first email on the founder's page; it is their draft")
    if m["status"] in ("sent", "exported"):
        raise ValueError("this one already went out")
    con.execute("UPDATE sequence_messages SET subject=?, body=?, status='pending' WHERE id=?", (subject.strip(), body, mid))
    return member(con, m["campaign_id"], m["person_id"])


def approve(con: sqlite3.Connection, cid: int, pid: int | None = None) -> dict:
    """Approve every pending message that passes its checks; the rest stay pending with their errors shown."""
    approved, held = 0, 0
    for m in db.rows(con, "SELECT * FROM sequence_messages WHERE campaign_id=? AND status='pending'"
                          + (" AND person_id=?" if pid else ""), *([cid, pid] if pid else [cid])):
        if check_message(con, m)["ok"]:
            con.execute("UPDATE sequence_messages SET status='approved' WHERE id=?", (m["id"],))
            approved += 1
        else:
            held += 1
    return {"approved": approved, "held_back": held}


def skip(con: sqlite3.Connection, cid: int, pid: int) -> dict:
    con.execute("""UPDATE sequence_messages SET status='skipped' WHERE campaign_id=? AND person_id=?
                   AND status IN ('pending','approved')""", (cid, pid))
    return member(con, cid, pid)


def set_status(con: sqlite3.Connection, cid: int, status: str) -> dict:
    if status not in ("active", "paused", "archived"):
        raise ValueError("status must be active, paused or archived")
    con.execute("UPDATE campaigns SET status=? WHERE id=?", (status, cid))
    return detail(con, cid)


# --- schedule and send ----------------------------------------------------------------------------------------
def _stopped(con, pid: int) -> str | None:
    e = db.one(con, f"""SELECT kind FROM outreach_events WHERE person_id=? AND kind IN ({",".join("?" * len(STOPPERS))})
                        ORDER BY at DESC LIMIT 1""", pid, *STOPPERS)
    return e["kind"] if e else None


def due_at(msgs: list[dict], steps: list[int], step: int) -> datetime | None:
    """Step 0 is due once approved. Step k is due steps[k] days after step 0 went out, and never before step k-1."""
    if step == 0:
        return _now() - timedelta(seconds=1)
    first = next((m for m in msgs if m["step"] == 0), None)
    prev = next((m for m in msgs if m["step"] == step - 1), None)
    if not first or not first["sent_at"] or not prev or prev["status"] not in ("sent", "exported") or not prev["sent_at"]:
        return None
    return datetime.fromisoformat(first["sent_at"]) + timedelta(days=steps[step])


def sent_last_24h(con) -> int:
    since = _iso(_now() - timedelta(hours=24))
    return con.execute("SELECT COUNT(*) FROM outreach_events WHERE kind='sent' AND at>=?", (since,)).fetchone()[0]


def send_due(con: sqlite3.Connection, cid: int, now: datetime | None = None) -> dict:
    """Send (or export) every approved message that is due. Returns what happened to each, and why not."""
    now = now or _now()
    camp = _campaign(con, cid)
    if camp["status"] != "active":
        raise ValueError(f"campaign is {camp['status']}")
    steps = db.unj(camp["steps_json"])
    live, why_not = delivery.founder_sending_ready()
    limit = delivery.effective()["daily_limit"]
    pv = services.active_profile(con)
    sender = (pv or {}).get("kernel", {}).get("name", "")
    results = []
    for pid in [r["person_id"] for r in db.rows(con, "SELECT DISTINCT person_id FROM sequence_messages WHERE campaign_id=? ORDER BY person_id", cid)]:
        msgs = _messages(con, cid, pid)
        stop = _stopped(con, pid)
        if stop:
            con.execute("""UPDATE sequence_messages SET status='stopped', detail=? WHERE campaign_id=? AND person_id=?
                           AND status IN ('pending','approved')""", (f"stopped: {stop}", cid, pid))
            continue
        for m in msgs:
            if m["status"] != "approved":
                continue
            due = due_at(msgs, steps, m["step"])
            if not due or due > now:
                break                                   # later steps wait for this one
            if m["step"] == 0 and _contacted(con, pid):
                con.execute("UPDATE sequence_messages SET status='skipped', detail=? WHERE id=?",
                            ("already contacted outside this campaign", m["id"]))
                results.append(_res(m, "skipped", "already contacted outside this campaign"))
                break
            rep = check_message(con, m)
            if not rep["ok"]:
                con.execute("UPDATE sequence_messages SET status='pending', detail=? WHERE id=?",
                            ("checks failed again: " + "; ".join(e["message"] for e in rep["errors"])[:300], m["id"]))
                results.append(_res(m, "held", "checks failed; back to review"))
                break
            subject, body = _text(con, m)
            first = msgs[0]
            if live:
                if sent_last_24h(con) >= limit:
                    results.append(_res(m, "waiting", f"daily limit of {limit} reached"))
                    return {"results": results, "live": live, "why_not_live": why_not}
                contact = matching.best_contact(con, pid)
                to = contact.get("compose_to")
                if contact["label"] not in SENDABLE or not to:
                    results.append(_res(m, "waiting", f"no verified or published address ({contact['label']}); send it yourself"))
                    break
                msg = delivery.founder_message(subject, body, to, sender, first["message_id"] if m["step"] else None)
                try:
                    delivery.send_to_founder(msg, to)
                except (delivery.SendGuardError, OSError) as e:
                    results.append(_res(m, "failed", str(e)[:200]))
                    break
                path = delivery.write_eml(msg, f"{pid}-step{m['step']}")
                con.execute("""UPDATE sequence_messages SET status='sent', sent_at=?, message_id=?, eml_path=?, detail=?
                               WHERE id=?""", (_iso(now), msg["Message-ID"], str(path), f"sent to {to}", m["id"]))
                outreach.add_event(con, pid, "sent", _rev(con, m), f"campaign {cid}, step {m['step']}: sent to {to}",
                                   str(path), at=_iso(now))
                results.append(_res(m, "sent", f"sent to {to}"))
            else:
                p = db.one(con, "SELECT p.name, s.name AS company FROM people p JOIN startups s ON s.id=p.startup_id WHERE p.id=?", pid)
                msg = delivery.build_message(subject, body.rstrip() + "\n\n" + delivery.OPT_OUT, f"{p['name']} ({p['company']})", sender)
                path = delivery.write_eml(msg, f"{pid}-step{m['step']}")
                con.execute("UPDATE sequence_messages SET status='exported', eml_path=?, detail=? WHERE id=?",
                            (str(path), "written as .eml; send it yourself, then mark it sent", m["id"]))
                outreach.add_event(con, pid, "previewed", _rev(con, m), f"campaign {cid}, step {m['step']}: .eml written", str(path))
                results.append(_res(m, "exported", why_not))
            break                                        # one step per founder per run
    return {"results": results, "live": live, "why_not_live": why_not}


def mark_sent(con: sqlite3.Connection, mid: int) -> dict:
    """You sent an exported message yourself. This starts the clock for the next step."""
    m = db.one(con, "SELECT * FROM sequence_messages WHERE id=?", mid)
    if not m or m["status"] not in ("exported", "approved"):
        raise ValueError("only an approved or exported message can be marked sent")
    now = _iso(_now())
    con.execute("UPDATE sequence_messages SET status='sent', sent_at=?, detail=? WHERE id=?", (now, "sent by me", mid))
    outreach.add_event(con, m["person_id"], "marked_sent", _rev(con, m),
                       f"campaign {m['campaign_id']}, step {m['step']}: sent by me from my own mail client", at=now)
    return member(con, m["campaign_id"], m["person_id"])


def _contacted(con, pid) -> bool:
    return bool(db.one(con, "SELECT id FROM outreach_events WHERE person_id=? AND kind IN ('marked_sent','sent')", pid))


def _rev(con, m) -> int | None:
    if m["step"] == 0 and m["draft_id"]:
        return services.current_revision(con, m["draft_id"])["id"]
    return None


def _text(con, m) -> tuple[str, str]:
    if m["step"] == 0:
        cur = services.current_revision(con, m["draft_id"])
        return cur["subject"], cur["body"]
    return m["subject"], m["body"]


def _res(m, what, why) -> dict:
    return {"message_id": m["id"], "person_id": m["person_id"], "step": m["step"], "result": what, "detail": why}


# --- read -----------------------------------------------------------------------------------------------------
def _campaign(con, cid) -> dict:
    c = db.one(con, "SELECT * FROM campaigns WHERE id=?", cid)
    if not c:
        raise LookupError("no such campaign")
    return c


def _messages(con, cid, pid) -> list[dict]:
    return db.rows(con, "SELECT * FROM sequence_messages WHERE campaign_id=? AND person_id=? ORDER BY step", cid, pid)


def member(con: sqlite3.Connection, cid: int, pid: int) -> dict:
    steps = db.unj(_campaign(con, cid)["steps_json"])
    p = db.one(con, """SELECT p.id, p.name, p.role, s.name AS company, s.id AS startup_id FROM people p
                      JOIN startups s ON s.id=p.startup_id WHERE p.id=?""", pid)
    msgs = _messages(con, cid, pid)
    out = []
    for m in msgs:
        subject, body = _text(con, m) if (m["draft_id"] or m["body"]) else ("", "")
        rep = check_message(con, m) if m["status"] in ("pending", "approved") else None
        due = due_at(msgs, steps, m["step"]) if m["status"] == "approved" else None
        out.append({"id": m["id"], "step": m["step"], "day": steps[m["step"]], "status": m["status"], "subject": subject,
                    "body": body, "draft_id": m["draft_id"], "sent_at": m["sent_at"], "detail": m["detail"],
                    "eml": re.sub(r".*[\\/]", "", m["eml_path"]) if m["eml_path"] else None,
                    "due_at": _iso(due) if due else None,
                    "ok": rep["ok"] if rep else None, "errors": rep["errors"] if rep else [],
                    "warnings": len(rep["warnings"]) if rep else 0})
    contact = matching.best_contact(con, pid)
    return {**p, "messages": out, "stopped": _stopped(con, pid),
            "contact": {k: contact.get(k) for k in ("label", "address", "compose_to")},
            "sendable": contact["label"] in SENDABLE and bool(contact.get("compose_to"))}


def detail(con: sqlite3.Connection, cid: int) -> dict:
    c = _campaign(con, cid)
    pids = [r["person_id"] for r in db.rows(con, "SELECT DISTINCT person_id FROM sequence_messages WHERE campaign_id=? ORDER BY person_id", cid)]
    members = [member(con, cid, pid) for pid in pids]
    live, why = delivery.founder_sending_ready()
    return {"id": c["id"], "name": c["name"], "status": c["status"], "steps": db.unj(c["steps_json"]),
            "created_at": c["created_at"], "members": members, "stats": _stats(members),
            "sending": {"live": live, "why_not": why, "daily_limit": delivery.effective()["daily_limit"],
                        "sent_last_24h": sent_last_24h(con)}}


def _stats(members: list[dict]) -> dict:
    flat = [m for x in members for m in x["messages"]]
    return {"founders": len(members),
            "written": sum(1 for x in members if x["messages"] and x["messages"][0]["draft_id"]),
            "to_review": sum(1 for m in flat if m["status"] == "pending" and (m["body"] or m["draft_id"])),
            "approved": sum(1 for m in flat if m["status"] == "approved"),
            "due_now": sum(1 for m in flat if m["status"] == "approved" and m["due_at"] and m["due_at"] <= _iso(_now())),
            "sent": sum(1 for m in flat if m["status"] == "sent"),
            "exported": sum(1 for m in flat if m["status"] == "exported"),
            "replied": sum(1 for x in members if x["stopped"] == "replied"),
            "stopped": sum(1 for x in members if x["stopped"])}


def list_all(con: sqlite3.Connection) -> list[dict]:
    out = []
    for c in db.rows(con, "SELECT * FROM campaigns WHERE status<>'archived' ORDER BY id DESC"):
        d = detail(con, c["id"])
        out.append({k: d[k] for k in ("id", "name", "status", "steps", "created_at", "stats")})
    return out
