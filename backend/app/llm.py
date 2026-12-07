"""Model access over plain HTTP, no SDK: Groq's hosted API or a local Ollama.

* Groq (GROQ_API_KEY set): openai/gpt-oss-120b through the OpenAI-compatible chat API, JSON schema output.
* Ollama (no key): a local model such as qwen2.5:3b-instruct. Nothing leaves the machine.

Every call returns (result_or_None, run_record). None means "use the deterministic fallback"; the caller
never has to know why. The run record goes to the ledger (runs table) so the Inspector can show it.
The API key is only ever sent in the Authorization header; it is never logged or stored in a run.
"""
from __future__ import annotations

import json
import re
import threading
import time

import httpx

from . import config

_available: tuple[float, bool] | None = None
_lock = threading.Lock()
_calls: dict[str, list[float]] = {}     # online only: model calls per workspace in the last hour
_site: list[float] = []                 # online only: model calls across the site in the last day


def provider() -> str:
    p = config.LLM_PROVIDER
    if p == "auto":
        return "groq" if config.GROQ_API_KEY else "ollama"
    return p


def available() -> bool:
    """Groq: a key is set. Ollama: the exact tag is pulled (probe cached for 30 s)."""
    global _available
    if config.LLM_ENABLED == "off":
        return False
    if provider() == "groq":
        return bool(config.GROQ_API_KEY)
    if _available and time.time() - _available[0] < 30:
        return _available[1]
    try:
        r = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=1.0)
        names = [m["name"] for m in r.json().get("models", [])]
        ok = r.status_code == 200 and config.OLLAMA_MODEL in names        # the exact tag must be pulled
    except (httpx.HTTPError, ValueError):
        ok = False
    _available = (time.time(), ok)
    return ok


def model_name() -> str:
    if not available():
        return "deterministic"
    return config.GROQ_MODEL if provider() == "groq" else config.OLLAMA_MODEL


def _over_limit() -> str:
    """Online, a shared key must not be drained by one visitor. Over the cap, the template writes instead."""
    if not config.PUBLIC_MODE:
        return ""
    now, key = time.time(), str(config.runtime())
    with _lock:
        mine = [t for t in _calls.get(key, []) if now - t < 3600]
        _site[:] = [t for t in _site if now - t < 86400]
        if len(mine) >= config.LLM_CALLS_PER_HOUR:
            return f"hourly limit of {config.LLM_CALLS_PER_HOUR} model calls reached; template used"
        if len(_site) >= config.LLM_CALLS_PER_DAY:
            return "the site's daily model budget is used up; template used"
        _calls[key] = mine + [now]
        _site.append(now)
    return ""


def _schema_name(step: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", step)[:60] or "output"


def _groq(messages: list[dict], schema: dict, step: str, timeout: float, temperature: float) -> tuple[str, int | None, int | None]:
    url, headers = f"{config.GROQ_URL}/chat/completions", {"Authorization": f"Bearer {config.GROQ_API_KEY}"}
    body = {"model": config.GROQ_MODEL, "messages": messages, "temperature": temperature, "reasoning_effort": "low",
            "response_format": {"type": "json_schema", "json_schema": {"name": _schema_name(step), "schema": schema}}}
    r = httpx.post(url, json=body, headers=headers, timeout=timeout)
    if r.status_code == 400:
        # this model or schema is not accepted for structured output: plain JSON mode, schema in the prompt
        body.pop("reasoning_effort")
        body["response_format"] = {"type": "json_object"}
        body["messages"] = messages[:-1] + [{"role": "user", "content": messages[-1]["content"] +
                                             "\n\nReply with one JSON object only, matching this JSON schema:\n" + json.dumps(schema)}]
        r = httpx.post(url, json=body, headers=headers, timeout=timeout)
    if r.status_code == 429:                       # rate limited: one short wait if Groq says it is short
        wait = float(r.headers.get("retry-after") or 2)
        if wait <= 8:
            time.sleep(wait)
            r = httpx.post(url, json=body, headers=headers, timeout=timeout)
    r.raise_for_status()
    d = r.json()
    usage = d.get("usage") or {}
    return d["choices"][0]["message"].get("content") or "", usage.get("prompt_tokens"), usage.get("completion_tokens")


def _ollama(messages: list[dict], schema: dict, timeout: float, temperature: float) -> tuple[str, int | None, int | None]:
    r = httpx.post(f"{config.OLLAMA_URL}/api/chat", timeout=timeout, json={
        "model": config.OLLAMA_MODEL, "stream": False, "format": schema,
        "options": {"temperature": temperature, "num_ctx": 8192},     # Ollama's default 2k context cuts sources off
        "messages": messages})
    d = r.json()
    return d.get("message", {}).get("content", ""), d.get("prompt_eval_count"), d.get("eval_count")


def generate_json(prompt: str, schema: dict, step: str, system: str = "", timeout: float = 120,
                  retries: int = 1, temperature: float = 0.3) -> tuple[dict | None, dict]:
    """Constrained JSON output. Retry once, then give up -> fallback."""
    run = {"step": step, "model": model_name(), "prompt": (system + "\n\n" + prompt).strip(),
           "tokens_in": None, "tokens_out": None, "ok": 0, "output": "", "note": ""}
    if not available():
        run.update(model="deterministic", note="no model reachable; fallback used")
        return None, run
    limited = _over_limit()
    if limited:
        run.update(model="deterministic", note=limited)
        return None, run
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    t0 = time.time()
    for attempt in range(retries + 1):
        try:
            if provider() == "groq":
                text, tin, tout = _groq(messages, schema, step, timeout, temperature)
            else:
                text, tin, tout = _ollama(messages, schema, timeout, temperature)
            run.update(tokens_in=tin, tokens_out=tout, output=text)
            out = json.loads(text)
            run.update(ok=1, seconds=round(time.time() - t0, 2), note=f"{provider()}, attempt {attempt + 1}")
            return out, run
        except httpx.HTTPStatusError as e:
            run["note"] = f"attempt {attempt + 1} failed: HTTP {e.response.status_code}"
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as e:
            run["note"] = f"attempt {attempt + 1} failed: {type(e).__name__}"
    run["seconds"] = round(time.time() - t0, 2)
    return None, run
