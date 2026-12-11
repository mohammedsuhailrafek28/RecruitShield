# KNIGHTFALL contingency protocol

Two rules hold in every scenario:
1. **A rule-based, mock or unadapted model is never represented as an Adaption-trained model.** The API names every model channel by what produced it (`rules`, `baseline_ml`, `adaption_mock_offline`, `base_unadapted`, `adaption_trained`). `adaption_trained` appears as available only when a loaded checkpoint actually produced the output (test: `test_unadapted_base_model_is_never_labelled_adaption_trained`).
2. **The hackathon's mandatory model-training requirement stands.** Every fallback below keeps a path to a real AutoScientist-trained model. Where none exists in time, the submission says plainly that training is pending or failed; it never substitutes another model under that name.

Times are relative to the submission deadline (T). Fill in the real deadline: **T = ____**.

## Contingencies A–H (ENDGAME update, 2026-12-12; tested where marked)

Automated check: `python scripts/knightfall_check.py`, which writes `reports/knightfall/check.json`. Last run: **PASS** for
B, C, D, E, F and H. Frontend gate: `python scripts/frontend_gate.py frontend --skip-install`. Last run: **PASS** for F2–F8
on the stable frontend against the latest backend.

| | Scenario | Detection | Recovery (exact) | Tested? |
|---|---|---|---|---|
| **A** | Teammate frontend incomplete | Frontend gate fails on her branch, or not ready by T−12 h | Keep the stable `frontend/` (passes the gate against the latest backend). Integrate her work only on a separate `integrate-frontend` branch, never on hers. `git worktree add ../rs-integrate feat/trained-model-integration` then copy or merge inside the worktree; rollback is `git worktree remove ../rs-integrate` | **Yes**: gate PASS (stable frontend + current backend) |
| **B** | Trained model fails to load | Adapter or base load error, CUDA error, `adapter_check.ok=false` | Nothing to do at runtime: the investigation completes on rules + baseline, and the trained channel shows `available: false`, no label, error text without file paths. To recover, check `reports\gpu\phase4_load.json`, then rerun `scripts\phase4b_gpu_run.py profile` | **Yes**: check B (broken checkpoint) |
| **C** | GPU unavailable | `torch.cuda.is_available()` false, or driver failure | Start the server **without** `RECRUITSHIELD_ADAPTION_CHECKPOINT`. This is rules-only mode; `/api/models/status` says the trained model is not configured. Show recorded GPU results (`reports/gpu/`, `reports/demo/phase4/`) only as **historical recorded evidence**, never as live output. CPU inference of a 4B model is possible but slow (estimate, not measured: bf16 weights alone are ~8.6 GB of RAM, minutes per case); not recommended for a live demo | **Yes**: check C |
| **D** | Inference too slow for the demo | More than ~60 s per case | Preload (`RECRUITSHIELD_ADAPTION_PRELOAD=1`) so there is no cold load. Use **demo case 06** (172-word prompt; recorded result: rules `insufficient_evidence` → hybrid `high_risk_indicators` on a grounded quote). Start it before speaking so it runs while you explain. Keep the recorded run on screen as backup, labelled recorded | **Yes**: check D (case ready and short) |
| **E** | Internet unavailable | No network at the venue | Default `live_providers: false` needs no network. With live lookups requested and failing, every demo verdict is identical to offline mode, and providers show `unavailable` or `access_restricted`. The base model is cached (`HF_HUB_OFFLINE=1`) | **Yes**: check E (all network calls fail, all 6 verdicts unchanged). A real defect was found and fixed here (DNS) |
| **F** | Git merge conflict | Conflicts integrating any branch | Never `reset --hard`, `push --force` or rebase shared branches. Integrate in a separate worktree (A). Release states are tags: `stable-fallback-v0.2` (78baa23), `v0.3.0` (b93e404), `dataset-final-049031fb` (390fbff). Rollback: `git switch --detach v0.3.0` | **Yes**: check F (tags exist, refs recorded) |
| **G** | Deadline pressure | Anything still open at T−6 h | Freeze. Submit the `docs/submission/ARTIFACT_CHECKLIST.md` package: application (`scripts\start.cmd`), trained-model integration (this branch), measured results only, architecture (`SUBMISSION_DRAFT.md`), demo (`DEMO_RECORDING_OUTLINE.md`), limitations, repository, reproduction. Everything unmeasured stays labelled pending | Documented |
| **H** | Session or machine interruption | Laptop sleeps, session lost | All work is committed in small checkpoints. GPU scripts are **resumable** (finished cases are skipped on rerun). `docs/status/RECOVERY_MANIFEST.md` lists what finished and the exact resume commands | **Yes**: check H; resumability built into `phase4_gpu_run.py` and `phase4b_gpu_run.py` |

## Original readiness matrix (Phase 3A; kept for history)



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
| 2026-12-12 | B, C, E | Automated checks added and passing; DNS blind-resolver defect fixed (E) | autonomous session (ENDGAME), for owner review |
| | | | |
