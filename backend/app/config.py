"""Settings, paths and the two editable config files (weights.yaml, voice.yaml).

Everything secret comes from environment variables (or a local .env that git ignores).
Nothing in this file has a default that points at a real person.
"""
from __future__ import annotations

import os
import shutil
from contextvars import ContextVar
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"                      # committed: curated CSVs, seed DB, study results
CONFIG = ROOT / "config"                  # committed: weights.yaml, voice.yaml
SEED_DB = DATA / "seed.db"
BASE_RUNTIME = Path(os.getenv("RUNTIME_DIR", ROOT / ".data"))   # ignored: your CV, drafts, outbox
CACHE_DIR = Path(os.getenv("CACHE_DIR", DATA / "cache"))        # polite-fetch cache; point at /tmp on read-only hosts

# Online, every browser gets its own workspace folder (see main.Workspaces). Locally there is one: BASE_RUNTIME.
_workspace: ContextVar[Path | None] = ContextVar("ieys_workspace", default=None)


def runtime() -> Path:
    return _workspace.get() or BASE_RUNTIME


def __getattr__(name: str) -> Path:
    """config.RUNTIME, APP_DB, OUTBOX and UPLOADS resolve per request, so callers never change (PEP 562)."""
    sub = {"RUNTIME": "", "APP_DB": "app.db", "OUTBOX": "outbox", "UPLOADS": "uploads"}
    if name in sub:
        return runtime() / sub[name] if sub[name] else runtime()
    raise AttributeError(name)


def _load_dotenv() -> None:
    """Tiny .env reader so we do not need python-dotenv. Existing env vars win."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


# Sending. Founders are only ever emailed when you switch it on in Settings (local runs only); see delivery.py.
SEND_MODE = env("SEND_MODE", "dry").lower()           # dry | test
TEST_RECIPIENT = env("TEST_RECIPIENT")                 # your own inbox, only used in test mode
SMTP_HOST = env("SMTP_HOST")
SMTP_PORT = int(env("SMTP_PORT", "587"))
SMTP_USER = env("SMTP_USER")
SMTP_PASS = env("SMTP_PASS")

# Local model. If Ollama is not reachable every step uses its deterministic fallback.
OLLAMA_URL = env("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = env("OLLAMA_MODEL", "qwen2.5:7b-instruct")
LLM_ENABLED = env("LLM_ENABLED", "auto").lower()      # auto | off
DRAFT_TIME_BUDGET_S = float(env("DRAFT_TIME_BUDGET_S", "45"))

# Hosted model: Groq's OpenAI-compatible API. With LLM_PROVIDER=auto, Groq is used whenever a key is set.
LLM_PROVIDER = env("LLM_PROVIDER", "auto").lower()      # auto | groq | ollama
GROQ_API_KEY = env("GROQ_API_KEY")                      # set on the host, never in the repo
GROQ_MODEL = env("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_URL = env("GROQ_URL", "https://api.groq.com/openai/v1")
GITHUB_TOKEN = env("GITHUB_TOKEN")                      # optional: a shared server IP soon uses up GitHub's 60 calls/hour

# Online mode: a private workspace per browser, no SMTP at all, model calls capped, no fetching of private addresses.
PUBLIC_MODE = env("PUBLIC_MODE", "off").lower() in ("1", "on", "true", "yes")
WORKSPACE_TTL_H = float(env("WORKSPACE_TTL_H", "48"))
LLM_CALLS_PER_HOUR = int(env("LLM_CALLS_PER_HOUR", "60"))     # per workspace, online only
LLM_CALLS_PER_DAY = int(env("LLM_CALLS_PER_DAY", "2000"))     # whole site, online only


def ensure_runtime() -> Path:
    """First launch (or a new online workspace): copy the committed seed DB into the runtime folder."""
    r = runtime()
    for d in (r, r / "outbox", r / "uploads"):
        d.mkdir(parents=True, exist_ok=True)
    if not (r / "app.db").exists() and SEED_DB.exists():
        shutil.copyfile(SEED_DB, r / "app.db")
    return r


def _yaml(name: str) -> dict:
    """Runtime copy wins over the committed default (voice rules you kept live there)."""
    local = runtime() / name
    path = local if local.exists() else CONFIG / name
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def weights() -> dict:
    return _yaml("weights.yaml")


def voice() -> dict:
    return _yaml("voice.yaml")


def save_voice(data: dict) -> None:
    runtime().mkdir(parents=True, exist_ok=True)
    (runtime() / "voice.yaml").write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
