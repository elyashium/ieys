"""Find and check founder addresses. Used by scripts/email_study.py, never by the running app.

Discovery (where an address came from) and checking (what a check established) are kept apart:

  method  published_named    the company's own page prints this person's address
          pattern_supported  the domain publishes staff addresses with a clear pattern; we applied it
          pattern_guess      no published evidence; the most common small-startup pattern, labelled as a guess
          role_inbox         hello@, founders@, careers@ ... a shared inbox, not a person

  status  verified    the domain's mail server accepted this exact recipient AND rejected a random one
          catch_all   the server accepts any recipient, so acceptance proves nothing
          invalid     the server said this recipient does not exist
          unknown     we could not establish anything; `reason` says why (timeout, policy refusal, greylisting...)

No message is ever sent: the SMTP conversation stops after RCPT TO and we QUIT.
"""
from __future__ import annotations

import random
import re
import smtplib
import socket
import string
import time
import unicodedata

import dns.exception
import dns.resolver

ROLE = {"hello", "hi", "info", "contact", "support", "help", "team", "founders", "founder", "careers", "jobs", "hr",
        "sales", "business", "press", "media", "legal", "privacy", "security", "admin", "humans", "people", "partners",
        "talent", "hiring", "billing", "office", "enquiries", "inquiries", "mail", "noreply", "no-reply", "abuse"}
DISPOSABLE = {"mailinator.com", "10minutemail.com", "guerrillamail.com", "tempmail.com", "yopmail.com"}
SYNTAX = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
# Order matters: for a guess we try the pattern most common at small startups first.
PATTERNS = ["first", "first.last", "firstlast", "flast", "f.last", "last"]


