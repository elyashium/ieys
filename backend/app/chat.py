"""ieys as a chat bot. One engine; the web chat, SMS and WhatsApp are thin adapters around `handle()`.

The bot does nothing the web app does not do. It calls the same services, so a draft made on WhatsApp is
the same draft on the Emails screen, checked by the same validators and sent through the same guard.

Commands are matched with plain rules, not a model, so every reply can be explained and nothing is guessed.
A conversation is a small state machine stored per sender:

    idle --(paste CV / send PDF)--> confirm --yes--> q1 -> q2 -> q3 --> idle (profile saved)
    idle: matches [in <city>] [<theme>] | more | <n or name> | draft <n or name> | research | rewrite
          | send | edit ... | skip | sent | replied | status | me | help

Every reply is plain text, so SMS and WhatsApp work as they are. The web chat also gets a "card" with the same
facts as structured data, which it draws as a match list, a founder card, a draft or a research brief.
Rules come first. Only when no rule matches, and a model is configured, the model maps the message to one of
the same commands; it never writes a reply itself.
"""
from __future__ import annotations

import re
import sqlite3

from . import config, db, ledger, llm, matching, outreach, profile, research, services
from .vocab import themes_in


class Reply(str):
    """A chat bubble: its text for every channel, plus an optional card for the web chat."""
    card: dict | None = None

    def __new__(cls, text: str, card: dict | None = None):
        r = super().__new__(cls, text)
        r.card = card
        return r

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
    card = getattr(text, "card", None)
    con.execute("INSERT INTO chat_messages(sender, direction, text, card_json) VALUES(?,?,?,?)",
                (sender, direction, str(text), db.j(card) if card else None))


def history(con: sqlite3.Connection, sender: str, limit: int = 200) -> list[dict]:
    out = list(reversed(db.rows(con, """SELECT direction, text, card_json, at FROM chat_messages WHERE sender=?
                                        ORDER BY id DESC LIMIT ?""", sender, limit)))
    for m in out:
        raw = m.pop("card_json")
        m["card"] = db.unj(raw) if raw else None
    return out


def chips(con: sqlite3.Connection, sender: str) -> list[str]:
    """What to suggest next, from where the conversation is."""
    st = _load(con, sender)
    stage = st.get("stage", "idle")
    if stage == "confirm":
        return ["yes", "no"]
    if stage in ("q1", "q2", "q3"):
        return ["skip"]
    if not services.active_profile(con):
        return ["help"]
    if st.get("view") == "list":
        return ["draft 1", "research 1", "2"] + (["more"] if st.get("offset", 0) + PAGE < len(st.get("ranked") or []) else []) + ["status"]
    if st.get("draft_id"):
        return ["rewrite", "send", "sent", "skip", "status"]
    if st.get("person_id"):
        return ["draft", "research", "skip", "matches"]
    return ["matches", "matches in Bengaluru", "matches voice", "status", "me"]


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
def _route(con: sqlite3.Connection, st: dict, text: str, understood: bool = False) -> list[str]:
    low = re.sub(r"\s+", " ", text.lower()).strip(" .!?")
    st.pop("view", None)              # _page sets it again when the answer is a list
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

    if low in ("me", "my profile", "about me", "what do you know about me", "whoami"):
        return [_me(con, pv)]
    if m := re.fullmatch(r"(?:about|profile|who is|tell me about|open|why)\s+(.+)", low):
        if not _is_list_ask(m.group(1)):
            return _open(con, pv, st, m.group(1))
    if _is_list_ask(low):
        return [_matches(con, pv, st, low)]
    if low in ("more", "next page"):
        if not st.get("ranked"):
            return ["say *matches* first."]
        st["offset"] = st.get("offset", 0) + PAGE
        return [_page(con, pv, st)]

    if m := re.fullmatch(r"#?(\d{1,3})", low):
        return _open(con, pv, st, m.group(1))

    if m := re.fullmatch(r"(?:draft|write|email|write to|draft for)(?:\s+(.+))?", low):
        pid = _lookup(con, pv, st, m.group(1)) if m.group(1) else st.get("person_id")
        if not pid:
            return [f"i couldn't find {m.group(1)!r}. say *matches* to see the list." if m.group(1)
                    else "who to? say *draft 1* for the top match."]
        st["person_id"] = pid
        return _draft(con, st, pid)
    if m := re.fullmatch(r"(?:research|brief|what do they build|what does (.+) (?:do|build))(?:\s+(.+))?", low):
        arg = m.group(1) or m.group(2)
        pid = _lookup(con, pv, st, arg) if arg else st.get("person_id")
        if not pid:
            return ["which startup? say *research 1* or *research* + a name."]
        st["person_id"] = pid
        return [_brief(con, pv, pid)]
    if low in ("rewrite", "redo", "regenerate", "write again", "try again", "another version"):
        pid = st.get("person_id")
        if not pid:
            return ["which draft? say *draft 1* first."]
        detail = services.generate(con, pid, live=config.env("RESEARCH_LIVE", "on") != "off")
        st["draft_id"] = detail["id"]
        cur = detail["current"]
        return ["here is a fresh version."] + _show(con, detail, services.check(con, detail["id"], cur["subject"], cur["body"]))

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
    if low in ("status", "tracker", "track", "follow ups", "follow-ups", "followups", "who do i follow up with"):
        return [_status(con)]
    if not understood and (canon := _understand(con, st, text)):
        return _route(con, st, canon, understood=True)
    return ["i didn't get that. try *matches in bengaluru*, *draft 1*, *research optifye* or *status*, "
            "or say *help* for everything i can do."]


