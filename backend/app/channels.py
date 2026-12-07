"""Chat channels: web, SMS/WhatsApp through Twilio, and WhatsApp Cloud API (Meta). All call chat.handle().

Safe by default:
- A remote channel is OFF until its secret is set in .env (never in the repo).
- Every request's signature is checked with that secret (HMAC), so nobody can post fake messages.
- Only numbers in CHAT_ALLOWED_SENDERS get a reply. This is a one-person tool; strangers get silence.
- The bot itself never emails a founder: its "send" is the same guarded test send as the web app.

No SDKs: Twilio expects TwiML (a small XML reply), Meta expects one HTTPS POST per reply. stdlib + httpx.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
from xml.sax.saxutils import escape

import httpx

from . import chat, config, db

log = logging.getLogger("ieys.channels")
MAX_SMS, MAX_WA = 1500, 4000          # Twilio splits above 1600 chars; WhatsApp's text limit is 4096


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def allowed(number: str) -> bool:
    allow = {_digits(x) for x in config.env("CHAT_ALLOWED_SENDERS").split(",") if _digits(x)}
    return bool(allow) and _digits(number) in allow


def _chunks(texts: list[str], limit: int) -> list[str]:
    out = []
    for t in texts:
        while len(t) > limit:
            cut = t.rfind("\n", 0, limit)
            cut = cut if cut > limit // 2 else limit
            out.append(t[:cut])
            t = t[cut:].lstrip("\n")
        out.append(t)
    return out


def status() -> dict:
    """What the Chat screen shows about each channel. Booleans only, never the secrets."""
    return {"allowed_senders_set": bool(config.env("CHAT_ALLOWED_SENDERS")),
            "twilio": bool(config.env("TWILIO_AUTH_TOKEN")),
            "whatsapp_cloud": bool(config.env("WHATSAPP_APP_SECRET") and config.env("WHATSAPP_TOKEN")
                                   and config.env("WHATSAPP_PHONE_NUMBER_ID")),
            "public_base_url": config.env("PUBLIC_BASE_URL")}


# --- Twilio: SMS and WhatsApp (sandbox or a real sender) ------------------------------------------------
def twilio_signature_ok(url: str, params: dict[str, str], signature: str) -> bool:
    """Twilio signs: base64(HMAC-SHA1(auth_token, full_url + each POST key+value sorted by key))."""
    token = config.env("TWILIO_AUTH_TOKEN")
    payload = url + "".join(k + params[k] for k in sorted(params))
    expected = base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()
    return bool(token) and hmac.compare_digest(expected, signature or "")


def twiml(texts: list[str]) -> str:
    msgs = "".join(f"<Message>{escape(t)}</Message>" for t in _chunks(texts, MAX_SMS))
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{msgs}</Response>'


def twilio_incoming(params: dict[str, str]) -> list[str]:
    sender = params.get("From", "")
    if not allowed(sender):
        log.warning("twilio: ignored message from a number not in CHAT_ALLOWED_SENDERS")
        return []
    key = f"twilio:{sender}"
    with db.tx() as con:
        media_type, media_url = params.get("MediaContentType0", ""), params.get("MediaUrl0", "")
        if media_url and "pdf" in media_type:
            sid, token = config.env("TWILIO_ACCOUNT_SID"), config.env("TWILIO_AUTH_TOKEN")
            r = httpx.get(media_url, auth=(sid, token) if sid else None, follow_redirects=True, timeout=30)
            return chat.handle_cv_pdf(con, key, r.content) if r.status_code == 200 else \
                ["could not download that file. paste your CV as text instead."]
        return chat.handle(con, key, params.get("Body", ""))


# --- WhatsApp Cloud API (Meta) ----------------------------------------------------------------------------
_seen: set[str] = set()          # Meta retries webhooks; drop a message id we already answered


def meta_signature_ok(raw: bytes, header: str) -> bool:
    secret = config.env("WHATSAPP_APP_SECRET")
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return bool(secret) and hmac.compare_digest(expected, header or "")


def _graph(path: str) -> str:
    return f"https://graph.facebook.com/{config.env('WHATSAPP_API_VERSION', 'v21.0')}/{path}"


def wa_send(to: str, texts: list[str]) -> None:
    headers = {"Authorization": f"Bearer {config.env('WHATSAPP_TOKEN')}"}
    for t in _chunks(texts, MAX_WA):
        r = httpx.post(_graph(f"{config.env('WHATSAPP_PHONE_NUMBER_ID')}/messages"), headers=headers, timeout=20,
                       json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": t}})
        if r.status_code >= 300:
            log.warning("whatsapp send failed: %s %s", r.status_code, r.text[:200])


def _wa_media(media_id: str) -> bytes | None:
    headers = {"Authorization": f"Bearer {config.env('WHATSAPP_TOKEN')}"}
    meta = httpx.get(_graph(media_id), headers=headers, timeout=20)
    if meta.status_code != 200:
        return None
    r = httpx.get(meta.json()["url"], headers=headers, timeout=30)
    return r.content if r.status_code == 200 else None


def whatsapp_incoming(payload: dict) -> None:
    """Runs after the webhook has already answered 200, so Meta does not time out and retry."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for m in change.get("value", {}).get("messages", []):
                if m.get("id") in _seen:
                    continue
                _seen.add(m.get("id"))
                sender = m.get("from", "")
                if not allowed(sender):
                    log.warning("whatsapp: ignored message from a number not in CHAT_ALLOWED_SENDERS")
                    continue
                with db.tx() as con:
                    if m.get("type") == "text":
                        replies = chat.handle(con, f"wa:{sender}", m["text"]["body"])
                    elif m.get("type") == "document" and "pdf" in m["document"].get("mime_type", ""):
                        data = _wa_media(m["document"]["id"])
                        replies = (chat.handle_cv_pdf(con, f"wa:{sender}", data, m["document"].get("filename", "cv.pdf"))
                                   if data else ["could not download that file. paste your CV as text instead."])
                    else:
                        replies = ["i read text and PDF CVs. say *help* to see what i can do."]
                wa_send(sender, replies)