def ascii_name(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def name_parts(full: str) -> tuple[str, str]:
    toks = [t for t in re.split(r"[^a-z]+", ascii_name(full)) if t]
    if not toks:
        return "", ""
    return toks[0], (toks[-1] if len(toks) > 1 else "")


def apply_pattern(pattern: str, full: str) -> str | None:
    first, last = name_parts(full)
    if not first or ("last" in pattern and not last):
        return None
    return {"first": first, "first.last": f"{first}.{last}", "firstlast": f"{first}{last}",
            "flast": f"{first[0]}{last}", "f.last": f"{first[0]}.{last}", "last": last}[pattern]


def pattern_of(local: str, full: str) -> str | None:
    """Which pattern turns this person's name into this local part, if any."""
    for p in PATTERNS:
        if apply_pattern(p, full) == local:
            return p
    return None


def structural_pattern(local: str) -> str | None:
    """A published staff address like carl.jason@ shows the domain uses first.last even if we do not know Carl."""
    if local in ROLE:
        return None
    if re.fullmatch(r"[a-z]{2,}\.[a-z]{2,}", local):
        return "first.last"
    return None


def mask(address: str) -> str:
    local, domain = address.split("@")
    return f"{local[0]}{'*' * max(2, len(local) - 1)}@{domain}"


# --- checks -----------------------------------------------------------------
_mx_cache: dict[str, tuple[list[str], str | None]] = {}


def mx_lookup(domain: str) -> tuple[list[str], str | None]:
    if domain in _mx_cache:
        return _mx_cache[domain]
    try:
        ans = dns.resolver.resolve(domain, "MX", lifetime=8)
        hosts = [str(r.exchange).rstrip(".").lower() for r in sorted(ans, key=lambda r: r.preference)]
        out = (hosts, None)
    except dns.resolver.NXDOMAIN:
        out = ([], "domain does not exist")
    except dns.resolver.NoAnswer:
        out = ([], "no MX record")
    except dns.exception.DNSException as e:
        out = ([], f"dns error: {type(e).__name__}")
    _mx_cache[domain] = out
    return out


def provider_of(mx: str) -> str:
    if "google" in mx:
        return "google"
    if "outlook" in mx or "microsoft" in mx:
        return "microsoft"
    if "zoho" in mx:
        return "zoho"
    return "other"


def smtp_session(mx: str, rcpts: list[str], timeout: float = 12) -> dict:
    """One polite session per domain: EHLO, MAIL FROM:<>, RCPT for a random probe + each candidate, QUIT.

    Returns {"error": reason} or {"codes": {address: (code, message)}}.
    """
    try:
        s = smtplib.SMTP(mx, 25, timeout=timeout, local_hostname="localhost")
    except (socket.timeout, TimeoutError):
        return {"error": "timeout connecting to MX on port 25"}
    except (ConnectionRefusedError, OSError) as e:
        return {"error": f"connection refused: {type(e).__name__}"}
    except smtplib.SMTPException as e:
        return {"error": f"smtp error on connect: {e}"}
    try:
        s.ehlo_or_helo_if_needed()
        code, msg = s.mail("")                       # null sender: we are not sending anything
        if code >= 400:
            return {"error": f"MAIL FROM refused {code}: {msg.decode(errors='ignore')[:120]}"}
        codes = {}
        for r in rcpts:
            c, m = s.rcpt(r)
            codes[r] = (c, m.decode(errors="ignore")[:160])
            time.sleep(0.5)
        return {"codes": codes}
    except smtplib.SMTPServerDisconnected:
        return {"error": "server closed the connection before RCPT (likely rate limit or IP reputation)"}
    except (smtplib.SMTPException, OSError) as e:
        return {"error": f"smtp error: {type(e).__name__}: {str(e)[:120]}"}
    finally:
        try:
            s.quit()
        except Exception:
            pass


POLICY_HINTS = ("5.7.", "blacklist", "blocklist", "blocked", "client host", "spamhaus", "not allowed", "service unavailable")


def classify(code: int | None, msg: str = "") -> str:
    """accepted | rejected (mailbox does not exist) | policy (they refuse US, not the mailbox) | tempfail."""
    if code is None:
        return "none"
    if 500 <= code < 600 and any(h in msg.lower() for h in POLICY_HINTS):
        return "policy"
    if code in (250, 251):
        return "accepted"
    if code in (550, 551, 553, 554) or 500 <= code < 600:
        return "rejected"
    if 400 <= code < 500:
        return "tempfail"
    return "other"


def check_domain(domain: str, addresses: list[str], do_smtp: bool = True) -> dict[str, dict]:
    """Check every candidate on one domain with a single SMTP session. Returns per-address results."""
    t0 = time.time()
    results: dict[str, dict] = {}
    hosts, mx_err = mx_lookup(domain)
    mx = hosts[0] if hosts else None
    base = {"mx_ok": int(bool(hosts)), "mx_host": mx, "provider": provider_of(mx) if mx else None,
            "is_disposable": int(domain in DISPOSABLE)}
    syntax_bad = [a for a in addresses if not SYNTAX.match(a)]
    session = None
    catch_all = None
    if hosts and do_smtp:
        probe = "".join(random.choices(string.ascii_lowercase + string.digits, k=14)) + "@" + domain
        session = smtp_session(mx, [probe] + [a for a in addresses if a not in syntax_bad])
        if "codes" in session:
            c, m = session["codes"][probe]
            kind = classify(c, m)
            catch_all = {"accepted": 1, "rejected": 0}.get(kind)
            if kind == "policy":
                session = {"error": f"policy refusal of our IP ({c}): {m[:90]}"}
    for a in addresses:
        local = a.split("@")[0]
        r = dict(base, syntax_ok=int(a not in syntax_bad), is_role=int(local in ROLE), catch_all=catch_all, smtp_code=None)
        if a in syntax_bad:
            r.update(status="invalid", reason="bad syntax")
        elif not hosts:
            r.update(status="invalid", reason=mx_err or "no MX")
        elif not do_smtp:
            r.update(status="unknown", reason="mailbox check not run")
        elif "error" in session:
            r.update(status="unknown", reason=session["error"])
        else:
            code, msg = session["codes"][a]
            kind = classify(code, msg)
            r["smtp_code"] = code
            if catch_all == 1:
                r.update(status="catch_all", reason="server accepts any recipient on this domain")
            elif kind == "accepted" and catch_all == 0:
                r.update(status="verified", reason="recipient accepted; random address rejected")
            elif kind == "accepted":
                r.update(status="unknown", reason="accepted, but catch-all test was inconclusive")
            elif kind == "rejected" and catch_all == 0:
                r.update(status="invalid", reason=f"recipient rejected {code}: {msg[:80]}")
            elif kind == "rejected":
                r.update(status="unknown", reason=f"rejected {code} but the random probe was not rejected the same way: {msg[:60]}")
            elif kind == "policy":
                r.update(status="unknown", reason=f"policy refusal of our IP ({code}): {msg[:80]}")
            elif kind == "tempfail":
                r.update(status="unknown", reason=f"temporary failure {code} (greylisting or rate limit)")
            else:
                r.update(status="unknown", reason=f"unexpected reply {code}")
        results[a] = r
    per = (time.time() - t0) / max(1, len(addresses))
    for r in results.values():
        r["seconds"] = round(per, 2)
    return results