# --- understanding free text ---------------------------------------------------------------------------
COMMANDS = ["matches", "open", "draft", "research", "rewrite", "send", "sent", "replied", "bounced", "skip",
            "status", "me", "help", "unknown"]
INTENT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["command", "target", "filters"],
                 "properties": {"command": {"type": "string", "enum": COMMANDS},
                                "target": {"type": "string"}, "filters": {"type": "string"}}}


def _understand(con, st: dict, text: str) -> str | None:
    """Map a free-form message to one of the commands above. The model only picks; the rules still answer."""
    if len(text) > 400 or not llm.available():
        return None
    cur = db.one(con, "SELECT p.name, s.name AS company FROM people p JOIN startups s ON s.id=p.startup_id WHERE p.id=?",
                 st.get("person_id") or 0)
    prompt = (f"a job seeker typed this into a cold-email assistant: {text!r}\n"
              f"founder currently open: {cur['name'] + ' at ' + cur['company'] if cur else 'none'}\n\n"
              "pick the one command it asks for:\n"
              "matches: list founders to write to. filters = city and/or topic words they mentioned, else ''\n"
              "open: show one founder or startup. target = their list number, name or company\n"
              "draft: write an email to someone. target = number, name or company, or '' for the open founder\n"
              "research: what a startup builds, its signals and what the job seeker could offer. target as above\n"
              "rewrite: write the open draft again\nsend: send a test copy to themselves\n"
              "sent / replied / bounced: log what happened with the open founder\nskip: next founder\n"
              "status: their outreach and follow-ups\nme: what the assistant knows about them\n"
              "help: what the assistant can do\nunknown: anything else\n"
              "target and filters are '' when not given. never invent a name.")
    out, run = llm.generate_json(prompt, INTENT_SCHEMA, step="chat_intent", timeout=20, temperature=0)
    ledger.record(con, run, person_id=None, retrieved=[], depth="chat")
    if not out or out.get("command") not in COMMANDS or out["command"] == "unknown":
        return None
    c, target, filters = out["command"], (out.get("target") or "").strip(), (out.get("filters") or "").strip()
    if c == "matches":
        return f"matches {filters}".strip()
    if c == "open":
        return f"about {target}" if target else None
    if c in ("draft", "research"):
        return f"{c} {target}".strip()
    return c


# --- finding people -----------------------------------------------------------------------------------
LIST_WORDS = r"(?:matches|match|founders|people|startups|companies|who|top|list|find|search|show me|show)"
CITY_ALIASES = {"bangalore": "bengaluru", "blr": "bengaluru", "gurgaon": "gurugram", "ncr": "delhi", "bombay": "mumbai"}
FILLER = set("a an the in at for of on with who are is me some any founders founder people startups startup companies "
             "working work works building build builds doing do that which near around based top best list find search "
             "show match matches and or".split())


def _is_list_ask(low: str) -> bool:
    return bool(re.match(LIST_WORDS + r"\b", low)) or low in ("who should i write to", "who should i email")


