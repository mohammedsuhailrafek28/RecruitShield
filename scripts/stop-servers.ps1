Set-Location (Join-Path $PSScriptRoot "..")
$f = "reports\windows\server.pids"
if (Test-Path $f) { Get-Content $f | ForEach-Object { if ($_) { taskkill /PID $_ /T /F 2>$null | Out-Null } }; Remove-Item $f }
Write-Host "Stopped."
