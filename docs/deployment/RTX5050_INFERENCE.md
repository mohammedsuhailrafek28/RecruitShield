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
