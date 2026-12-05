"""Settings, paths and the two editable config files (weights.yaml, voice.yaml).

Everything secret comes from environment variables (or a local .env that git ignores).
Nothing in this file has a default that points at a real person.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"                      # committed: curated CSVs, seed DB, study results
CONFIG = ROOT / "config"                  # committed: weights.yaml, voice.yaml
RUNTIME = Path(os.getenv("RUNTIME_DIR", ROOT / ".data"))   # ignored: your CV, drafts, outbox
SEED_DB = DATA / "seed.db"
APP_DB = RUNTIME / "app.db"
OUTBOX = RUNTIME / "outbox"
UPLOADS = RUNTIME / "uploads"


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


# Sending. There is deliberately no mode that addresses a founder.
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


def ensure_runtime() -> None:
    """First launch: copy the committed seed DB into the ignored runtime folder."""
    for d in (RUNTIME, OUTBOX, UPLOADS):
        d.mkdir(parents=True, exist_ok=True)
    if not APP_DB.exists() and SEED_DB.exists():
        shutil.copyfile(SEED_DB, APP_DB)


def _yaml(name: str) -> dict:
    """Runtime copy wins over the committed default (voice rules you kept live there)."""
    local = RUNTIME / name
    path = local if local.exists() else CONFIG / name
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def weights() -> dict:
    return _yaml("weights.yaml")


def voice() -> dict:
    return _yaml("voice.yaml")


def save_voice(data: dict) -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    (RUNTIME / "voice.yaml").write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
