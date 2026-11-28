$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "scripts\start-backend.ps1"
$frontend = Join-Path $root "scripts\start-frontend.ps1"
Start-Process powershell -WindowStyle Hidden -ArgumentList @("-NoExit","-ExecutionPolicy","Bypass","-File",$backend)
Start-Process powershell -WindowStyle Hidden -ArgumentList @("-NoExit","-ExecutionPolicy","Bypass","-File",$frontend)