def _matches(con, pv, st, low: str) -> str:
    rest = re.sub(r"^" + LIST_WORDS + r"\b", " ", low)
    rest = " " + re.sub(r"[^a-z0-9 -]+", " ", rest) + " "
    for k, v in CITY_ALIASES.items():
        rest = rest.replace(f" {k} ", f" {v} ")
    cities = sorted({r["city"] for r in db.rows(con, "SELECT DISTINCT city FROM startups WHERE city IS NOT NULL")})
    want_cities = [c for c in cities if f" {c.lower()} " in rest or (c.lower().endswith("delhi") and " delhi " in rest)]
    want_themes = themes_in(rest)
    words = [w for w in rest.split() if w not in FILLER and not any(w in c.lower() for c in want_cities)]
    ranked = matching.rank(con, pv["id"], pv["kernel"])
    if want_cities:
        ranked = [r for r in ranked if r["city"] and any(c.lower() in r["city"].lower() for c in want_cities)]
    if want_themes:
        # "drones" also implies robotics; a robotics-only company is not what was asked for. Match every theme the
        # words name, and only fall back to any of them when nothing has them all.
        every = [r for r in ranked if set(want_themes) <= set(r["themes"])]
        ranked = every or [r for r in ranked if set(want_themes) & set(r["themes"])]
    elif words and not want_cities:
        try:
            hits = db.rows(con, "SELECT kind, ref_id FROM search_fts WHERE search_fts MATCH ?",
                           " OR ".join(f'"{w}"*' for w in words))
        except sqlite3.OperationalError:
            hits = []
        sids = {h["ref_id"] for h in hits if h["kind"] == "startup"}
        pids = {h["ref_id"] for h in hits if h["kind"] == "person"}
        ranked = [r for r in ranked if r["startup_id"] in sids or r["person_id"] in pids]
    label = " · ".join(want_cities + want_themes) or (" ".join(words) if words else "")
    st["ranked"], st["offset"], st["filter"] = [r["person_id"] for r in ranked], 0, label
    if not ranked:
        return f"no founders match {label!r}. say *matches* for everyone."
    return _page(con, pv, st)


def _lookup(con, pv, st, arg: str | None) -> int | None:
    """A list number, a founder's name or a company name -> person id."""
    arg = (arg or "").strip(" #.?!\"'").lower()
    if not arg:
        return None
    if arg.isdigit():
        return _nth(con, pv, st, int(arg))
    arg = re.sub(r"^(?:for|to|about|the founder of|founder of|someone at|the ceo of|ceo of)\s+", "", arg)
    if arg.isdigit():
        return _nth(con, pv, st, int(arg))
    hits = db.rows(con, """SELECT p.id FROM people p JOIN startups s ON s.id=p.startup_id WHERE p.confirmed=1 AND
                          (lower(p.name)=? OR lower(p.name) LIKE ? OR lower(s.name)=? OR lower(s.name) LIKE ? OR s.slug=?)""",
                   arg, f"{arg} %", arg, f"%{arg}%", arg.replace(" ", "-"))
    if not hits:
        return None
    order = {pid: i for i, pid in enumerate(st.get("ranked") or [r["person_id"] for r in matching.rank(con, pv["id"], pv["kernel"])])}
    return min((h["id"] for h in hits), key=lambda pid: order.get(pid, 10_000))


def _open(con, pv, st, arg: str) -> list[str]:
    pid = _lookup(con, pv, st, arg)
    if not pid:
        return [f"i couldn't find {arg!r}. say *matches* to see the list." if not arg.strip().isdigit()
                else "that number is not on the list. say *matches* to see it."]
    st["person_id"], st["draft_id"] = pid, None
    return [_profile_card(con, pv, pid, st)]


# --- onboarding ---------------------------------------------------------------------------------------
def _start_cv(st: dict, pages: list[str], links: list[dict]) -> list[str]:
    parsed = profile.parse(pages, links)
    parsed, _ = profile.parse_with_model(parsed, "\n".join(pages))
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
    st["view"] = "list"
    flt = st.get("filter") or ""
    lines = [f"founders ranked by what you share{' · ' + flt if flt else ''} ({off + 1}-{min(off + PAGE, len(ids))} of {len(ids)}):"]
    items = []
    for i, pid in enumerate(ids[off:off + PAGE], off + 1):
        r = ranked[pid]
        why = r["reasons"][0]["reason"] if r["reasons"] else "little in common"
        lines.append(f"\n*{i}. {r['name']}*, {r['role'].lower()} at {r['company']} ({r['score']}/100)\n   {why}")
        items.append({"n": i, "person_id": pid, "name": r["name"], "role": r["role"], "company": r["company"],
                      "city": r["city"], "score": r["score"], "why": why, "contact": r["contact"]["label"],
                      "drafted": bool(db.one(con, "SELECT 1 FROM drafts WHERE person_id=?", pid))})
    lines.append("\nsend a number to see why, *draft 1* to write, or *more*.")
    return Reply("\n".join(lines), {"type": "matches", "filter": flt, "from": off + 1, "total": len(ids),
                                    "more": off + PAGE < len(ids), "items": items})


