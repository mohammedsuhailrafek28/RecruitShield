# Stop only the processes scripts\start-release.ps1 launched (never the original start.ps1 servers or anything else).
#   powershell -ExecutionPolicy Bypass -File scripts\stop-release.ps1   (or double-click scripts\stop-release.cmd)
# A process is stopped only if BOTH its PID and its recorded start time match reports\windows\release-servers.json, so a PID
# that Windows has reused for an unrelated program is never touched. The process tree (cmd -> npm -> node) is stopped with it.
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$StateFile = Join-Path $Root "reports\windows\release-servers.json"
if (-not (Test-Path $StateFile)) {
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
if ($remaining.Count -eq 0) { Remove-Item $StateFile -ErrorAction SilentlyContinue; Write-Host "RecruitShield release servers stopped." }
else { Write-Host "Some processes are still running; release-servers.json kept for another attempt." -ForegroundColor Red; exit 1 }
