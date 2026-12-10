$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
.\.venv\Scripts\python.exe -m uvicorn recruitshield.api.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir backend
