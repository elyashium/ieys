"""Creating and sending email. By default it can only reach YOUR OWN addresses.

* Recipients must be on your own list: TEST_RECIPIENT plus the addresses you add in Settings ("my addresses").
  You can type any of them in the To field; anything else is refused.
* `guard()` runs on the finished message right before SMTP and raises if To/Cc/Bcc hold anything else.
* dry mode (default) writes a .eml file you can open in any mail client; nothing leaves the machine.
* SMTP can be set in .env or in the Settings panel (stored in .data/, git-ignored; the password is never returned
  by the API or written to logs).
* Sending to a founder is off by default: you send it yourself, then log "mark as sent". You can switch on
  "send to founders" in Settings (local runs only, never online). Then `send_to_founder()` may address exactly
  one founder, at an address the server looked up itself (verified, or published by the company), never one the
  browser typed, with a daily limit and a plain opt-out line. The guard still runs right before SMTP.
"""
from __future__ import annotations

import re
import smtplib
import time
from email.message import EmailMessage
from email.utils import formatdate, getaddresses, make_msgid
from pathlib import Path

from . import config


DEFAULT_DAILY_LIMIT = 20       # founder emails per 24 hours; new domains get flagged as spam above a few dozen
MAX_DAILY_LIMIT = 50
OPT_OUT = "if this is not a fit, reply no and i will not write again."


class SendGuardError(RuntimeError):
    """Raised when a message would reach anyone who is not on your own list."""


def _settings() -> dict:
    try:
        from . import db
        with db.tx() as con:
            return {r["key"]: r["value"] for r in db.rows(con, "SELECT key, value FROM settings")}
    except Exception:  # no runtime db yet (e.g. a unit test of the guard alone)
        return {}


def effective() -> dict:
    """Settings saved in the UI win over .env, field by field."""
    s = _settings()
    mine = [a.strip().lower() for a in (s.get("my_addresses") or "").split(",") if a.strip()]
    if config.PUBLIC_MODE:      # online: never SMTP, and never the operator's own .env mail settings
        return {"send_mode": "dry", "smtp_host": "", "smtp_port": 587, "smtp_user": "", "smtp_pass": "",
                "from_name": s.get("from_name") or "", "allowed": mine, "founder_sending": False, "daily_limit": 0}
    test = (config.TEST_RECIPIENT or "").strip().lower()
    allowed = list(dict.fromkeys(([test] if test else []) + mine))
    return {"send_mode": (s.get("send_mode") or config.SEND_MODE).lower(),
            "smtp_host": s.get("smtp_host") or config.SMTP_HOST, "smtp_port": int(s.get("smtp_port") or config.SMTP_PORT),
            "smtp_user": s.get("smtp_user") or config.SMTP_USER, "smtp_pass": s.get("smtp_pass") or config.SMTP_PASS,
            "from_name": s.get("from_name") or "", "allowed": allowed,
            "founder_sending": (s.get("founder_sending") or "off") == "on",
            "daily_limit": int(s.get("daily_limit") or DEFAULT_DAILY_LIMIT)}


def public_settings() -> dict:
    e = effective()
    return {"send_mode": e["send_mode"], "smtp_host": e["smtp_host"], "smtp_port": e["smtp_port"],
            "smtp_user": e["smtp_user"], "password_set": bool(e["smtp_pass"]), "from_name": e["from_name"],
            "my_addresses": e["allowed"], "founder_sending": e["founder_sending"], "daily_limit": e["daily_limit"]}


def save_settings(data: dict) -> dict:
    from . import db
    keys = {"send_mode", "smtp_host", "smtp_port", "smtp_user", "smtp_pass", "from_name", "my_addresses",
            "founder_sending", "daily_limit"}
    if data.get("send_mode") and data["send_mode"] not in ("dry", "send"):
        raise ValueError("send_mode must be dry or send")
    if data.get("founder_sending") not in (None, "on", "off"):
        raise ValueError("founder_sending must be on or off")
    if data.get("daily_limit") not in (None, ""):
        if not str(data["daily_limit"]).isdigit() or not 1 <= int(data["daily_limit"]) <= MAX_DAILY_LIMIT:
            raise ValueError(f"daily limit must be between 1 and {MAX_DAILY_LIMIT}")
    if config.PUBLIC_MODE:
        if data.get("send_mode") == "send" or data.get("founder_sending") == "on":
            raise ValueError("the online version never sends email: save the .eml and send it from your own inbox")
        keys = {"from_name", "my_addresses"}
    with db.tx() as con:
        for k, v in data.items():
            if k in keys and v is not None and not (k == "smtp_pass" and v == ""):   # blank password = keep the old one
                con.execute("INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                            (k, str(v).strip()))
    return public_settings()


def guard(msg: EmailMessage, allowed: list[str] | None = None) -> None:
    allowed = [a.lower() for a in (allowed if allowed is not None else effective()["allowed"])]
    if not allowed:
        raise SendGuardError("no address of your own is set (TEST_RECIPIENT or my addresses); sending is disabled")
    addrs = [a.lower() for _, a in getaddresses(msg.get_all("To", []) + msg.get_all("Cc", []) + msg.get_all("Bcc", []))]
    if not addrs or any(a not in allowed for a in addrs):
        raise SendGuardError(f"refusing to send: {addrs} are not all on your own list {allowed}")


def build_message(subject: str, body: str, founder_label: str, sender_name: str = "", to: str | None = None) -> EmailMessage:
    e = effective()
    to = (to or (e["allowed"][0] if e["allowed"] else "you@example.invalid")).strip()
    msg = EmailMessage()
    name = e["from_name"] or sender_name
    msg["From"] = f"{name} <{e['smtp_user']}>" if e["smtp_user"] else (name or "draft")
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="ieys.local")
    # who the draft was written for, without their address: this copy only ever goes to you
    msg["X-Draft-For"] = founder_label
    msg.set_content(body)
    return msg


