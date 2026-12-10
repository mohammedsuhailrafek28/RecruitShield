$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path ".venv")) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e "backend[dev,ml]" -e "ml[dev]"
Push-Location frontend
npm ci --no-audit --no-fund
Pop-Location
Write-Host "Setup complete. Run scripts\run-backend.ps1 and scripts\run-frontend.ps1 in two terminals."
