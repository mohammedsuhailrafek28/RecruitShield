# RecruitShield Windows validation. Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\windows-validate.ps1
# Writes everything to reports\windows\ so results can be reviewed afterwards.
$ErrorActionPreference = "Continue"
Set-Location (Join-Path $PSScriptRoot "..")
$root = (Get-Location).Path
$out = Join-Path $root "reports\windows"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
Start-Transcript -Path (Join-Path $out "validate-$stamp.log") | Out-Null
$summary = [ordered]@{ started = (Get-Date).ToString("o"); steps = [ordered]@{} }
function Record($name, $ok, $detail) { $summary.steps[$name] = [ordered]@{ ok = $ok; detail = "$detail" }; Write-Host "== $name : $(if ($ok) {'OK'} else {'FAILED'}) $detail" }

# 1. Environment
$summary.os = (Get-CimInstance Win32_OperatingSystem).Caption + " " + [Environment]::OSVersion.Version
foreach ($t in @("python", "node", "npm", "git")) {
  try { $v = (& $t --version 2>&1 | Select-Object -First 1); $summary["$t"] = "$v" } catch { $summary["$t"] = "not found" }
}
Write-Host ($summary | ConvertTo-Json)

# 2. Setup
& powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
Record "setup" ($LASTEXITCODE -eq 0) "exit $LASTEXITCODE"

# 3. Quality gates (tests, lint, typecheck, production build)
& powershell -ExecutionPolicy Bypass -File scripts\check.ps1
Record "check" ($LASTEXITCODE -eq 0) "exit $LASTEXITCODE"

$py = Join-Path $root ".venv\Scripts\python.exe"

# 4. EMSCAD (Kaggle archive.zip placed by the user in the parent folder or in Downloads)
$zipCandidates = @((Join-Path (Split-Path $root -Parent) "archive.zip"), (Join-Path $env:USERPROFILE "Downloads\archive.zip"))
$zip = $zipCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ((Test-Path "data\raw\MANIFEST.json") -and (Test-Path "data\raw\fake_job_postings.csv")) {
  Record "emscad_register" $true "already registered (data\raw\MANIFEST.json; hash re-verified by run_all)"
  & $py -m recruitshield_ml.emscad.run_all
  Record "emscad_run_all" ($LASTEXITCODE -eq 0) "exit $LASTEXITCODE"
} elseif ($zip) {
  $dest = Join-Path $root "data\raw\kaggle_archive"
  Expand-Archive -Path $zip -DestinationPath $dest -Force
  Copy-Item $zip (Join-Path $root "data\raw\kaggle_archive.zip") -Force
  $csv = Get-ChildItem $dest -Recurse -Filter "fake_job_postings.csv" | Select-Object -First 1
  if ($csv) {
    & $py -m recruitshield_ml.emscad.data $csv.FullName --source-url "https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction" --license-note "CC0: Public Domain (as shown on the Kaggle dataset page, 2026-12-11); original: University of the Aegean EMSCAD"
    Record "emscad_register" ($LASTEXITCODE -eq 0) $csv.FullName
    & $py -m recruitshield_ml.emscad.run_all
    Record "emscad_run_all" ($LASTEXITCODE -eq 0) "exit $LASTEXITCODE"
  } else { Record "emscad_register" $false "fake_job_postings.csv not found inside $zip" }
} else { Record "emscad_register" $false "archive.zip not found in $($zipCandidates -join ' or ')" }

# 5. Benchmark (frozen) on this platform
& $py -m recruitshield_ml.bench.evaluate --label rules-windows
Record "recruit_bench" ($LASTEXITCODE -eq 0) "exit $LASTEXITCODE"

# 6. Launch production servers and smoke-test the API through the Next.js proxy
$env:RECRUITSHIELD_DB = Join-Path $root "data\windows-smoke.sqlite3"
$be = Start-Process -FilePath $py -ArgumentList "-m","uvicorn","recruitshield.api.main:app","--host","127.0.0.1","--port","8000" -WorkingDirectory $root -PassThru -WindowStyle Minimized -RedirectStandardOutput (Join-Path $out "backend.out.log") -RedirectStandardError (Join-Path $out "backend.err.log")
$fe = Start-Process -FilePath "cmd.exe" -ArgumentList "/c","npm run start > `"$out\frontend.out.log`" 2>&1" -WorkingDirectory (Join-Path $root "frontend") -PassThru -WindowStyle Minimized
"$($be.Id)`n$($fe.Id)" | Set-Content (Join-Path $out "server.pids")
$ready = $false
for ($i = 0; $i -lt 60; $i++) { try { Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:3000/api/health" -TimeoutSec 2 | Out-Null; $ready = $true; break } catch { Start-Sleep 1 } }
Record "servers_up" $ready "backend pid $($be.Id), frontend pid $($fe.Id)"

function Status($method, $url, $body) {
  try { $r = Invoke-WebRequest -UseBasicParsing -Method $method -Uri $url -Body $body -ContentType "application/json" -TimeoutSec 20; return [int]$r.StatusCode }
  catch { if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode } else { return -1 } }
}
if ($ready) {
  $page = Status "GET" "http://127.0.0.1:3000/" $null
  Record "ui_page_200" ($page -eq 200) "HTTP $page"
  $case = '{"recruiter_message":"Pay the refundable security deposit of Rs 2,500 to confirm. Contact hr.desk@gmail.com","company_name":"Northwind Analytica","company_domain":"northwind-analytica.example","vacancy_title":"Data Analyst"}'
  try {
    $start = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:3000/api/investigations" -Body $case -ContentType "application/json"
    Start-Sleep 2
    $inv = Invoke-RestMethod "http://127.0.0.1:3000/api/investigations/$($start.investigation_id)"
    Record "investigation_roundtrip" ($inv.status -eq "completed" -and $inv.risk.category -eq "high_risk_indicators") "$($inv.status) / $($inv.risk.category)"
  } catch { Record "investigation_roundtrip" $false $_.Exception.Message }
  $e1 = Status "POST" "http://127.0.0.1:3000/api/investigations" "{}"
  Record "error_empty_request_422" ($e1 -eq 422) "HTTP $e1"
  $e2 = Status "GET" "http://127.0.0.1:3000/api/investigations/doesnotexist" $null
  Record "error_unknown_id_404" ($e2 -eq 404) "HTTP $e2"
  $big = '{"job_text":"' + ("a" * 60000) + '"}'
  $e3 = Status "POST" "http://127.0.0.1:3000/api/investigations" $big
  Record "error_oversize_413" ($e3 -eq 413) "HTTP $e3"
  $e4 = Status "POST" "http://127.0.0.1:3000/api/investigations" "{not json"
  Record "error_malformed_json_422" ($e4 -eq 422) "HTTP $e4"
}

# 7. Live providers against public sources (needs internet)
& $py scripts\live_provider_check.py
Record "live_providers" ($LASTEXITCODE -eq 0) "see reports\live\live_provider_results.json"

$summary.finished = (Get-Date).ToString("o")
$summary | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $out "summary-$stamp.json")
Stop-Transcript | Out-Null
Write-Host ""
Write-Host "Done. Servers are still running for the browser check: http://localhost:3000"
Write-Host "Stop them later with: powershell -ExecutionPolicy Bypass -File scripts\stop-servers.ps1"
