"""Vercel entry point: the same FastAPI app, in online mode.

Vercel serves the built frontend (frontend/dist) from its CDN and routes /api/* to this function.
Only /tmp is writable on Vercel, so each browser's private workspace and the page cache live there. An instance
can be recycled between two clicks; the frontend keeps the confirmed profile in the browser and restores it.
Secrets (GROQ_API_KEY, optional GITHUB_TOKEN) are set in the Vercel project settings, never in this repo.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("PUBLIC_MODE", "on")
os.environ.setdefault("RUNTIME_DIR", "/tmp/ieys")
os.environ.setdefault("CACHE_DIR", "/tmp/ieys-cache")

from app.main import app  # noqa: E402,F401  (Vercel serves the ASGI object named `app`)
