# KNIGHTFALL contingency protocol

Two rules hold in every scenario:
1. **A rule-based, mock or unadapted model is never represented as an Adaption-trained model.** The API names every model channel by what produced it (`rules`, `baseline_ml`, `adaption_mock_offline`, `base_unadapted`, `adaption_trained`). `adaption_trained` appears as available only when a loaded checkpoint actually produced the output (test: `test_unadapted_base_model_is_never_labelled_adaption_trained`).
2. **The hackathon's mandatory model-training requirement stands.** Every fallback below keeps a path to a real AutoScientist-trained model. Where none exists in time, the submission says plainly that training is pending or failed; it never substitutes another model under that name.

Times are relative to the submission deadline (T). Fill in the real deadline: **T = ____**.

## Readiness matrix

| Scenario | Trigger / detection | Recovery procedure | Owner | Ready? |
|---|---|---|---|---|
| **1. Frontend integration failure** | `scripts/frontend_gate.py` fails any gate F1–F8, or the manual checklist fails, or there is no passing branch by **T−12 h** | Ship `v0.3.0` with the stable frontend (passes F2–F8). Keep the teammate's work on its branch for after the deadline. `docs/release/ROLLBACK.md` §B | frontend lead + Hail | **Yes** (gate run on the stable frontend: PASS) |
| **2. Adaption enhancement failure** | The job errors, the export never arrives by **T−24 h**, or `build_final` exits 1 / accepts very few rows | Train on `dataset_v2_train_with_legacy.jsonl` (1,622 rows, all Phase 2D gates passed). Report the enhancement as attempted and what failed. Do not spend more credits without approval | Hail | **Yes** (pipeline and dry runs verified; fallback file exists) |
| **3. Training delay or failure** | AutoScientist run not started by **T−36 h**, failed, or not finished by **T−8 h** | (a) Relaunch once with the same recipe, if a quote within budget is approved. (b) If still not available: demo with rules + EMSCAD baseline channels, the trained-model channel shown as **"pending, not available"**, and the submission documents the dataset, recipe and run id. No substitute model is labelled as trained | Hail (credit approval) | **Partly**: recipe recorded; no run started; quote not yet obtained |
| **4. GPU incompatibility** | `scripts\gpu_check.ps1` shows no sm_120 kernels, a bitsandbytes failure, or out-of-memory | In order: (a) install the PyTorch cu128 or newer wheel; (b) 8-bit instead of 4-bit; (c) bf16 with `device_map="auto"` and CPU offload (slow but correct); (d) CPU-only inference for the 6 demo cases with a long timeout (`RECRUITSHIELD_MODEL_TIMEOUT_S=900`). Always report which path actually ran | Hail | **Partly**: scripts ready, nothing executed on the GPU |
| **5. Model export or serving failure** | `verify_checkpoint.py` mismatch, adapter does not load, outputs unparseable, or generation exceeds the timeout | The app keeps working: unparseable output → channel "not available"; timeout → the rules assessment stands (tested). Re-download the checkpoint; check the base model id and revision (`model_identity_check.py`); retry on CPU. Report evaluation results only for runs that actually completed | Hail | **Yes** (timeout, parse and contract handling tested) |
| **6. External API failure** | Adaption API or Hugging Face unreachable; live providers failing | The demo needs no network (`live_providers: false`). Adaption artifacts already downloaded are hashed. HF model files are cached after the first load: do the first load by **T−24 h** | Hail | **Yes** for the demo; HF cache not yet populated |
| **7. Git merge conflicts** | Conflicts while integrating the frontend or other branches | Integrate on `integrate-frontend` only (`docs/frontend/INTEGRATION.md`). Resolve inside `frontend/` only; everything else stays as on `v0.3.0`. Never force-push or `reset --hard` shared branches. If unresolved by **T−6 h** → scenario 1 | Hail | **Yes** |
| **8. Deadline pressure** | Any of the above still open at **T−6 h** | Freeze: no new features. Submit `v0.3.0` (or `v0.3.1-integrated` if it passed). Record the demo from `docs/submission/DEMO_RECORDING_OUTLINE.md`. Every pending item is labelled pending in the submission | everyone | **Yes** |

## Decision log

Record every KNIGHTFALL activation here: time, scenario, decision, who approved.

| Time | Scenario | Decision | Approved by |
|---|---|---|---|
| | | | |
