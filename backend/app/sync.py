"""Online, your workspace lives in one server instance's /tmp. Vercel can route the next request to another instance,
or recycle this one, and that workspace starts empty: the tracker said "nothing tracked yet" with seven drafts written.

The browser keeps the durable copy instead. Every write request returns a snapshot of YOUR rows (profile, drafts,
campaigns, tracker events, chat, research) with a revision number. Every request sends the revision the browser
holds; an instance that is behind answers 409, the browser posts its snapshot to /api/sync/import, and retries.
Only your own rows travel: the founder and startup data is the same seed on every instance and never leaves it.
Locally (one process, one .data folder) none of this runs.
"""
from __future__ import annotations

import sqlite3

from . import db

# parents before children, so foreign keys hold while importing
TABLES = ["profile_versions", "facts", "drafts", "draft_revisions", "draft_edits", "outreach_events", "research",
          "chat_sessions", "chat_messages", "campaigns", "sequence_messages", "settings"]
WHERE = {"facts": "profile_version_id IS NOT NULL",                     # your facts, not the seeded founder facts
         "settings": "key <> '_sync_rev' AND key NOT LIKE '%pass%' AND key NOT LIKE 'smtp%'"}
LIMIT = {"chat_messages": 300}
REV_KEY = "_sync_rev"


def rev(con: sqlite3.Connection) -> int:
    r = db.one(con, "SELECT value FROM settings WHERE key=?", REV_KEY)
    return int(r["value"]) if r else 0


def set_rev(con: sqlite3.Connection, n: int) -> None:
    con.execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (REV_KEY, str(n)))


def export(con: sqlite3.Connection) -> dict:
    out = {}
    for t in TABLES:
        where = f" WHERE {WHERE[t]}" if t in WHERE else ""
        if t in LIMIT:
            rows = db.rows(con, f"SELECT * FROM (SELECT * FROM {t}{where} ORDER BY id DESC LIMIT {LIMIT[t]}) ORDER BY id")
        else:
            rows = db.rows(con, f"SELECT * FROM {t}{where}")
        out[t] = rows
    return {"rev": rev(con), "tables": out}


def import_(con: sqlite3.Connection, snap: dict) -> int:
    """Replace this instance's copy of your rows with the browser's. Unknown tables and columns are ignored."""
    tables = snap.get("tables") or {}
    con.execute("PRAGMA foreign_keys = OFF")            # rows reference each other in both directions (drafts <-> revisions)
    try:
        for t in reversed(TABLES):
            where = f" WHERE {WHERE[t]}" if t in WHERE else ""
            con.execute(f"DELETE FROM {t}{where}")
        for t in TABLES:
            cols = {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
            for row in tables.get(t) or []:
                if not isinstance(row, dict):
                    continue
                if t == "settings" and (row.get("key") == REV_KEY or "pass" in str(row.get("key")) or str(row.get("key")).startswith("smtp")):
                    continue
                keep = {k: v for k, v in row.items() if k in cols}
                if t == "facts" and (not keep.get("profile_version_id") or
                                     con.execute("SELECT 1 FROM facts WHERE id=? AND profile_version_id IS NULL", (keep.get("id"),)).fetchone()):
                    continue                            # never let a snapshot overwrite seeded founder facts
                if keep:
                    names = ", ".join(keep)
                    marks = ", ".join("?" for _ in keep)
                    con.execute(f"INSERT OR REPLACE INTO {t}({names}) VALUES({marks})", list(keep.values()))
        n = int(snap.get("rev") or 0)
        set_rev(con, n)
    finally:
        con.execute("PRAGMA foreign_keys = ON")
    return n

