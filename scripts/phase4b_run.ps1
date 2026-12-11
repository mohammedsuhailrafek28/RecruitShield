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
  # PYTHONPATH: the scorer imports the backend package, which may not be pip-installed in .venv (Phase 4B failure: No module named 'recruitshield')
  $env:PYTHONPATH = "$PWD\backend;$PWD\ml"
  & $Py -m recruitshield_ml.model_eval.phase4_score --raw-dir reports\model_eval\raw_phase4b --out-dir reports\model_eval\phase4b\frozen_subset
  if ($LASTEXITCODE -ne 0) { throw "scoring failed" }
}
# The demo uses the configuration chosen on DEV (pre-registered rule), never one chosen from frozen results
$choice = & $Py -c "import json,pathlib;p=pathlib.Path('reports/model_eval/phase4b/dev_summary.json');import sys;sys.path[:0]=['scripts'];from phase4b_gpu_run import choose_from_dev;f,pre,sch,_=choose_from_dev();print(f,int(pre),int(sch))"
$f, $pre, $sch = $choice.Split(" ")
$env:RECRUITSHIELD_PROMPT_FORMAT = $f; $env:RECRUITSHIELD_JSON_PREFILL = $pre; $env:RECRUITSHIELD_DECODING = $(if ($sch -eq "1") { "schema" } else { "free" })
Write-Host "Demo configuration (from dev): prompt=$f prefill=$pre decoding=$env:RECRUITSHIELD_DECODING"
& $Py scripts\phase4_e2e.py; if ($LASTEXITCODE -ne 0) { throw "e2e failed" }
Write-Host "Done: reports\gpu\phase4b_*.json, reports\model_eval\phase4b\, reports\demo\phase4b\" -ForegroundColor Green
