"""The run ledger: what each step cost in seconds and tokens, and what it saw. Read by the Inspector."""
from __future__ import annotations

import sqlite3
from typing import Any

from . import db


def record(con: sqlite3.Connection, run: dict[str, Any], person_id: int | None = None,
           retrieved: Any = None, depth: str | None = None) -> int:
    cur = con.execute(
        """INSERT INTO runs(step,person_id,model,depth,prompt,retrieved_json,output,tokens_in,tokens_out,seconds,ok,note)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (run.get("step"), person_id, run.get("model"), depth or run.get("depth"), run.get("prompt"),
         db.j(retrieved) if retrieved is not None else None, run.get("output"), run.get("tokens_in"),
         run.get("tokens_out"), run.get("seconds"), int(bool(run.get("ok"))), run.get("note")))
    return cur.lastrowid
