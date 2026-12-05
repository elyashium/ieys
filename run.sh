#!/usr/bin/env sh
# Set up (first run) and start Common Ground on http://127.0.0.1:8000
set -e
cd "$(dirname "$0")"
if [ -x .venv/Scripts/python ]; then PY=.venv/Scripts/python; else PY=.venv/bin/python; fi
if [ ! -x "$PY" ]; then
  python -m venv .venv || python3 -m venv .venv
  if [ -x .venv/Scripts/python ]; then PY=.venv/Scripts/python; else PY=.venv/bin/python; fi
  "$PY" -m pip install -q -r backend/requirements.txt
fi
if [ ! -d frontend/dist ]; then (cd frontend && npm install && npm run build); fi
cd backend && exec "../$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
