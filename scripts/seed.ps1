$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root "backend")
try { & (Join-Path $root ".venv\Scripts\python.exe") -m scripts.seed_initial_data } finally { Pop-Location }
