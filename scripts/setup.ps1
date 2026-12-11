# RecruitShield one-command setup (Windows). Idempotent; safe to re-run.
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1      (or double-click scripts\setup.cmd)
#   -Build : also build the production frontend (lets scripts\start.ps1 run `next start` instead of dev mode)
param([switch]$Build)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root
function Fail([string]$msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

# ---- prerequisites with clear messages -----------------------------------------------------------------------
$pyCmd = $null
foreach ($c in @("py -3.12", "py -3.11", "py -3.10", "python")) {
    $exe, $arg = $c.Split(" ", 2)
    if (Get-Command $exe -ErrorAction SilentlyContinue) {
        $v = & $exe $(if ($arg) { $arg }) -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and [version]$v -ge [version]"3.10") { $pyCmd = $c; break }
    }
}
if (-not $pyCmd) { Fail "Python 3.10+ not found. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH') and reopen the terminal." }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Fail "Node.js not found. Install Node.js 20.9+ LTS from https://nodejs.org and reopen the terminal." }
$nodeV = (node --version).TrimStart("v")
if ([version]$nodeV -lt [version]"20.9.0") { Fail "Node.js $nodeV is too old; Next.js 16 needs 20.9.0 or newer." }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Fail "npm not found (it ships with Node.js). Reinstall Node.js." }

# ---- Python environment --------------------------------------------------------------------------------------
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating .venv with $pyCmd"
    $exe, $arg = $pyCmd.Split(" ", 2)
    & $exe $(if ($arg) { $arg }) -m venv .venv
    if ($LASTEXITCODE -ne 0) { Fail "Could not create the virtual environment." }
}
$Py = Join-Path $Root ".venv\Scripts\python.exe"
& $Py -m pip install --upgrade pip --quiet
& $Py -m pip install -e "backend[dev,ml]" -e "ml[dev]"
if ($LASTEXITCODE -ne 0) { Fail "pip install failed (see messages above). Check your internet connection or proxy." }

# ---- frontend ------------------------------------------------------------------------------------------------
Push-Location frontend
npm ci --no-audit --no-fund
if ($LASTEXITCODE -ne 0) { Pop-Location; Fail "npm ci failed (see messages above)." }
if ($Build) { npm run build; if ($LASTEXITCODE -ne 0) { Pop-Location; Fail "Frontend build failed." } }
Pop-Location

# ---- record versions for reproducibility ---------------------------------------------------------------------
& $Py scripts\record_versions.py reports\windows\setup_env.json | Out-Null
Write-Host "Versions recorded in reports\windows\setup_env.json"
Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Start everything with: powershell -ExecutionPolicy Bypass -File scripts\start.ps1   (or scripts\start.cmd)"
