$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root "backend")
try { & (Join-Path $root ".venv\Scripts\python.exe") -m alembic upgrade head } finally { Pop-Location }
