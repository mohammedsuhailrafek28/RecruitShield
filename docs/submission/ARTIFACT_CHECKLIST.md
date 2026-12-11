# Submission artifact checklist

| # | Artifact | Location | Status |
|---|---|---|---|
| 1 | Source code at a tagged commit | `v0.3.0` (or `v0.3.1-integrated`) | ready (`v0.3.0`) |
| 2 | README with setup and startup | `README.md`, `docs/release/RELEASE.md` | ready |
| 3 | Write-up | `docs/submission/SUBMISSION_DRAFT.md` | draft; fill trained-model section after evaluation |
| 4 | Demo video (3–5 min) | `docs/submission/DEMO_RECORDING_OUTLINE.md` | to record |
| 5 | Adaption evidence: dataset ids, enhancement job, AutoScientist run id, credits used | `configs/adaption/model_provenance_38df1a96.json`, `reports/adaption/` | dataset ids recorded; model name recorded; **run id: record with `scripts/adaption_run_info.py`** |
| 6 | Trained model artifact (LoRA adapter) + verification | `models/adaption/38df1a96/` (gitignored), `reports/gpu/phase4_load.json` | **done**: 476/476 tensors attached, architecture match |
| 7 | Trained-model evaluation (frozen RECRUIT-BENCH, identical contract, base vs adapter) | `reports/model_eval/` | **partial** (10/132, labelled); Phase 4B subsets pending the GPU run |
| 8 | Dataset documentation and audits | `docs/status/PHASE2C_STATUS.md`, `PHASE2D_STATUS.md`, `reports/adaption/` | ready |
| 9 | Baselines and grouped-vs-random diagnostic | `reports/emscad/` | ready |
| 10 | Benchmark (frozen) and its results | `benchmark/recruit_bench_v1/`, `reports/recruit_bench_v1/` | ready |
| 11 | Security notes | `docs/adr/`, `SUBMISSION_DRAFT.md` §9 | ready |
| 12 | Limitations stated | `SUBMISSION_DRAFT.md` §10 | ready |
| 13 | Test evidence | `scripts\check.ps1` output; test counts in `docs/status/PHASE3A_STATUS.md` | ready |
| 14 | Windows run evidence | `reports\gpu\` from your machine | **done** for Phase 4 (env, load, probe, smoke, 10 cases, e2e demo); Phase 4B pending |
| 15 | Contingency checks | `scripts/knightfall_check.py` → `reports/knightfall/check.json`; frontend gate | **PASS** (B, C, D, E, F, H; frontend F2–F8) |
| 16 | Security review | `docs/security/ENDGAME_SECURITY_REVIEW.md` | done |
| 17 | Novelty-to-evidence matrix | `docs/research/NOVELTY_EVIDENCE_MATRIX.md` | done |

Before submitting:
- [ ] `git status` clean
- [ ] `git tag` shows the submitted tag
- [ ] every PENDING item is either done or still labelled pending
- [ ] no mock or rules output is called "trained"
- [ ] no secrets in any committed file (`git grep -I -n "hf_\|sk-\|ADAPTION_API_KEY="`)
