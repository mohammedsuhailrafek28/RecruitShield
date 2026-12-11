# Health status of a running RecruitShield (read-only).
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$StateFile = Join-Path $Root "reports\windows\servers.json"
if (-not (Test-Path $StateFile)) { Write-Host "Not running (no reports\windows\servers.json)."; exit 1 }
$s = Get-Content $StateFile -Raw | ConvertFrom-Json
foreach ($p in $s.processes) {
    $proc = Get-Process -Id $p.pid -ErrorAction SilentlyContinue
    $ok = $proc -and ($proc.StartTime.Ticks -eq [int64]$p.start_ticks)
    Write-Host ("{0,-9} PID {1,-6} {2}" -f $p.role, $p.pid, $(if ($ok) { "running" } else { "NOT running" }))
}
foreach ($u in @("$($s.backend_url)/api/health", "$($s.backend_url)/api/models/status", $s.frontend_url)) {
    try { $r = Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 5; Write-Host "$u -> $($r.StatusCode)" }
    catch { Write-Host "$u -> unreachable" -ForegroundColor Red }
}
