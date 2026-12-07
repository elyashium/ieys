"""Tracker state is derived from an append-only event log, so nothing is ever overwritten.

Events: previewed (dry .eml) | test_sent (copy to myself) | marked_sent (I sent it myself, outside the tool)
        | sent (ieys sent it to the founder, opt-in) | replied | bounced | closed | note
Only `marked_sent` and `sent` count as contacting a founder and start the follow-up clock. A preview or a self-test
never changes founder-contact counts. "Sent" and "delivered" are different: we only know delivery failed
when I log a bounce.
"""
from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, timedelta, timezone

from . import db

FOLLOW_UP_DAYS = 5


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
TERMINAL = {"replied", "bounced", "closed"}
CONTACT = {"marked_sent", "sent"}


def status_for(events: list[dict], now: datetime | None = None) -> dict:
    now = now or _utcnow()
    status, last_sent, last_at, test_count = "drafted", None, None, 0
    for e in sorted(events, key=lambda e: (e["at"], e["id"])):
        k = e["kind"]
        last_at = e["at"]
        if k == "test_sent":
            test_count += 1
            if status in ("drafted", "previewed"):
                status = "test_sent"
        elif k == "previewed":
            if status == "drafted":
                status = "previewed"
        elif k in CONTACT:
            status, last_sent = "marked_sent", datetime.fromisoformat(e["at"])
        elif k in TERMINAL:
            status = k
    due = None
    if status == "marked_sent" and last_sent:
        due = last_sent + timedelta(days=FOLLOW_UP_DAYS)
        if due <= now:
            status = "follow_up_due"
    return {"status": status, "follow_up_due": due.isoformat(timespec="minutes") if due else None,
            "last_event_at": last_at, "test_sends": test_count,
            "contacted": any(e["kind"] in CONTACT for e in events)}


def add_event(con: sqlite3.Connection, person_id: int, kind: str, revision_id: int | None = None,
              detail: str | None = None, eml_path: str | None = None, at: str | None = None) -> int:
    cur = con.execute("INSERT INTO outreach_events(person_id,draft_revision_id,kind,detail,eml_path,at) VALUES(?,?,?,?,?,?)",
                      (person_id, revision_id, kind, detail, eml_path,
                       at or _utcnow().isoformat(timespec="seconds")))
    return cur.lastrowid


def table(con: sqlite3.Connection) -> list[dict]:
    people = db.rows(con, """SELECT DISTINCT p.id, p.name, p.role, s.name AS company, s.slug FROM outreach_events e
                            JOIN people p ON p.id=e.person_id JOIN startups s ON s.id=p.startup_id""")
    drafted = db.rows(con, """SELECT p.id, p.name, p.role, s.name AS company, s.slug FROM drafts d
                             JOIN people p ON p.id=d.person_id JOIN startups s ON s.id=p.startup_id""")
    seen, out = set(), []
    for p in people + drafted:
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        ev = db.rows(con, "SELECT * FROM outreach_events WHERE person_id=? ORDER BY at, id", p["id"])
        st = status_for(ev)
        notes = [e["detail"] for e in ev if e["kind"] == "note" and e["detail"]]
        out.append({**p, **st, "events": ev, "notes": notes})
    order = {"follow_up_due": 0, "marked_sent": 1, "replied": 2, "test_sent": 3, "previewed": 4, "drafted": 5,
             "bounced": 6, "closed": 7}
    out.sort(key=lambda r: (order.get(r["status"], 9), r["company"]))
    return out


def stats(rows: list[dict]) -> dict:
    return {"founders_contacted": sum(r["contacted"] for r in rows),
            "replied": sum(r["status"] == "replied" for r in rows),
            "bounced": sum(r["status"] == "bounced" for r in rows),
            "follow_up_due": sum(r["status"] == "follow_up_due" for r in rows),
            "self_tests": sum(r["test_sends"] for r in rows),
            "drafts": len(rows)}


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["person", "role", "company", "status", "last_event_at", "follow_up_due", "self_tests", "notes"])
    for r in rows:
        w.writerow([r["name"], r["role"], r["company"], r["status"], r["last_event_at"] or "", r["follow_up_due"] or "",
                    r["test_sends"], " | ".join(r["notes"])])
    return buf.getvalue()
