# Set up (first run) and start Common Ground on http://127.0.0.1:8000
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .venv\Scripts\python.exe)) {
  python -m venv .venv
  .venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt
}
if (-not (Test-Path frontend\dist)) { Push-Location frontend; npm install; npm run build; Pop-Location }
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
