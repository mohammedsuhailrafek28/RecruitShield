# Local inference on the RTX 5050 (8 GB): preparation

Status: **prepared, not executed.** No GPU inference has been run. Nothing below claims that it works on this machine
until `reports/gpu/env_check.json` exists from a real run.

## What has to be true

| Requirement | Source | Notes |
|---|---|---|
| PyTorch with sm_120 (Blackwell) kernels | PyTorch forums: Blackwell support from 2.7 in CUDA 12.8 builds, Linux and Windows | Install from the cu128 (or newer) index; the CPU wheel from plain `pip install torch` will not use the GPU |
| transformers ≥ 4.50 | Gemma 3 4B PT model card | Gemma 3 4B is multimodal; it loads as `Gemma3ForConditionalGeneration` |
| peft | adapter is a LoRA archive (`adapter_config.json`, `adapter_model.safetensors`) per Adaption docs | Apply to the same model class used for training. Adaption does not document which class; check `target_modules` / module paths in `adapter_config.json` |
| bitsandbytes for 4-bit | release notes list RTX 50 Blackwell build support; one user report of 0.49.1 + PyTorch cu128 on sm_120 | 4B parameters in BF16 is about 8 GB of weights alone, so it will not fit in 8 GB with activations. NF4 4-bit (about 3 GB) is the plan; 8-bit is the fallback |
| Gemma access | Hugging Face page is gated; licence "gemma" (ai.google.dev/gemma/terms) | Accept the terms on the model page while signed in, then set `HF_TOKEN` in the environment. Never commit the token |
| Same inference settings for base and adapter | `backend/recruitshield/adaption/contract.py` | rs-contract-1.1 prompt via `render()`, greedy, `max_new_tokens` 384. The PT model has no chat template; the contract prompt is plain text |

## Steps (Windows, from the repo root, after `scripts\setup.ps1`)

```powershell
.\.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python -m pip install -r requirements-inference-windows.txt
$env:HF_TOKEN = "<your token>"      # after accepting the Gemma terms on huggingface.co/google/gemma-3-4b-pt
.\.venv\Scripts\python scripts\gpu_env_check.py                                   # versions, sm_120, VRAM only
.\.venv\Scripts\python scripts\gpu_env_check.py --load google/gemma-3-4b-pt --4bit # one contract prompt on the base model
```

The second command downloads about 8 GB. To use an adapter inside RecruitShield, set `RECRUITSHIELD_ADAPTION_CHECKPOINT`
(the downloaded archive or folder), `RECRUITSHIELD_ADAPTION_BASE_MODEL` and `RECRUITSHIELD_ADAPTION_4BIT=1`, as described in
`docs/adaption/INTEGRATION.md`. The unadapted base model is evaluated through the same `LocalPeftAdvisor` with no checkpoint.

## Known risks

- 4-bit quantisation changes outputs slightly. Compare the base model and the adapter under the same quantisation, never one quantised and one not.
- If `adapter_config.json` targets modules inside the vision tower, the adapter only loads onto `Gemma3ForConditionalGeneration`, not a text-only class.
- `generate()` applies the tokenizer's chat template when the tokenizer has one. Adaption does not document whether training
  wrapped prompts in a chat template. Check the run's metadata or tokenizer files in the adapter archive before comparing results.
- If the platform trains on "Gemma 3 4B Instruct" rather than PT, the base model downloaded here must change to match.

## Phase 3A update: verification order and status

**Execution status: nothing on this page has been run on the RTX 5050.** My Linux workspace has no GPU, and computer use
cannot type into Windows terminals. `reports\gpu\*.json` written by the scripts below is the only evidence that counts.

Order (each step reads before it downloads):
1. `scripts\gpu_check.ps1`: runs `nvidia-smi` (driver, CUDA version, VRAM, compute capability 12.0 expected), PyTorch and library versions with sm_120 kernel presence, then `model_identity_check.py` (metadata and `config.json` only: a few KB, **no weights**).
2. Confirm the base model **before** any large download. Read the exported adapter's `adapter_config.json` with `scripts\verify_checkpoint.py`; its `base_model_name_or_path` decides which checkpoint is served. Until an adapter exists, the AutoScientist UI recipe says `google/gemma-3-4b-pt`.
3. `scripts\gpu_check.ps1 -LoadModel` (downloads about 8.6 GB once; 4-bit NF4 load, one generation, records peak VRAM, JSON parse and contract validity), then `-LoadModel -Adapter <dir>` once a checkpoint exists.

| Checkpoint | Revision (Hugging Face API, stored copy 2026-10-01) | Gated | Architecture | Chat template |
|---|---|---|---|---|
| `google/gemma-3-4b-pt` (pretrained base) | `cc012e0a6d0787b4adcc0fa2c4da74402494554d` | manual approval | `Gemma3ForConditionalGeneration` (multimodal) | **none** |
| `google/gemma-3-4b-it` (instruction-tuned) | `093f9f388b31de276ce2de164bdc2081324b9767` | manual approval | `Gemma3ForConditionalGeneration` | `chat_template.json` |

PT and IT are different models. Serving an adapter on the other one is a silent error. `model_identity_check.py` and `verify_checkpoint.py` both report the difference, and `generate()` applies a chat template only if the tokenizer has one.

**Memory estimate (not measured):** about 4.3B parameters including the vision tower, so 4-bit weights are about 2.6–3.2 GB. With activations and KV cache for a roughly 1.5k-token prompt and 384 new tokens, expect about 4–5 GB on an 8 GB card. bf16 (about 8.6 GB of weights) will **not** fit. The real number is `vram_peak_gib` in `reports\gpu\env_check.json`.

**Timeouts and failures in the app:**
- `RECRUITSHIELD_MODEL_TIMEOUT_S` (default 120 s): on timeout, the trained channel shows "timed out" and the rules assessment stands.
- Unparseable output: the channel shows "not available".
- Contract deviations: shown as warnings.

All three behaviours are tested in `backend/tests/test_phase3a_reliability.py`.
