"""Creating and test-sending an email. This module cannot address a founder.

* Nothing here takes a recipient argument. The only recipient that exists is TEST_RECIPIENT.
* `guard()` runs on the finished message right before SMTP and raises if To/Cc/Bcc hold anything else.
* dry mode (default) writes a .eml file you can open in any mail client; nothing leaves the machine.
* Sending to the founder is something you do yourself, outside this tool, then log with "mark as sent".
"""
from __future__ import annotations

import re
import smtplib
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, getaddresses
from pathlib import Path

from . import config


class SendGuardError(RuntimeError):
    """Raised when a message would reach anyone other than TEST_RECIPIENT."""


def guard(msg: EmailMessage) -> None:
    allowed = (config.TEST_RECIPIENT or "").strip().lower()
    if not allowed:
        raise SendGuardError("TEST_RECIPIENT is not set; test sending is disabled")
    addrs = [a.lower() for _, a in getaddresses(msg.get_all("To", []) + msg.get_all("Cc", []) + msg.get_all("Bcc", []))]
    if not addrs or any(a != allowed for a in addrs):
        raise SendGuardError(f"refusing to send: recipients {addrs} are not exactly [{allowed}]")


def build_message(subject: str, body: str, founder_label: str, sender_name: str = "") -> EmailMessage:
    to = config.TEST_RECIPIENT or "you@example.invalid"
    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{config.SMTP_USER}>" if config.SMTP_USER else (sender_name or "draft")
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="coldreach.local")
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


def smtp_send(msg: EmailMessage) -> None:
    guard(msg)                                   # last line of defence, right before the network
    if not (config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASS):
        raise SendGuardError("SMTP_HOST / SMTP_USER / SMTP_PASS are not set")
    with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as s:
        s.starttls()
        s.login(config.SMTP_USER, config.SMTP_PASS)
        s.send_message(msg)


def deliver(subject: str, body: str, founder_label: str, slug: str, sender_name: str = "") -> dict:
    """dry: write .eml only. test: write .eml and send it to TEST_RECIPIENT."""
    msg = build_message(subject, body, founder_label, sender_name)
    path = write_eml(msg, slug)
    if config.SEND_MODE == "test":
        smtp_send(msg)
        return {"kind": "test_sent", "eml_path": str(path), "to": config.TEST_RECIPIENT,
                "detail": f"test copy sent to {config.TEST_RECIPIENT}"}
    return {"kind": "previewed", "eml_path": str(path), "to": msg["To"],
            "detail": "dry mode: .eml written, nothing sent"}
