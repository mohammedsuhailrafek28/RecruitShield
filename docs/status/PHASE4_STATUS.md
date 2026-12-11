# Phase 4: trained-model integration (branch `feat/trained-model-integration`)

## Done and verified

| Item | Result |
|---|---|
| Artifacts located | `adaption_gemma_3_4b_pt_recruitshield_final_v2_0_38df1a96.tgz` (225,351,451 B, sha256 `cadca82a…`) and `win-rates.png` (75,023 B, `00abc0f8…`) in Downloads, both left unchanged |
| Format | zstd tar (not gzip) holding a PEFT LoRA adapter: adapter_config, adapter_model.safetensors (238 MB, F32), tokenizer, chat template, config.json, trainer_state, README stub |
| Safe extraction | Member list checked first (relative paths, no links), then extracted to `models/adaption/38df1a96/` (gitignored), with per-file SHA256SUMS |
| Adapter | r 32, alpha 64, dropout 0.05; 7 projection modules × 34 layers. Shapes confirm rank 32. All 476 tensors are finite, and every lora_B is non-zero (trained) |
| Base model | Adapter names `togethercomputer/gemma-3-4b-pt` (HF 401, not public). The export's config.json is text-only Gemma3ForCausalLM, so it is served on `google/gemma-3-4b-pt` (PT, not IT), with an architecture check at load |
| Compatibility bug found and fixed | In transformers 5.x the Hub model is multimodal (`model.language_model.layers`). Loading the adapter there attaches **0 of the LoRA tensors and only warns**. `text_only_gemma3()` serves the text model and `verify_adapter_loaded()` checks every tensor. Tested on a tiny random Gemma 3: exact logits, full attachment, and the disabled adapter equals the base model |
| Serialization | The exported chat template is Llama-2 `[INST]` style, and the SDK says raw datasets train in `chat` format. The GPU run confirms it with a training-row loss probe before any benchmark generation |
| Hyperparameter discrepancy | The artifact used 4 epochs, peak LR 1e-4 and r32/α64, against the r16/1-epoch/5e-5 recorded at launch. AutoScientist exports its best iteration (SDK docs). Recorded in the provenance manifest; the launch record is annotated |
| Integration | Backend serves the trained model through the existing guarded fusion (E1–E6). Base model available as `base_view()` on the same weights. API unchanged; `/api/models/status` now describes the real adapter |
| Evaluation tooling | `phase4_gpu_run.py` (generation + timings), `phase4_score.py` (5 systems on the frozen 132 cases, model-free), `phase4_e2e.py` (API end to end). All tested on CPU with a tiny model; the scorer reproduces the known rules 111/132, rules unseen 0/20 and EMSCAD 1/20 |
| Tests | backend 167 passed / 4 skipped (heavy tests skip without torch; 7/7 pass with transformers 5.27 + peft 0.22), ML 79 passed, ruff and mypy clean |

## Not done (blocked on the RTX 5050)

- Any real Gemma generation: base, trained, latency, VRAM, JSON validity, repeatability.
- RECRUIT-BENCH model results and the hybrid system with the trained model.
- End-to-end demo with real inference.

The cause: this workspace and the linked shell have no GPU and cannot reach Hugging Face, and computer use cannot type into
terminals. Commands: `docs/deployment/PHASE4_GPU.md`. After the run, `reports/model_eval/phase4/comparison.md` holds the
measured tables.

## Release verdict

**NOT READY.** The trained model has not produced a single real output yet. `v0.3.0` (rules + baseline, trained channel
shown as not available) remains the release. Once the GPU run passes, decide on `v0.4.0` from the measured comparison.
