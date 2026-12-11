# Phase 4: running the Adaption-trained model on the RTX 5050

Status: **ready, not yet executed on the GPU.** The cloud workspace and the linked shell have no GPU and cannot reach
Hugging Face. Every GPU number comes from `reports\gpu\phase4_*.json`, written by a real run.

## One-time setup (PowerShell, repo root)

```powershell
cd C:\Users\HAIL\Downloads\RecruitShield_phase1\recruitshield
.\.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python -m pip install -r requirements-inference-windows.txt
```

Gemma access:
1. Open huggingface.co/google/gemma-3-4b-pt while signed in and accept the licence.
2. Create a **read** token (Settings → Access Tokens).
3. Set it for this terminal only. It is never written to a file:

```powershell
$s = Read-Host "HF token" -AsSecureString
$env:HF_TOKEN = [System.Net.NetworkCredential]::new("", $s).Password; Remove-Variable s
```

The adapter is already extracted in `models\adaption\38df1a96\` (gitignored). To redo it from the original download, run
`tar -xf $HOME\Downloads\adaption_gemma_3_4b_pt_recruitshield_final_v2_0_38df1a96.tgz -C models\adaption\38df1a96`. The file
is zstd-compressed despite its `.tgz` name. If Windows `tar` cannot read zstd, use 7-Zip with its zstd plugin, or keep the copy that is already extracted.

## Run

```powershell
powershell -ExecutionPolicy Bypass -File scripts\phase4_run.ps1 -Limit 10   # quick pass: about 10-20 min, first download ~8.6 GB
powershell -ExecutionPolicy Bypass -File scripts\phase4_run.ps1             # all 132 frozen cases (resumes where it stopped)
```

What it does:
1. `phase4_gpu_run.py`:
   - **env:** GPU, VRAM, CUDA and library versions.
   - **load:** loads google/gemma-3-4b-pt in 4-bit NF4 and extracts the text model. It checks the architecture against the adapter's training config and stops on any mismatch. Then it attaches the LoRA and compares every adapter tensor with the file.
   - **probe:** picks the serialization by response loss on 24 *training* rows.
   - **smoke:** runs the six demo cases on both systems and records first-token time, total latency, output tokens, JSON validity, peak VRAM and a deterministic repeat.
   - **bench:** paired generation on the 132 frozen cases.
2. `phase4_e2e.py`: sends the demo cases through the real FastAPI app with the trained model configured. It compares rules-only, EMSCAD baseline, base model and trained model per case.
3. `phase4_score.py`: scores the frozen benchmark for all five systems. No model is loaded for this step.

One model copy is loaded. Base outputs come from the same weights with the adapter disabled, so the prompt, quantization,
tokenizer, serialization and greedy decoding are identical.

## Use the trained model in the app

```powershell
$env:RECRUITSHIELD_ADAPTION_CHECKPOINT = "models\adaption\38df1a96"
$env:RECRUITSHIELD_ADAPTION_BASE_MODEL = "google/gemma-3-4b-pt"
$env:RECRUITSHIELD_ADAPTION_4BIT = "1"
$env:RECRUITSHIELD_MODEL_TIMEOUT_S = "300"
powershell -ExecutionPolicy Bypass -File scripts\run-backend.ps1
```

How the trained model is used:
- It loads on the first investigation.
- It can only change the verdict through the guarded fusion policy (E1–E6 in `backend/recruitshield/assessment/model_fusion.py`).
- If it is slow, fails or returns unparseable output, the rules assessment stands and the channel says so.

## If something fails

| Symptom | Fix |
|---|---|
| `CUDA is not available to PyTorch` | Reinstall torch from the cu128 index (first setup command) |
| 401/403 downloading the base | Accept the licence on the model page, then set `HF_TOKEN` as above |
| `Adapter did not load completely` | Do not continue. The base model or transformers version differs; check `reports\gpu\phase4_load.json` |
| `Base architecture differs` | Same: the served base is not the model the adapter was trained on |
| Out of memory | Close other GPU apps; the 4-bit model needs about 3–5 GB |

## Phase 4B settings (defaults in code)

| Variable | Default | Effect |
|---|---|---|
| `RECRUITSHIELD_PROMPT_FORMAT` | `training_aligned` | Case rendered as in all 1,622 training rows. `evidence_lines` reproduces the Phase 4 prompt |
| `RECRUITSHIELD_ADAPTION_PRELOAD` | off | `1`: load the model in the background when the server starts (no cold load on the first investigation) |
| `RECRUITSHIELD_CUDA_MEM_FRACTION` | `0.92` | Caps PyTorch's allocator below physical VRAM so Windows cannot spill it into shared system RAM |
| `RECRUITSHIELD_JSON_PREFILL` | off | `1`: start every completion with `{"risk_category": "` (format constraint; only if chosen on dev) |
| `RECRUITSHIELD_LORA_DTYPE` | `float32` | `bfloat16` is an optional speed setting; not used unless measured equivalent |
| `HF_HUB_OFFLINE` | (set by the scripts) | `1`: use the cached base model, never download |

Phase 4B run: `powershell -ExecutionPolicy Bypass -File scripts\phase4b_run.ps1 -QuickDev`

Server with the trained model, preloaded:

```powershell
$env:HF_HUB_OFFLINE="1"; $env:RECRUITSHIELD_ADAPTION_CHECKPOINT="models\adaption\38df1a96"; $env:RECRUITSHIELD_ADAPTION_BASE_MODEL="google/gemma-3-4b-pt"
$env:RECRUITSHIELD_ADAPTION_4BIT="1"; $env:RECRUITSHIELD_ADAPTION_PRELOAD="1"; $env:RECRUITSHIELD_MODEL_TIMEOUT_S="300"
powershell -ExecutionPolicy Bypass -File scripts\run-backend.ps1
```
