# RecruitShield competition release: one command for the trained backend + the release frontend (frontend-stitch).
#
#   powershell -ExecutionPolicy Bypass -File scripts\start-release.ps1              # trained model, preloaded
#   powershell -ExecutionPolicy Bypass -File scripts\start-release.ps1 -SelfTest    # + one live investigation as a check
#   powershell -ExecutionPolicy Bypass -File scripts\start-release.ps1 -RulesOnly   # KNIGHTFALL C: no GPU / no model
#   powershell -ExecutionPolicy Bypass -File scripts\start-release.ps1 -PublicDemo  # before exposing it (Cloudflare Tunnel):
#        separate fresh database (never your own cases), per-browser case isolation, no live lookups, rate limits
#   options: -BackendPort 8000 -FrontendPort 3100 -Checkpoint <dir> -ModelTimeoutS 240 -RequireModel -Rebuild -PublicDemo
#
# Stop with: powershell -ExecutionPolicy Bypass -File scripts\stop-release.ps1
#
# Guarantees
# - Never stops a process it did not start. A busy port is reported with its owner and nothing is started.
# - Separate state file (reports\windows\release-servers.json): it never interferes with scripts\start.ps1 / stop.ps1
#   (the original frontend, the KNIGHTFALL fallback) and the two can run side by side (original UI on 3000, release UI on 3100).
# - The model configuration is the one chosen on the DEV set by the pre-registered rule (training_aligned prompt,
#   no JSON prefill, free decoding, 4-bit NF4). Nothing here was tuned on frozen-benchmark outcomes.
# - If the trained-model prerequisites are missing it starts in rules-only mode and says so loudly, unless -RequireModel.
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3100,
    [string]$Checkpoint = "",
    [int]$ModelTimeoutS = 240,
    [switch]$RulesOnly,
    [switch]$RequireModel,
    [switch]$SelfTest,
    [switch]$Rebuild,
    [switch]$PublicDemo
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root
$StateDir = Join-Path $Root "reports\windows"
New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
$StateFile = Join-Path $StateDir "release-servers.json"
$Web = Join-Path $Root "frontend-stitch"
if (-not $Checkpoint) { $Checkpoint = Join-Path $Root "models\adaption\38df1a96" }

