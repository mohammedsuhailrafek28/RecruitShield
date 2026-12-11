# Phase 3A — Operational Readiness & KNIGHTFALL

Date: 2026-12-11. No credits spent, no training launched, frozen benchmarks unchanged, teammate's frontend untouched
(`git diff stable-fallback-v0.2 -- frontend benchmark` is empty), nothing pushed, no GPU inference run.

## Release checkpoints

| Tag | Commit | What it is |
|---|---|---|
| `stable-fallback-v0.2` | `78baa23` | Known-good app before Phase 3A. **Rollback verified** in a separate worktree: backend 150 tests, npm ci, lint, typecheck, production build, live run through the frontend proxy, frontend gate F2–F8 PASS |
| `v0.3.0` | the Phase 3A commit | Submission candidate (this phase) |

Details: `docs/release/RELEASE.md` (versions, environment, API contract, hashes, startup, limitations) and `docs/release/ROLLBACK.md`.

## What changed in the application

**Model channels are named truthfully.** The model output channel was hard-coded as `adaption_trained` for any non-mock
advisor. It now carries the advisor's own name. `base_unadapted` is marked "NOT Adaption-trained", and `adaption_trained`
points to checkpoint verification. In the running app only a configured checkpoint creates an advisor, so the old label
was correct there. The fix closes the evaluation path and makes the rule testable.

**Inference timeout.** `RECRUITSHIELD_MODEL_TIMEOUT_S`, default 120 s, with a single-worker model pool. On timeout the
rules assessment stands and the channel says "timed out".

**Contract validation of model output.** Deviations from `rs-contract-1.1` are shown as channel warnings; unparseable
output still means "not available".

The frontend and the benchmarks are unchanged.

## Frontend contingency

- The stable frontend already renders every required item: input, risk, the four identity dimensions, evidence, contradictions, source dependencies (observations → origins), salary, uncertainty and abstention, model status with mock labelling, and a fictional sample.
- Gates: `scripts/frontend_gate.py` (F1–F8) plus the manual checklist in `docs/frontend/INTEGRATION.md`. The stable frontend passes F2–F8.
- API contract: `contracts/openapi_v1.json` (drift test) and `contracts/frontend_fields_v1.json`. `scripts/api_contract.py check` passes against a live backend, and through the frontend proxy inside the gate.
- Integration happens on its own branch with resolution limited to `frontend/`; rollback is in `ROLLBACK.md` §B.

## Demonstration cases (fictional; `demo/cases/`, separate from RECRUIT-BENCH)

| Case | Real pipeline result (offline) | Expected |
|---|---|---|
| 01 genuine company, impersonating recruiter | review_required (recruiter contradicted, company and vacancy weakly supported) | match |
| 02 three copied listings | insufficient_evidence (vacancy: 3 observations → 1 origin) | match |
| 03 fee before interview | high_risk_indicators (advance_fee_request, urgency) | match |
| 04 legitimate but unusual (high pay, fast, messaging app) | no_major_indicators_observed (salary above range, context only) | match |
| 05 single vague message | insufficient_evidence | match |
| 06 model-contribution case | insufficient_evidence: the rules miss "starter kit… adjusted in first salary" | **pending trained model** |

The engine was not changed to fit these cases. Results are in `reports/demo/demo_results.json` (`python demo/run_demo.py`).

## Enhancement ingestion readiness

The pipeline is ready: `python -m recruitshield_ml.scenarios.build_final <export>`, documented in
`docs/ops/ENHANCEMENT_INGESTION_RUNBOOK.md`. It covers:
- matching by `row_ref`, cross-verified against the original text or entity anchors; no ordering assumptions;
- rejection of ambiguous matches, ignored completions, and leakage and metadata-injection checks;
- decisive, non-decisive and anchor fact preservation;
- all 240 pairs preserved, failed rows kept as originals, and the complete audit re-run.

Verified with test fixtures only, never presented as Adaption output:

| Check | Result |
|---|---|
| Meaning-preserving run | 1,060 of 1,120 accepted, all gates pass |
| Lossy run | 941 accepted, every fact-losing row rejected, no row lost |
| False alarms on unmodified text | 0 in 1,600 |
| Decisive-sentence deletions caught | 3,983 / 3,993 |
| Non-decisive-fact deletions caught | 2,657 / 2,657 |
| Injected facts caught | 518 / 518 |

Known gap: neutral filler sentences aren't enforced.

## GPU and Windows verification status

| Item | Status |
|---|---|
| RTX 5050 presence, VRAM, driver, CUDA | **not verified**: no GPU in my workspace; `scripts\gpu_check.ps1` prepared |
| PyTorch sm_120, transformers, PEFT, bitsandbytes | **not verified**: install commands and check prepared |
| Base model identity | Hugging Face metadata recorded (PT `cc012e0a…`, no chat template; IT `093f9f38…`, has one; both gated, `Gemma3ForConditionalGeneration`); live check prepared in `model_identity_check.py` (no weights) |
| Quantized inference, adapter loading, memory, JSON validity | **not executed**: `gpu_check.ps1 -LoadModel [-Adapter]` records peak VRAM, parse and contract result |
| Timeout and failure handling | **verified by tests** (CPU, fake advisors) |
| Windows setup, start, stop, status scripts | written; **not executed on Windows**. Installing PowerShell in my workspace to parse-check them was declined by the permission system, so they are reviewed by reading only |
| Linux equivalent | backend and production frontend launched, health-checked and stopped by PID in my workspace (rollback test and frontend gate) |

## Contingency readiness (summary; full matrix in `docs/ops/KNIGHTFALL.md`)

| Scenario | Ready? |
|---|---|
| Frontend integration failure | yes |
| Adaption enhancement failure | yes |
| Training delay or failure | partly (no quote yet, no run) |
| GPU incompatibility | partly (nothing executed) |
| Model export or serving failure | yes |
| External API failure | yes for the demo |
| Git conflicts | yes |
| Deadline pressure | yes |

## Tests

- Backend: **163 passed** (13 new: reliability 4, API contract 9).
- ML: **67 passed** (4 new ingestion tests; 1 earlier fixture corrected to keep the salary fact).
- ruff and mypy clean; frontend lint and typecheck clean.

## Remaining blockers

1. **Enhanced export:** run `build_final` when it arrives, then manually review 12 rows per category.
2. **Training quote and launch:** AutoScientist quote, confirmation of the exact model id (PT vs Instruct), and explicit authorisation to launch.
3. **Your Windows machine:** run `scripts\setup.cmd`, `scripts\start.cmd`, `scripts\stop.cmd` and `scripts\gpu_check.ps1`; share `reports\windows\` and `reports\gpu\`.
4. **Teammate frontend:** run `scripts/frontend_gate.py` on their branch, plus the manual checklist.
5. **Deadline:** fill in T in `docs/ops/KNIGHTFALL.md`.
