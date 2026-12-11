# Stop only the processes scripts\start.ps1 launched.
#   powershell -ExecutionPolicy Bypass -File scripts\stop.ps1      (or double-click scripts\stop.cmd)
# A process is stopped only if BOTH its PID and its recorded start time match reports\windows\servers.json, so a PID
# that Windows has reused for an unrelated program is never touched. The process tree (cmd -> npm -> node) is stopped with it.
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$StateFile = Join-Path $Root "reports\windows\servers.json"
$Legacy = Join-Path $Root "reports\windows\server.pids"
if (-not (Test-Path $StateFile)) {
    if (Test-Path $Legacy) { Write-Host "Found an old server.pids file without start times; not killing PIDs that cannot be verified. Delete it after checking Task Manager." -ForegroundColor Yellow }
    Write-Host "Nothing to stop: $StateFile not found."
    exit 0
}
$state = Get-Content $StateFile -Raw | ConvertFrom-Json
$remaining = @()
foreach ($p in $state.processes) {
    $proc = Get-Process -Id $p.pid -ErrorAction SilentlyContinue
    if (-not $proc) { Write-Host "$($p.role): PID $($p.pid) already exited."; continue }
    if ($proc.StartTime.Ticks -ne [int64]$p.start_ticks) {
        Write-Host "$($p.role): PID $($p.pid) now belongs to another program ($($proc.ProcessName)); NOT stopping it." -ForegroundColor Yellow
        continue
    }
    taskkill /PID $p.pid /T /F | Out-Null
    Start-Sleep -Milliseconds 500
    if (Get-Process -Id $p.pid -ErrorAction SilentlyContinue) { Write-Host "$($p.role): PID $($p.pid) did not stop." -ForegroundColor Red; $remaining += $p }
    else { Write-Host "$($p.role): stopped (PID $($p.pid))." -ForegroundColor Green }
}
if ($remaining.Count -eq 0) { Remove-Item $StateFile -ErrorAction SilentlyContinue; Write-Host "RecruitShield stopped." }
else { Write-Host "Some processes are still running; servers.json kept for another attempt." -ForegroundColor Red; exit 1 }