def write_eml(msg: EmailMessage, slug: str) -> Path:
    config.OUTBOX.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    path = config.OUTBOX / f"{time.strftime('%Y%m%d-%H%M%S')}-{safe}.eml"
    path.write_bytes(bytes(msg))
    return path


def smtp_send(msg: EmailMessage, allowed: list[str] | None = None) -> None:
    """allowed=None: your own addresses only. send_to_founder() passes the one founder address it checked."""
    if config.PUBLIC_MODE:
        raise SendGuardError("sending is off in the online version")
    e = effective()
    guard(msg, e["allowed"] if allowed is None else allowed)     # last line of defence, right before the network
    if not (e["smtp_host"] and e["smtp_user"] and e["smtp_pass"]):
        raise SendGuardError("SMTP host, user and password are not set (Settings or .env)")
    with smtplib.SMTP(e["smtp_host"], e["smtp_port"], timeout=20) as s:
        s.starttls()
        s.login(e["smtp_user"], e["smtp_pass"])
        s.send_message(msg)


def check_smtp() -> dict:
    """Log in and log out. Sends nothing."""
    if config.PUBLIC_MODE:
        return {"ok": False, "message": "sending is off in the online version"}
    e = effective()
    if not (e["smtp_host"] and e["smtp_user"] and e["smtp_pass"]):
        return {"ok": False, "message": "host, user and password are needed"}
    try:
        with smtplib.SMTP(e["smtp_host"], e["smtp_port"], timeout=15) as s:
            s.starttls()
            s.login(e["smtp_user"], e["smtp_pass"])
        return {"ok": True, "message": f"logged in to {e['smtp_host']} as {e['smtp_user']}"}
    except (smtplib.SMTPException, OSError) as ex:
        return {"ok": False, "message": f"{type(ex).__name__}: {str(ex)[:160]}"}


def deliver(subject: str, body: str, founder_label: str, slug: str, sender_name: str = "", to: str | None = None) -> dict:
    """dry: write .eml only. send/test: write .eml and send it to one of your own addresses."""
    e = effective()
    msg = build_message(subject, body, founder_label, sender_name, to)
    if to:
        guard(msg, e["allowed"])                   # refuse early, even in dry mode, so the UI can say why
    path = write_eml(msg, slug)
    if e["send_mode"] in ("test", "send"):
        smtp_send(msg)
        return {"kind": "test_sent", "eml_path": str(path), "to": msg["To"], "detail": f"sent to {msg['To']} (your own address)"}
    return {"kind": "previewed", "eml_path": str(path), "to": msg["To"], "detail": "dry mode: .eml written, nothing sent"}


def founder_sending_ready() -> tuple[bool, str]:
    """Every switch that has to be on before ieys may email a founder, with the first one that is not."""
    if config.PUBLIC_MODE:
        return False, "the online version never sends email"
    e = effective()
    if not e["founder_sending"]:
        return False, "send to founders is off (Settings)"
    if e["send_mode"] != "send":
        return False, "send mode is dry (Settings)"
    if not (e["smtp_host"] and e["smtp_user"] and e["smtp_pass"]):
        return False, "SMTP host, user and password are not set (Settings)"
    return True, "ready"


def founder_message(subject: str, body: str, to: str, sender_name: str = "", reply_to_id: str | None = None) -> EmailMessage:
    """The email a founder receives: your From, their address, an opt-out line, and threading for follow-ups."""
    e = effective()
    msg = EmailMessage()
    name = e["from_name"] or sender_name
    msg["From"] = f"{name} <{e['smtp_user']}>" if e["smtp_user"] else (name or "draft")
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=(e["smtp_user"].split("@")[-1] if "@" in e["smtp_user"] else "ieys.local"))
    if e["smtp_user"]:
        msg["List-Unsubscribe"] = f"<mailto:{e['smtp_user']}?subject=unsubscribe>"
    if reply_to_id:
        msg["In-Reply-To"] = reply_to_id
        msg["References"] = reply_to_id
    msg.set_content(body.rstrip() + "\n\n" + OPT_OUT + "\n")
    return msg


def send_to_founder(msg: EmailMessage, address: str) -> None:
    """Only path that reaches a founder. `address` comes from the server's own contact lookup."""
    ok, why = founder_sending_ready()
    if not ok:
        raise SendGuardError(why)
    smtp_send(msg, allowed=[address.lower()])
