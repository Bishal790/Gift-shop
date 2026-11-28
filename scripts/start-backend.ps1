$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root "backend")
try { & (Join-Path $root ".venv\Scripts\python.exe") -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 } finally { Pop-Location }
