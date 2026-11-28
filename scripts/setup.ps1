$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:PIP_NO_INDEX = "0"
$env:NPM_CONFIG_OFFLINE = "false"
if (-not (Test-Path (Join-Path $root ".venv\Scripts\python.exe"))) { python -m venv (Join-Path $root ".venv") }
& (Join-Path $root ".venv\Scripts\python.exe") -m pip install --upgrade pip
& (Join-Path $root ".venv\Scripts\python.exe") -m pip install -r (Join-Path $root "backend\requirements-dev.txt")
Push-Location (Join-Path $root "frontend")
try { npm install } finally { Pop-Location }