def _profile_card(con, pv, pid: int, st: dict | None = None) -> str:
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
    out.append("\nsay *draft* to write to them, or *research* to see what they build.")
    ids = (st or {}).get("ranked") or []
    n = ids.index(pid) + 1 if pid in ids else None
    card = {"type": "founder", "person_id": pid, "n": n, "name": p["name"], "role": p["role"], "company": s["name"],
            "city": s["city"], "team_size": s["team_size"], "one_liner": s["one_liner"], "bio": (p["bio"] or "")[:280],
            "score": r["score"], "reasons": [{"reason": c["reason"], "points": c["points"]} for c in r["reasons"]],
            "unknowns": [u if isinstance(u, str) else u.get("item", "") for u in r["unknowns"][:3]],
            "contact": CONTACT_WORDS.get(r["contact"]["label"], r["contact"]["label"]), "contact_label": r["contact"]["label"],
            "source": p["confirm_url"] or s.get("source_url") or "", "website": s.get("website") or "",
            "drafted": bool(db.one(con, "SELECT 1 FROM drafts WHERE person_id=?", pid))}
    return Reply("\n".join(x for x in out if x is not None), card)


# --- drafts -------------------------------------------------------------------------------------------
def _checks_line(rep: dict) -> str:
    if rep.get("ok") and (rep.get("link") or {}).get("level") == "thin":
        return f"! every line is sourced, but it's a thin link: {rep['link']['why'].split(', but ')[-1]} · {rep.get('words', '?')} words"
    if rep.get("ok"):
        return f"✓ passes all checks · {rep.get('words', '?')} words"
    return "✗ " + "; ".join(e["message"] for e in rep.get("errors", [])[:3])


def _show(con, detail: dict, rep: dict) -> list[str]:
    cur, person = detail["current"], detail["person"]
    to = matching.best_contact(con, person["id"]).get("compose_to") or ""
    card = {"type": "draft", "draft_id": detail["id"], "person_id": person["id"], "name": person["name"],
            "company": person["company"], "to": to, "subject": cur["subject"], "body": cur["body"],
            "ok": bool(rep.get("ok")), "words": rep.get("words"), "errors": [e["message"] for e in rep.get("errors", [])[:4]],
            "warnings": [w["message"] for w in rep.get("warnings", []) if w.get("code") != "thin_link"][:3],
            "link": rep.get("link"), "revision": len(detail["revisions"])}
    return [Reply(f"*subject:* {cur['subject']}\n\n{cur['body']}", card),
            Reply(f"{_checks_line(rep)}\n\nreply *send* for a test copy to yourself, *edit* + your version to change it, "
                  f"*rewrite* for another version, or *skip*. i never email the founder; you send it from your own mail.",
                  {"type": "sms_only"})]     # the web draft card already shows the checks and has these as buttons


def _draft(con, st, pid: int) -> list[str]:
    d = db.one(con, "SELECT id FROM drafts WHERE person_id=?", pid)
    detail = services.draft_detail(con, d["id"]) if d else services.generate(con, pid, live=config.env("RESEARCH_LIVE", "on") != "off")
    st["draft_id"] = detail["id"]
    cur = detail["current"]
    rep = services.check(con, detail["id"], cur["subject"], cur["body"])
    return (["(you already have a draft for them, here it is)"] if d else []) + _show(con, detail, rep)


def _current_draft(con, st):
    """The draft the conversation is about: the one opened here, else the open founder's, else the newest one
    (a draft written on the founder page or by a campaign still counts)."""
    if st.get("draft_id"):
        return st["draft_id"]
    if st.get("person_id"):
        d = db.one(con, "SELECT id FROM drafts WHERE person_id=? ORDER BY id DESC LIMIT 1", st["person_id"])
    else:
        d = db.one(con, "SELECT id FROM drafts ORDER BY id DESC LIMIT 1")
    if d:
        st["draft_id"] = d["id"]
        return d["id"]
    return None


