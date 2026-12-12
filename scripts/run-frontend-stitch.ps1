# Starts the Stitch release frontend (frontend-stitch/) against the FastAPI backend on 127.0.0.1:8000.
#   .\scripts\run-frontend-stitch.ps1          # development server on http://localhost:3100
#   .\scripts\run-frontend-stitch.ps1 -Prod    # production build + start (use this for demos); port 3100 so it never collides with the original frontend on 3000
# The original frontend/ is untouched and remains the fallback: .\scripts\run-frontend.ps1
param([switch]$Prod, [int]$Port = 3100)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\frontend-stitch")
if (-not (Test-Path "node_modules")) { npm ci; if ($LASTEXITCODE -ne 0) { throw "npm ci failed" } }
if ($Prod) {
  npm run build; if ($LASTEXITCODE -ne 0) { throw "build failed" }
  npx next start -p $Port
} else {
  npx next dev -p $Port
}
