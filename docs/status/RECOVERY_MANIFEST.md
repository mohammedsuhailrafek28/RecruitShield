# Recovery manifest

Branch `feat/trained-model-integration`. Updated 2026-12-12 (ENDGAME session). If anything is interrupted, start here.

## Completed and verified

| Item | Evidence |
|---|---|
| Adaption training done; adapter verified (476/476 tensors, r32/α64, 7×34) | `configs/adaption/model_provenance_38df1a96.json`, `reports/gpu/phase4_load.json` |
| Real RTX 5050 inference (Phase 4): env, load, serialization probe, smoke, 10 frozen cases, 6-case e2e demo | `reports/gpu/phase4_*.json`, `reports/model_eval/raw/`, `reports/demo/phase4/summary.*` |
| Phase 4 diagnosis: prompt-format mismatch; defect taxonomy | `reports/model_eval/phase4b/defects_phase4_original.json`, `docs/status/PHASE4B_STATUS.md` |
| Partial scoring with CIs and paired tests (10 cases, labelled non-representative) | `reports/model_eval/phase4b/partial_10_original/` |
| Fixes: training-aligned prompt, VRAM cap, no offload, preload, timeout cancel, generation lock | `backend/recruitshield/adaption/inference.py`, tests |
| Schema-guided decoding (optional, dev candidate) | `generate_schema_guided`, `tests/test_phase4_inference.py` |
| Backend reliability: restart recovery, request bounds, one advisor per process, error scrubbing, 429 cap, retention | `tests/test_phase4b_reliability.py`, `tests/test_endgame_security.py` |
| Security: special-token injection fixed; review | `docs/security/ENDGAME_SECURITY_REVIEW.md` |
| DNS blind-resolver defect fixed (offline verdict changes) | `tests/test_providers.py`, `reports/knightfall/check.json` |
| Rules-only frozen benchmark re-run: identical to Phase 2B on all 19 metrics | `reports/recruit_bench_v1/rules-endgame.json` |
| KNIGHTFALL checks PASS; frontend gate F2–F8 PASS | `reports/knightfall/check.json`, `reports/frontend_gate/` |
| Novelty-to-evidence matrix (verified references) | `docs/research/NOVELTY_EVIDENCE_MATRIX.md` |

## Not done (blocked on the owner's GPU session)

| Item | Why blocked | Resume command (PowerShell, repo root) |
|---|---|---|
| Phase 4B profile, dev comparison (3 configurations), frozen subsets, e2e | Needs the RTX 5050. The autonomous session has no GPU or Windows terminal, and computer use cannot type into terminals | `powershell -ExecutionPolicy Bypass -File scripts\phase4b_run.ps1 -QuickDev` |
| AutoScientist run id and best hyperparameters | Needs `ADAPTION_API_KEY` in the owner's terminal (read-only call) | set the key session-only (`docs/ops/ADAPTION_UPLOAD.md`), then `.venv\Scripts\python scripts\adaption_run_info.py` |
| Full 132-case model benchmark | Deadline priority; run after Phase 4B if time allows | `.venv\Scripts\python scripts\phase4b_gpu_run.py frozen --categories recruiter_impersonation,copied_source,counterfactual,hard_negative,unseen_mechanism,missing_evidence,conflicting_evidence` (resumable) |
| Push to GitHub | Pushing needs the owner's review and credentials | `git push origin feat/trained-model-integration` after review |

All GPU stages are resumable: rerunning skips finished cases (`reports/model_eval/phase4b/dev_*.jsonl`, `reports/model_eval/raw_phase4b/`).

## After the GPU run, score with

```powershell
cd ml
..\.venv\Scripts\python -m recruitshield_ml.model_eval.phase4_score --raw-dir ..\reports\model_eval\raw_phase4b --out-dir ..\reports\model_eval\phase4b\frozen_subset
```
