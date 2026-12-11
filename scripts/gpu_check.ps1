# RecruitShield GPU readiness check for the RTX 5050 (Windows). Read-only unless -LoadModel is given.
#   powershell -ExecutionPolicy Bypass -File scripts\gpu_check.ps1                       # driver, CUDA, PyTorch, libraries, model identity
#   powershell -ExecutionPolicy Bypass -File scripts\gpu_check.ps1 -LoadModel             # + downloads ~8.6 GB and runs one 4-bit generation
#   powershell -ExecutionPolicy Bypass -File scripts\gpu_check.ps1 -LoadModel -Adapter C:\path\to\adapter
# Results: reports\gpu\*.json. Nothing here claims success unless the step actually ran and passed.
param([switch]$LoadModel, [string]$Adapter = "", [string]$BaseModel = "google/gemma-3-4b-pt")
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root
$Py = Join-Path $Root ".venv\Scripts\python.exe"
New-Item -ItemType Directory -Force -Path "reports\gpu" | Out-Null

Write-Host "== 1. NVIDIA driver and GPU" -ForegroundColor Cyan
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used,compute_cap --format=csv | Tee-Object "reports\gpu\nvidia_smi.csv"
    nvidia-smi | Select-String "CUDA Version" | Tee-Object -Append "reports\gpu\nvidia_smi.csv"
} else { Write-Host "nvidia-smi not found: install the latest NVIDIA Game Ready/Studio driver for the RTX 5050." -ForegroundColor Red }

Write-Host "== 2. PyTorch / Transformers / PEFT / bitsandbytes" -ForegroundColor Cyan
if (-not (Test-Path $Py)) { Write-Host "Run scripts\setup.ps1 first." -ForegroundColor Red; exit 1 }
& $Py -c "import torch" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "PyTorch not installed. Install the CUDA 12.8 build, then the inference stack:" -ForegroundColor Yellow
    Write-Host "  .\.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cu128"
    Write-Host "  .\.venv\Scripts\python -m pip install -r requirements-inference-windows.txt"
    exit 1
}
& $Py scripts\gpu_env_check.py

Write-Host "== 3. Base model identity (metadata + config.json only, no weights)" -ForegroundColor Cyan
if (-not $env:HF_TOKEN) { Write-Host "HF_TOKEN not set: accept the Gemma licence on huggingface.co/$BaseModel, create a read token, then: `$env:HF_TOKEN='hf_...'" -ForegroundColor Yellow }
& $Py scripts\model_identity_check.py --repo $BaseModel --check-access

if ($LoadModel) {
    Write-Host "== 4. Quantized load + one generation (downloads the weights on first run)" -ForegroundColor Cyan
    $args4 = @("scripts\gpu_env_check.py", "--load", $BaseModel, "--4bit")
    if ($Adapter) {
        & $Py scripts\verify_checkpoint.py $Adapter
        if ($LASTEXITCODE -ne 0) { Write-Host "Adapter does not match the recorded recipe; not loading it." -ForegroundColor Red; exit 1 }
        $args4 += @("--adapter", $Adapter)
    }
    & $Py @args4
}
Write-Host "Done. Results in reports\gpu\. Share env_check.json and model_identity.json to confirm GPU status."
