"""SQLite schema and a tiny connection helper. One file, no ORM.

Three design rules from DECISIONS.md show up directly in the schema:
  1. every fact has exactly one owner (a person, a startup, or a profile version)
  2. finding an address and checking it are separate rows (email_candidates vs email_checks)
  3. drafts are revisions and tracker events point at the exact revision used
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS startups (
  id INTEGER PRIMARY KEY,
  slug TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  domain TEXT,
  website TEXT,
  city TEXT,
  country TEXT,
  one_liner TEXT,
  description TEXT,
  themes_json TEXT DEFAULT '[]',
  tags_json TEXT DEFAULT '[]',
  batch TEXT,
  founded_year INTEGER,
  team_size INTEGER,
  hiring INTEGER DEFAULT 0,
  pay_signal TEXT,            -- human readable, e.g. "founding engineer: 24-48 lakh/yr (YC job post)"
  pay_floor_ok INTEGER,       -- 1 yes, 0 no, NULL unknown
  remote_signal TEXT,
  subject_topic TEXT,
  hard_question TEXT,
  why_i_want_this TEXT,
  discovery TEXT,
  source_url TEXT,
  source_note TEXT,
  added_on TEXT
);

CREATE TABLE IF NOT EXISTS people (
  id INTEGER PRIMARY KEY,
  startup_id INTEGER NOT NULL REFERENCES startups(id),
  name TEXT NOT NULL,
  role TEXT,
  is_founder INTEGER DEFAULT 1,
  bio TEXT,
  education_json TEXT DEFAULT '[]',
  past_companies_json TEXT DEFAULT '[]',
  linkedin_url TEXT,          -- stored as a link only; never fetched
  twitter_url TEXT,
  site_url TEXT,
  confirmed INTEGER DEFAULT 0,  -- 1 when a public page we fetched names this person at this company
  confirm_url TEXT,
  source_urls_json TEXT DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS profile_versions (
  id INTEGER PRIMARY KEY,
  version INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft',   -- draft | confirmed
  kernel_json TEXT NOT NULL,
  source_name TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS facts (
  id INTEGER PRIMARY KEY,
  person_id INTEGER REFERENCES people(id),
  startup_id INTEGER REFERENCES startups(id),
  profile_version_id INTEGER REFERENCES profile_versions(id),
  kind TEXT NOT NULL,          -- product | founder_bio | education | past_company | hiring | pay | project | skill | answer ...
  about TEXT NOT NULL,         -- founder | company | me
  text TEXT NOT NULL,          -- the claim, in plain words
  phrasing TEXT,               -- approved lowercase phrasing the writer may use
  source_url TEXT,             -- public facts
  source_ref TEXT,             -- private facts: "cv p1 Projects" or "answer q2"
  excerpt TEXT,                -- the words on the source that support the claim
  confidence REAL DEFAULT 1.0,
  value_json TEXT,             -- structured value for profile facts (e.g. {"role":..,"company":..})
  themes_json TEXT,            -- product themes a project fact demonstrates
  CHECK ((person_id IS NOT NULL) + (startup_id IS NOT NULL) + (profile_version_id IS NOT NULL) = 1)
);

CREATE TABLE IF NOT EXISTS email_candidates (
  id INTEGER PRIMARY KEY,
  person_id INTEGER REFERENCES people(id),
  startup_id INTEGER NOT NULL REFERENCES startups(id),
  address TEXT NOT NULL,       -- masked in the committed seed unless the company published it
  address_public INTEGER DEFAULT 0,
  method TEXT NOT NULL,        -- published_named | pattern_supported | pattern_guess | role_inbox
  pattern TEXT,
  source_url TEXT,
  discovered_at TEXT
);

CREATE TABLE IF NOT EXISTS email_checks (
  id INTEGER PRIMARY KEY,
  candidate_id INTEGER NOT NULL REFERENCES email_candidates(id),
  syntax_ok INTEGER,
  mx_ok INTEGER,
  mx_host TEXT,
  provider TEXT,               -- google | microsoft | zoho | other
  is_role INTEGER,
  is_disposable INTEGER,
  catch_all INTEGER,           -- 1, 0, NULL when not established
  smtp_code INTEGER,
  status TEXT NOT NULL,        -- verified | catch_all | unknown | invalid | role_inbox | not_checked
  reason TEXT,
  seconds REAL,
  checked_at TEXT
);

CREATE TABLE IF NOT EXISTS drafts (
  id INTEGER PRIMARY KEY,
  person_id INTEGER NOT NULL REFERENCES people(id),
  current_revision_id INTEGER,
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS draft_revisions (
  id INTEGER PRIMARY KEY,
  draft_id INTEGER NOT NULL REFERENCES drafts(id),
  rev INTEGER NOT NULL,
  origin TEXT NOT NULL,        -- model | template | user_edit
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  profile_version_id INTEGER,
  claims_json TEXT DEFAULT '[]',
  report_json TEXT DEFAULT '{}',
  run_id INTEGER,
  body_hash TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS draft_edits (
  id INTEGER PRIMARY KEY,
  draft_id INTEGER NOT NULL,
  before_revision_id INTEGER,
  after_revision_id INTEGER,
  before TEXT,
  after TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS outreach_events (
  id INTEGER PRIMARY KEY,
  person_id INTEGER NOT NULL REFERENCES people(id),
  draft_revision_id INTEGER,
  kind TEXT NOT NULL,          -- previewed | test_sent | marked_sent | replied | bounced | closed | note
  detail TEXT,
  eml_path TEXT,
  at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY,
  step TEXT NOT NULL,          -- parse_cv | draft | rank ...
  person_id INTEGER,
  model TEXT,                  -- ollama model name, or "deterministic"
  depth TEXT,                  -- full | light | skip (planner decision)
  prompt TEXT,
  retrieved_json TEXT,
  output TEXT,
  tokens_in INTEGER,
  tokens_out INTEGER,
  seconds REAL,
  ok INTEGER,
  note TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS voice_suggestions (
  id INTEGER PRIMARY KEY,
  rule TEXT NOT NULL,
  value TEXT NOT NULL,
  evidence_json TEXT,
  status TEXT DEFAULT 'pending',   -- pending | kept | declined
  created_at TEXT DEFAULT (datetime('now'))
);

-- chat channel (web, sms, whatsapp): one row per sender with the conversation state, plus a message log
CREATE TABLE IF NOT EXISTS chat_sessions (
  sender TEXT PRIMARY KEY,          -- "web", "twilio:whatsapp:+91...", "wa:91..."
  state_json TEXT NOT NULL DEFAULT '{}',
  updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chat_messages (
  id INTEGER PRIMARY KEY,
  sender TEXT NOT NULL,
  direction TEXT NOT NULL CHECK (direction IN ('in','out')),
  text TEXT NOT NULL,
  card_json TEXT,
  at TEXT DEFAULT (datetime('now'))
);

-- product research per startup and profile version (the brief cites snippets of their pages)
CREATE TABLE IF NOT EXISTS research (
  startup_id INTEGER NOT NULL,
  profile_version_id INTEGER NOT NULL,
  brief_json TEXT NOT NULL,
  created_at TEXT DEFAULT (datetime('now')),
  PRIMARY KEY (startup_id, profile_version_id)
);

-- campaigns: a group of founders, one first email each plus timed follow-ups. Step 0 IS the founder's draft
-- (edited on the write page, with its revisions); later steps keep their own text. A reply, bounce or close
-- in outreach_events stops every step that has not gone out.
CREATE TABLE IF NOT EXISTS campaigns (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  steps_json TEXT NOT NULL DEFAULT '[0, 4, 10]',   -- days after the first email for each step
  status TEXT NOT NULL DEFAULT 'active',            -- active | paused | archived
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sequence_messages (
  id INTEGER PRIMARY KEY,
  campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
  person_id INTEGER NOT NULL REFERENCES people(id),
  step INTEGER NOT NULL,
  draft_id INTEGER,            -- step 0 only: the founder's draft
  subject TEXT,                -- follow-ups only
  body TEXT,
  claims_json TEXT DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | skipped | exported | sent | stopped
  sent_at TEXT,
  message_id TEXT,             -- so follow-ups thread under the first email
  eml_path TEXT,
  detail TEXT,
  UNIQUE (campaign_id, person_id, step)
);

-- settings you change in the UI (smtp, your own addresses). Lives in .data/, never in git.
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(kind, ref_id UNINDEXED, name, body);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(path or config.APP_DB, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


@contextmanager
def tx(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    con = connect(path)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(chat_messages)")}
    if "card_json" not in cols:          # added later: older runtimes get the column without losing their chat
        con.execute("ALTER TABLE chat_messages ADD COLUMN card_json TEXT")


def rows(con: sqlite3.Connection, sql: str, *args: Any) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(con: sqlite3.Connection, sql: str, *args: Any) -> dict | None:
    r = con.execute(sql, args).fetchone()
    return dict(r) if r else None


def j(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


def unj(v: str | None, default: Any = None) -> Any:
    if not v:
        return default if default is not None else []
    return json.loads(v)
