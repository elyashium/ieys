"""Local model access through Ollama's HTTP API. No API keys, no SDK.

Every call returns (result_or_None, run_record). None means "use the deterministic fallback"; the caller
never has to know why. The run record goes to the ledger (runs table) so the Inspector can show it.
"""
from __future__ import annotations

import json
import time

import httpx

from . import config

_available: tuple[float, bool] | None = None


def available() -> bool:
    """Cached for 30 s so a missing Ollama costs one 1-second probe, not one per call."""
    global _available
    if config.LLM_ENABLED == "off":
        return False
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
    return config.OLLAMA_MODEL if available() else "deterministic"


def generate_json(prompt: str, schema: dict, step: str, system: str = "", timeout: float = 120,
                  retries: int = 1, temperature: float = 0.3) -> tuple[dict | None, dict]:
    """Constrained JSON output (Ollama `format` = JSON schema). Retry once, then give up -> fallback."""
    run = {"step": step, "model": config.OLLAMA_MODEL, "prompt": (system + "\n\n" + prompt).strip(),
           "tokens_in": None, "tokens_out": None, "ok": 0, "output": "", "note": ""}
    if not available():
        run.update(model="deterministic", note="ollama not reachable; fallback used")
        return None, run
    t0 = time.time()
    for attempt in range(retries + 1):
        try:
            r = httpx.post(f"{config.OLLAMA_URL}/api/chat", timeout=timeout, json={
                "model": config.OLLAMA_MODEL, "stream": False, "format": schema,
                "options": {"temperature": temperature, "num_ctx": 8192},     # Ollama's default 2k context cuts sources off
                "messages": ([{"role": "system", "content": system}] if system else []) +
                            [{"role": "user", "content": prompt}]})
            d = r.json()
            run.update(tokens_in=d.get("prompt_eval_count"), tokens_out=d.get("eval_count"),
                       output=d.get("message", {}).get("content", ""))
            out = json.loads(run["output"])
            run.update(ok=1, seconds=round(time.time() - t0, 2), note=f"attempt {attempt + 1}")
            return out, run
        except (httpx.HTTPError, ValueError, KeyError) as e:
            run["note"] = f"attempt {attempt + 1} failed: {type(e).__name__}"
    run["seconds"] = round(time.time() - t0, 2)
    return None, run