def _edit(con, st, new: str) -> list[str]:
    did = _current_draft(con, st)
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
    if rep["ok"]:
        return [Reply(f"saved as revision {len(detail['revisions'])}. {_checks_line(rep)}", _show(con, detail, rep)[0].card)]
    return [f"saved as revision {len(detail['revisions'])}. {_checks_line(rep)}"
            + ("" if rep["ok"] else "\n\nfix those and send *edit* again, or *send* is blocked.")]


def _send(con, st) -> list[str]:
    did = _current_draft(con, st)
    if not did:
        return ["there is no draft yet. say *draft 1* first."]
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
        return [f"skipped. next up, #{ranked.index(nxt) + 1}:", _profile_card(con, pv, nxt, st)]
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
    card = {"type": "status", "stats": {k: s.get(k, 0) for k in ("founders_contacted", "replied", "bounced", "follow_up_due", "drafts")},
            "rows": [{"person_id": r["id"], "name": r["name"], "company": r["company"], "status": r["status"],
                      "follow_up_due": (r.get("follow_up_due") or "")[:10]} for r in rows[:8]]}
    return Reply("\n".join(out), card)


def _brief(con, pv, pid: int) -> str:
    p = db.one(con, "SELECT * FROM people WHERE id=?", pid)
    s = db.one(con, "SELECT * FROM startups WHERE id=?", p["startup_id"])
    res = research.research(con, s, pv, live=config.env("RESEARCH_LIVE", "on") != "off")
    b = res["brief"]
    url = {x["id"]: x["url"] for x in res.get("snippets", [])}
    lines = [f"*{s['name']}*: {b.get('product') or s['one_liner'] or ''}"]
    if b.get("customers"):
        lines.append(f"who pays: {b['customers']}")
    if b.get("signals"):
        lines.append("\nsignals:\n" + "\n".join(f"• {x['point']}" for x in b["signals"][:4]))
    if b.get("offers"):
        lines.append("\nwhat you could ship for them:\n" + "\n".join(f"• {x['offer']}" for x in b["offers"][:3]))
    lines.append(f"\nfrom {res.get('pages_read', len(url))} pages they published. say *draft* to write to {p['name'].split()[0]}.")
    card = {"type": "brief", "person_id": pid, "name": p["name"], "company": s["name"], "product": b.get("product") or s["one_liner"],
            "customers": b.get("customers") or "", "origin": res.get("origin"),
            "signals": [{"point": x["point"], "url": url.get(x.get("source"), "")} for x in b.get("signals", [])[:4]],
            "challenges": [{"point": x["point"], "url": url.get(x.get("source"), "")} for x in b.get("challenges", [])[:3]],
            "offers": [{"offer": x["offer"], "because": x.get("because", "")} for x in b.get("offers", [])[:3]],
            "sources": len({u for u in url.values() if u})}
    return Reply("\n".join(lines), card)


def _me(con, pv) -> str:
    facts = matching.profile_facts(con, pv["id"])
    by = lambda k: [f["text"] for f in facts if f["kind"] == k and f.get("text")]  # noqa: E731
    groups = [("studied", by("education")), ("worked", by("experience")), ("built", by("project")),
              ("skills", by("skill")), ("based in", by("location"))]
    lines = [f"what i know about you (profile v{pv['version']}, only facts you confirmed):"]
    for label, items in groups:
        if items:
            lines.append(f"\n*{label}*\n" + "\n".join(f"• {t}" for t in items[:6]) + (f"\n• +{len(items) - 6} more" if len(items) > 6 else ""))
    lines.append("\npaste a new CV any time to replace this.")
    card = {"type": "me", "version": pv["version"], "groups": [{"label": l, "items": i[:8], "more": max(0, len(i) - 8)} for l, i in groups if i]}
    return Reply("\n".join(lines), card)


def _help(pv) -> str:
    intro = "hi, i'm ieys 👀 i find indian startup founders you share something real with, and help you write to them."
    if not pv:
        return Reply(intro + "\n\nto start, paste your CV here or attach it as a PDF.", {"type": "help", "ready": False})
    return Reply(intro + "\n\n"
                 "• *matches* · who to write to\n"
                 "• *research 1* · what they build\n"
                 "• *draft 1* · write to them\n"
                 "• *status* · your follow-ups\n\n"
                 "or just ask in your own words.", {"type": "help", "ready": True})
