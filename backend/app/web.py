"""Polite fetching for the seed and email study scripts. The running app never fetches.

Rules enforced here, in code:
  * robots.txt is read once per host and every URL is checked against it
  * at least MIN_GAP seconds between two requests to the same host
  * every response (or refusal) is cached on disk, so a rebuild works offline
  * hosts on the do-not-automate list are refused outright, whatever robots.txt says
"""
from __future__ import annotations

import hashlib
import html
import re
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import ipaddress
import socket

import httpx

from . import config
from .config import CACHE_DIR

UA = "ieys-research/0.2 (student project; reads robots.txt; 1 req per 2s per host)"
MIN_GAP = 2.0
CACHE = CACHE_DIR


def public_host(url: str) -> bool:
    """Online, a visitor can hand us any portfolio URL. Only fetch public internet hosts: no localhost,
    private ranges or cloud metadata addresses (checked again on every redirect)."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        if not ip.is_global or ip.is_multicast:
            return False
    return True


def _guard_request(request: httpx.Request) -> None:
    if config.PUBLIC_MODE and not public_host(str(request.url)):
        raise httpx.RequestError("blocked: not a public internet address", request=request)
# Sites whose terms forbid automated collection or need a login. Used for manual discovery only.
NEVER_AUTOMATE = ("linkedin.com", "wellfound.com", "angel.co", "crunchbase.com", "tracxn.com",
                  "careerlift", "foorilla.com", "glassdoor", "naukri.com")


@dataclass
class Page:
    url: str
    status: int            # HTTP status, or 0 when we did not fetch
    text: str
    fetched_at: str
    robots: str            # allowed | disallowed | blocked_by_policy | robots_unreachable
    from_cache: bool = False


class PoliteFetcher:
    def __init__(self, offline: bool = False):
        self.offline = offline
        self.client = httpx.Client(headers={"User-Agent": UA}, timeout=20, follow_redirects=True,
                                   event_hooks={"request": [_guard_request]})
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        CACHE.mkdir(parents=True, exist_ok=True)

    # -- cache -------------------------------------------------------------
    @staticmethod
    def _key(url: str) -> Path:
        return CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")

    def _read_cache(self, url: str) -> Page | None:
        p = self._key(url)
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            return Page(**d, from_cache=True)
        return None

    def _write_cache(self, page: Page) -> None:
        d = page.__dict__.copy()
        d.pop("from_cache")
        self._key(page.url).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    # -- politeness --------------------------------------------------------
    def _wait(self, host: str) -> None:
        with self._lock:
            gap = time.time() - self._last.get(host, 0)
            if gap < MIN_GAP:
                time.sleep(MIN_GAP - gap)
            self._last[host] = time.time()

    def robots_ok(self, url: str) -> str:
        host = urlparse(url).netloc.lower()
        if any(b in host for b in NEVER_AUTOMATE):
            return "blocked_by_policy"
        if host not in self._robots:
            rp = RobotFileParser()
            try:
                self._wait(host)
                r = self.client.get(f"https://{host}/robots.txt")
                if r.status_code >= 400:
                    rp.parse([])            # no robots.txt means everything is allowed
                else:
                    rp.parse(r.text.splitlines())
                self._robots[host] = rp
            except httpx.HTTPError:
                self._robots[host] = None
        rp = self._robots[host]
        if rp is None:
            return "robots_unreachable"
        return "allowed" if rp.can_fetch(UA, url) else "disallowed"

    def get(self, url: str, use_cache: bool = True) -> Page:
        if use_cache:
            cached = self._read_cache(url)
            if cached:
                return cached
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        if self.offline:
            return Page(url, 0, "", now, "offline")
        if config.PUBLIC_MODE and not public_host(url):
            return Page(url, 0, "", now, "blocked_private_address")
        verdict = self.robots_ok(url)
        if verdict != "allowed":
            page = Page(url, 0, "", now, verdict)
            self._write_cache(page)
            return page
        host = urlparse(url).netloc.lower()
        self._wait(host)
        for attempt in range(3):                       # small backoff wrapper
            try:
                r = self.client.get(url)
                text = r.text if "html" in r.headers.get("content-type", "") or "json" in r.headers.get("content-type", "") else ""
                page = Page(url, r.status_code, text[:600_000], now, "allowed")
                break
            except httpx.HTTPError as e:
                page = Page(url, 0, f"error: {type(e).__name__}", now, "allowed")
                time.sleep(2 * (attempt + 1))
        self._write_cache(page)
        return page


def visible_text(h: str) -> str:
    """HTML -> readable text: drop scripts/styles/svg, strip tags, collapse whitespace."""
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def links_in(h: str, base: str) -> list[str]:
    """Absolute same-site links from a page, without fragments or queries."""
    from urllib.parse import urljoin
    host = urlparse(base).netloc.lower().removeprefix("www.")
    out = []
    for href in re.findall(r"""href=["']([^"'#?]+)""", h, re.I):
        u = urljoin(base, href).rstrip("/")
        if urlparse(u).netloc.lower().removeprefix("www.") == host and u not in out:
            out.append(u)
    return out
