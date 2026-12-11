# Phase 4: real GPU inference, benchmark generation and end-to-end demo (RTX 5050). Run from the repo root in PowerShell.
#   powershell -ExecutionPolicy Bypass -File scripts\phase4_run.ps1              # full run (~1-2 h)
#   powershell -ExecutionPolicy Bypass -File scripts\phase4_run.ps1 -Limit 10    # quick first pass
# Needs: HF_TOKEN set in THIS terminal (Gemma licence accepted), the adapter extracted in models\adaption\38df1a96.
param([int]$Limit = 0)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path "models\adaption\38df1a96\adapter_model.safetensors")) { throw "Adapter missing: extract the AutoScientist export into models\adaption\38df1a96 (docs\deployment\PHASE4_GPU.md)." }
if (-not $env:HF_TOKEN) { Write-Host "HF_TOKEN is not set: the first run must download google/gemma-3-4b-pt (gated)." -ForegroundColor Yellow }
$args1 = @("scripts\phase4_gpu_run.py", "all"); if ($Limit -gt 0) { $args1 += @("--limit", "$Limit") }
& $Py @args1; if ($LASTEXITCODE -ne 0) { throw "phase4_gpu_run failed; see the message above and reports\gpu\." }
& $Py scripts\phase4_e2e.py; if ($LASTEXITCODE -ne 0) { throw "phase4_e2e failed." }
$env:PYTHONPATH = "$Root\backend;$Root\ml"; & $Py -m recruitshield_ml.model_eval.phase4_score
Write-Host "Done. Results: reports\gpu\, reports\model_eval\, reports\demo\phase4\ (no secrets written)." -ForegroundColor Green
