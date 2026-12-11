# RecruitShield one-command launch (Windows PowerShell 5.1+ or PowerShell 7).
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1          (or double-click scripts\start.cmd)
#   options: -BackendPort 8000 -FrontendPort 3000 -Dev
# Starts the backend (uvicorn) and the frontend (Next.js), records their PIDs AND start times in
# reports\windows\servers.json, waits for health checks, and prints the URLs. It never stops anything it did not start:
# if a port is busy it reports the owner and exits.
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000,
    [switch]$Dev
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root
$StateDir = Join-Path $Root "reports\windows"
New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
$StateFile = Join-Path $StateDir "servers.json"

function Fail([string]$msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

# ---- prerequisites --------------------------------------------------------------------------------------------
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { Fail "Python environment missing. Run: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1" }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Fail "Node.js not found on PATH. Install Node.js 20.9+ (LTS) from https://nodejs.org and reopen the terminal." }
if (-not (Test-Path (Join-Path $Root "frontend\node_modules"))) { Fail "Frontend dependencies missing. Run scripts\setup.ps1" }
& $Py -c "import recruitshield, fastapi, uvicorn" 2>$null
if ($LASTEXITCODE -ne 0) { Fail "Backend packages not importable from .venv. Re-run scripts\setup.ps1" }

if (Test-Path $StateFile) {
    $old = Get-Content $StateFile -Raw | ConvertFrom-Json
    $alive = @($old.processes | Where-Object { Get-Process -Id $_.pid -ErrorAction SilentlyContinue })
    if ($alive.Count -gt 0) { Fail "RecruitShield already appears to be running (see $StateFile). Run scripts\stop.ps1 first." }
}

# ---- port conflict detection (reports the owner, never kills it) ---------------------------------------------
function Get-PortOwner([int]$port) {
    $c = $null
    if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
        $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    }
    if ($c) {
        $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
        return "PID $($c.OwningProcess) ($($p.ProcessName))"
    }
    $line = netstat -ano | Select-String -Pattern "[:.]$port\s+\S+\s+LISTENING\s+(\d+)" | Select-Object -First 1
    if ($line) { return "PID $($line.Matches[0].Groups[1].Value)" }
    return $null
}
foreach ($p in @($BackendPort, $FrontendPort)) {
    $owner = Get-PortOwner $p
    if ($owner) { Fail "Port $p is already in use by $owner. Stop that program or pass -BackendPort/-FrontendPort with free ports. Nothing was started." }
}

# ---- launch ---------------------------------------------------------------------------------------------------
$BackendLog = Join-Path $StateDir "backend.log"
$FrontendLog = Join-Path $StateDir "frontend.log"
$env:RECRUITSHIELD_CORS = "http://localhost:$FrontendPort,http://127.0.0.1:$FrontendPort"
$backend = Start-Process -FilePath $Py -PassThru -WindowStyle Hidden `
    -ArgumentList @("-m", "uvicorn", "recruitshield.api.main:app", "--host", "127.0.0.1", "--port", "$BackendPort") `
    -RedirectStandardOutput $BackendLog -RedirectStandardError "$BackendLog.err"

$env:RECRUITSHIELD_API_URL = "http://127.0.0.1:$BackendPort"   # read by frontend\next.config.ts rewrites
$built = Test-Path (Join-Path $Root "frontend\.next\BUILD_ID")
if ($built -and -not $Dev -and $BackendPort -ne 8000) {
    Write-Host "Note: the production build's API rewrite was fixed at build time (port 8000 unless rebuilt). Using dev mode for port $BackendPort." -ForegroundColor Yellow
    $Dev = $true
}
$npmCmd = if ($Dev -or -not $built) { "npx --no-install next dev -p $FrontendPort" } else { "npx --no-install next start -p $FrontendPort" }
$frontend = Start-Process -FilePath "cmd.exe" -PassThru -WindowStyle Hidden -WorkingDirectory (Join-Path $Root "frontend") `
    -ArgumentList @("/c", "$npmCmd > `"$FrontendLog`" 2>&1")

$state = [ordered]@{
    started_at = (Get-Date).ToString("o")
    backend_url = "http://127.0.0.1:$BackendPort"
    frontend_url = "http://127.0.0.1:$FrontendPort"
    frontend_mode = $(if ($Dev -or -not $built) { "dev" } else { "production" })
    processes = @(
        [ordered]@{ role = "backend"; pid = $backend.Id; start_ticks = $backend.StartTime.Ticks; exe = $Py },
        [ordered]@{ role = "frontend"; pid = $frontend.Id; start_ticks = $frontend.StartTime.Ticks; exe = "cmd.exe (npm)" }
    )
}
$state | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 $StateFile

# ---- health checks --------------------------------------------------------------------------------------------
function Wait-Http([string]$url, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5; if ($r.StatusCode -lt 500) { return $true } } catch { }
        Start-Sleep -Seconds 1
    }
    return $false
}
Write-Host "Waiting for backend health check..."
if (-not (Wait-Http "http://127.0.0.1:$BackendPort/api/health" 60)) {
    Write-Host "Backend did not become healthy. Last log lines:" -ForegroundColor Red
    if (Test-Path "$BackendLog.err") { Get-Content "$BackendLog.err" -Tail 20 }
    & (Join-Path $PSScriptRoot "stop.ps1")
    exit 1
}
Write-Host "Backend healthy." -ForegroundColor Green
Write-Host "Waiting for frontend (first dev start can take a minute)..."
if (-not (Wait-Http "http://127.0.0.1:$FrontendPort" 180)) {
    Write-Host "Frontend did not respond. Last log lines:" -ForegroundColor Red
    if (Test-Path $FrontendLog) { Get-Content $FrontendLog -Tail 20 }
    & (Join-Path $PSScriptRoot "stop.ps1")
    exit 1
}
Write-Host ""
Write-Host "RecruitShield is running:" -ForegroundColor Green
Write-Host "  App:      http://127.0.0.1:$FrontendPort"
Write-Host "  API:      http://127.0.0.1:$BackendPort/api/health"
Write-Host "  API docs: http://127.0.0.1:$BackendPort/docs"
Write-Host "Stop with: powershell -ExecutionPolicy Bypass -File scripts\stop.ps1   (logs in reports\windows\)"
