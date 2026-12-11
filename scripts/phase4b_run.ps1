# Phase 4B on the RTX 5050: latency profile -> dev prompt comparison -> frozen subset (unseen, hard negatives, missing evidence)
# -> end-to-end demo with a persistent model -> scoring. Resumable; reruns skip finished cases.
#   powershell -ExecutionPolicy Bypass -File scripts\phase4b_run.ps1            # dev on all 27 dev cases
#   powershell -ExecutionPolicy Bypass -File scripts\phase4b_run.ps1 -QuickDev  # dev on unseen + hard negatives only (12 cases)
param([switch]$QuickDev, [switch]$SkipFrozen)
$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Py = ".\.venv\Scripts\python.exe"
$env:HF_HUB_OFFLINE = "1"   # base model is already cached: never download again
$dev = @("scripts\phase4b_gpu_run.py", "all"); if ($QuickDev) { $dev += @("--dev-categories", "unseen_mechanism,hard_negative") }
& $Py @dev; if ($LASTEXITCODE -ne 0) { throw "profile/dev failed" }
if (-not $SkipFrozen) {
  & $Py scripts\phase4b_gpu_run.py frozen --format auto --categories unseen_mechanism,hard_negative,missing_evidence
  if ($LASTEXITCODE -ne 0) { throw "frozen subset failed" }
  Push-Location ml; & ..\.venv\Scripts\python.exe -m recruitshield_ml.model_eval.phase4_score --raw-dir ..\reports\model_eval\raw_phase4b --out-dir ..\reports\model_eval\phase4b\frozen_subset; Pop-Location
}
& $Py scripts\phase4_e2e.py; if ($LASTEXITCODE -ne 0) { throw "e2e failed" }
Write-Host "Done: reports\gpu\phase4b_*.json, reports\model_eval\phase4b\, reports\demo\phase4b\" -ForegroundColor Green