function Fail([string]$msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function Warn([string]$msg) { Write-Host "WARNING: $msg" -ForegroundColor Yellow }
function Ok([string]$msg) { Write-Host "  ok  $msg" -ForegroundColor Green }

Write-Host "RecruitShield release start  ($Root)" -ForegroundColor Cyan

# Windows PowerShell 5.1 turns a native command's redirected stderr into terminating errors under ErrorAction Stop
# (torch prints warnings on import), so every Python probe runs with Continue and only its exit code and last line count.
function Invoke-Py([string]$code) {
    $old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try { $out = & $Py -c $code 2>$null; $rc = $LASTEXITCODE } finally { $ErrorActionPreference = $old }
    return [pscustomobject]@{ rc = $rc; out = [string]($out | Select-Object -Last 1) }
}

# ---- 1. prerequisites ----------------------------------------------------------------------------------------
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { Fail "Python environment missing (.venv). Run: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1" }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Fail "Node.js not found on PATH. Install Node.js 20.9+ LTS and reopen the terminal." }
if (-not (Test-Path (Join-Path $Web "package.json"))) { Fail "frontend-stitch\ not found: check out branch feat/stitch-release-ui first." }
# the backend package is imported from backend\ directly; it does not need to be pip-installed into .venv
$env:PYTHONPATH = "$Root\backend"
if ((Invoke-Py "import fastapi, uvicorn, recruitshield.api.main").rc -ne 0) { Fail "Backend does not import from .venv (fastapi/uvicorn/recruitshield). Run: .\.venv\Scripts\python -m pip install -e backend" }
Ok "backend imports"
if ((Invoke-Py "import pandas").rc -ne 0) { Warn "pandas is not installed: the EMSCAD baseline column will show 'unavailable' (investigations still complete). Optional fix: .\.venv\Scripts\python -m pip install `"pandas>=2.1,<4`"" }
if ((Invoke-Py "import dns.resolver").rc -ne 0) { Warn "dnspython is not installed: the optional live DNS lookup reports 'unavailable'. Demo cases do not use live lookups." }

if (Test-Path $StateFile) {
    $old = Get-Content $StateFile -Raw | ConvertFrom-Json
    $alive = @($old.processes | Where-Object { $pp = Get-Process -Id $_.pid -ErrorAction SilentlyContinue; $pp -and $pp.StartTime.Ticks -eq [int64]$_.start_ticks })
    if ($alive.Count -gt 0) { Fail "The release servers already appear to be running ($StateFile). Run scripts\stop-release.ps1 first." }
}

# ---- 2. ports (report the owner, never kill it) --------------------------------------------------------------
function Get-PortOwner([int]$port) {
    if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
        $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($c) { $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue; return "PID $($c.OwningProcess) ($($p.ProcessName))" }
    }
    $line = netstat -ano | Select-String -Pattern "[:.]$port\s+\S+\s+LISTENING\s+(\d+)" | Select-Object -First 1
    if ($line) { return "PID $($line.Matches[0].Groups[1].Value)" }
    return $null
}
foreach ($p in @($BackendPort, $FrontendPort)) {
    $owner = Get-PortOwner $p
    if ($owner) {
        $hint = if ($p -eq $BackendPort) { "If it is a RecruitShield backend you started with scripts\start.ps1 or run-backend.ps1, stop that one first (scripts\stop.ps1 or Ctrl+C in its window), or pass -BackendPort 8001." } else { "Pass -FrontendPort with a free port (the original frontend uses 3000; the release default is 3100)." }
        Fail "Port $p is already in use by $owner. Nothing was started. $hint"
    }
}
Ok "ports $BackendPort (API) and $FrontendPort (UI) are free"

# ---- 3. trained-model configuration ---------------------------------------------------------------------------
$mode = "rules-only"
if (-not $RulesOnly) {
    $problems = @()
    foreach ($f in @("adapter_config.json", "adapter_model.safetensors", "tokenizer.json")) {
        if (-not (Test-Path (Join-Path $Checkpoint $f))) { $problems += "missing $f in $Checkpoint" }
    }
    $pr = Invoke-Py "import torch, transformers, peft, bitsandbytes; print('cuda' if torch.cuda.is_available() else 'nocuda', torch.__version__, transformers.__version__, peft.__version__)"
    $probe = $pr.out
    if ($pr.rc -ne 0) { $problems += "inference packages missing (torch/transformers/peft/bitsandbytes): pip install -r requirements-inference-windows.txt" }
    elseif ($probe -notlike "cuda*") { $problems += "PyTorch cannot see the GPU ($probe)" }
    if ($problems.Count -eq 0) {
        $mode = "trained"
        Ok "trained model: checkpoint $Checkpoint; $probe"
    } else {
        foreach ($x in $problems) { Warn $x }
        if ($RequireModel) { Fail "Trained model prerequisites not met (-RequireModel)." }
        Warn "Starting in RULES-ONLY mode (KNIGHTFALL C). The UI will show the trained model as not configured."
    }
}
if ($mode -eq "trained") {
    $env:RECRUITSHIELD_ADAPTION_CHECKPOINT = $Checkpoint
    $env:RECRUITSHIELD_ADAPTION_BASE_MODEL = "google/gemma-3-4b-pt"   # cached locally; same weights the adapter was trained on
    $env:RECRUITSHIELD_ADAPTION_4BIT = "1"
    $env:RECRUITSHIELD_ADAPTION_PRELOAD = "1"                          # load once at startup in the background (~36-46 s)
    $env:HF_HUB_OFFLINE = "1"                                          # never download during a demo
    $env:RECRUITSHIELD_PROMPT_FORMAT = "training_aligned"              # chosen on DEV by the pre-registered rule
    $env:RECRUITSHIELD_JSON_PREFILL = "0"
    $env:RECRUITSHIELD_DECODING = "free"
    $env:RECRUITSHIELD_MODEL_TIMEOUT_S = "$ModelTimeoutS"              # measured latency: median 50 s, p90 86 s; on timeout the rules result stands
} else {
    foreach ($v in @("RECRUITSHIELD_ADAPTION_CHECKPOINT", "RECRUITSHIELD_ADAPTION_PRELOAD")) { Remove-Item "Env:$v" -ErrorAction SilentlyContinue }
}
Remove-Item Env:RECRUITSHIELD_ADAPTION_MODE -ErrorAction SilentlyContinue   # never the mock adapter in a release run
if ($PublicDemo) {
    $env:RECRUITSHIELD_PUBLIC_DEMO = "1"; $env:RECRUITSHIELD_TRUST_PROXY = "1"; $env:RECRUITSHIELD_RETENTION_DAYS = "1"
    $env:RECRUITSHIELD_DB = Join-Path $StateDir "public-demo.sqlite3"   # NOT data\recruitshield.sqlite3 (your own investigations)
    if (-not $env:RECRUITSHIELD_CLIENT_SALT) { $env:RECRUITSHIELD_CLIENT_SALT = [guid]::NewGuid().ToString("N") }
    Ok "public-demo mode: separate database $($env:RECRUITSHIELD_DB); live lookups off; per-browser isolation"
} else {
    foreach ($v in @("RECRUITSHIELD_PUBLIC_DEMO", "RECRUITSHIELD_TRUST_PROXY")) { Remove-Item "Env:$v" -ErrorAction SilentlyContinue }
}
$env:RECRUITSHIELD_CORS = "http://localhost:$FrontendPort,http://127.0.0.1:$FrontendPort,http://localhost:3000,http://127.0.0.1:3000"

# ---- 4. frontend build (the API address is fixed into the production build) ------------------------------------
$env:RECRUITSHIELD_API_URL = "http://127.0.0.1:$BackendPort"
if (-not (Test-Path (Join-Path $Web "node_modules"))) {
    Write-Host "Installing frontend dependencies (npm ci, needs internet once)..."
    Push-Location $Web; cmd /c "npm ci"; $rc = $LASTEXITCODE; Pop-Location
    if ($rc -ne 0) { Fail "npm ci failed in frontend-stitch." }
}
$Stamp = Join-Path $Web ".next\rs-api-url.txt"
$needBuild = $Rebuild -or -not (Test-Path (Join-Path $Web ".next\BUILD_ID")) -or -not (Test-Path $Stamp) -or ((Get-Content $Stamp -Raw).Trim() -ne $env:RECRUITSHIELD_API_URL)
if ($needBuild) {
    Write-Host "Building frontend-stitch for $($env:RECRUITSHIELD_API_URL) ..."
    Push-Location $Web; cmd /c "npm run build"; $rc = $LASTEXITCODE; Pop-Location
    if ($rc -ne 0) { Fail "Frontend build failed. Fallback: scripts\start.ps1 (original frontend)." }
    Set-Content -Encoding ASCII -Path $Stamp -Value $env:RECRUITSHIELD_API_URL
}
Ok "frontend build ready"

# ---- 5. launch ----------------------------------------------------------------------------------------------------
$BackendLog = Join-Path $StateDir "release-backend.log"
$FrontendLog = Join-Path $StateDir "release-frontend.log"
# no --reload: a reloader would start a second process and load the model twice
$backend = Start-Process -FilePath $Py -PassThru -WindowStyle Hidden -WorkingDirectory $Root `
    -ArgumentList @("-m", "uvicorn", "recruitshield.api.main:app", "--host", "127.0.0.1", "--port", "$BackendPort") `
    -RedirectStandardOutput $BackendLog -RedirectStandardError "$BackendLog.err"
$frontend = Start-Process -FilePath "cmd.exe" -PassThru -WindowStyle Hidden -WorkingDirectory $Web `
    -ArgumentList @("/c", "npx --no-install next start -p $FrontendPort > `"$FrontendLog`" 2>&1")
$state = [ordered]@{
    started_at = (Get-Date).ToString("o"); mode = $mode; checkpoint = $(if ($mode -eq "trained") { $Checkpoint } else { $null })
    backend_url = "http://127.0.0.1:$BackendPort"; frontend_url = "http://127.0.0.1:$FrontendPort"
    processes = @(
        [ordered]@{ role = "backend"; pid = $backend.Id; start_ticks = $backend.StartTime.Ticks },
        [ordered]@{ role = "frontend"; pid = $frontend.Id; start_ticks = $frontend.StartTime.Ticks }
    )
}
$state | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 $StateFile

function Wait-Http([string]$url, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5; if ($r.StatusCode -lt 500) { return $true } } catch { }
        Start-Sleep -Seconds 1
    }
    return $false
}
Write-Host "Waiting for the backend..."
if (-not (Wait-Http "http://127.0.0.1:$BackendPort/api/health" 90)) {
    Write-Host "Backend did not become healthy. Last log lines:" -ForegroundColor Red
    if (Test-Path "$BackendLog.err") { Get-Content "$BackendLog.err" -Tail 25 }
    & (Join-Path $PSScriptRoot "stop-release.ps1"); exit 1
}
Ok "backend healthy"
$status = Invoke-RestMethod "http://127.0.0.1:$BackendPort/api/models/status"
$tm = $status.adaption.trained_model
Write-Host ("  trained model: available={0}  {1}" -f $tm.available, $tm.detail)
if ($mode -eq "trained" -and -not $tm.available) { Warn "Backend reports the trained model as unavailable; investigations will be rules-only. See $BackendLog.err" }
Write-Host "Waiting for the frontend..."
if (-not (Wait-Http "http://127.0.0.1:$FrontendPort" 120)) {
    Write-Host "Frontend did not respond. Last log lines:" -ForegroundColor Red
    if (Test-Path $FrontendLog) { Get-Content $FrontendLog -Tail 25 }
    & (Join-Path $PSScriptRoot "stop-release.ps1"); exit 1
}
Ok "frontend serving"

if ($mode -eq "trained") {
    # the preload runs in a background thread; its failure appears only in the backend error log
    Write-Host "Model preload runs in the background (about 40 s). Watching the log for load errors..."
    Start-Sleep -Seconds 50
    $err = if (Test-Path "$BackendLog.err") { Get-Content "$BackendLog.err" -Raw } else { "" }
    if ($err -match "model-preload|Traceback") { Warn "The backend log shows an error during model preload. Investigations will fall back to rules. Last lines:"; Get-Content "$BackendLog.err" -Tail 25 }
    else { Ok "no preload errors in the log" }
}

# ---- 6. optional self-test: one genuine investigation through the real API -------------------------------------
if ($SelfTest) {
    $case = Get-Content (Join-Path $Root "demo\cases\06_model_contribution_pending.json") -Raw | ConvertFrom-Json
    Write-Host "Self-test: running fictional demo case 06 through the live API (trained model: up to $ModelTimeoutS s)..."
    $hdr = @{ "X-RS-Client" = "selftest-" + [guid]::NewGuid().ToString("N") }   # required in public-demo mode, harmless otherwise
    $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$BackendPort/api/investigations" -ContentType "application/json" -Headers $hdr -Body ($case.request | ConvertTo-Json -Depth 10)
    $id = $r.investigation_id; $t0 = Get-Date
    do { Start-Sleep -Seconds 3; $inv = Invoke-RestMethod -Headers $hdr "http://127.0.0.1:$BackendPort/api/investigations/$id" } while ($inv.status -in @("pending", "running") -and ((Get-Date) - $t0).TotalSeconds -lt ($ModelTimeoutS + 60))
    $trained = @($inv.models | Where-Object { $_.inference_mode -eq "adaption_trained" }) | Select-Object -First 1
    Write-Host ("  status={0}  risk={1}  decided_by={2}  trained_ran={3}  ({4:N0} s)" -f $inv.status, $inv.risk.category, $inv.risk.decided_by, [bool]($trained -and $trained.available), ((Get-Date) - $t0).TotalSeconds)
    if ($trained -and $trained.detail) { Write-Host "  trained channel: $($trained.detail)" }
    Write-Host "  open: http://127.0.0.1:$FrontendPort/app/cases/$id"
    if ($inv.status -ne "completed") { Warn "Self-test investigation did not complete." }
    elseif ($mode -eq "trained" -and -not ($trained -and $trained.available)) { Warn "Investigation completed, but the trained model did not run (rules result stands)." }
    else { Ok "self-test investigation completed" }
}

Write-Host ""
Write-Host "RecruitShield release is running ($mode mode):" -ForegroundColor Green
Write-Host "  App:      http://127.0.0.1:$FrontendPort"
Write-Host "  API:      http://127.0.0.1:$BackendPort/api/health"
Write-Host "  Logs:     reports\windows\release-backend.log(.err), release-frontend.log"
Write-Host "  Stop:     powershell -ExecutionPolicy Bypass -File scripts\stop-release.ps1"
Write-Host "  Fallback: scripts\stop-release.ps1 then scripts\start.ps1 (original frontend, KNIGHTFALL)"
