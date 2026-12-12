# Submission artifact checklist (final release, 2026-12-12)

| # | Artifact | Location | Status |
|---|---|---|---|
| 1 | Source code at the release commit | branch `feat/stitch-release-ui` (tag after laptop acceptance: see `docs/release/OWNER_COMMANDS.md`) | ready; tag pending owner review |
| 2 | README, setup and startup | `README.md`, `docs/release/WINDOWS_STARTUP.md`, `docs/release/RELEASE.md` | ready |
| 3 | Write-up | `docs/submission/SUBMISSION_DRAFT.md` (final) | ready |
| 4 | Pitch, project description, architecture, Adaption integration, judge Q&A | `docs/submission/PITCH.md`, `PROJECT_DESCRIPTION.md`, `ARCHITECTURE.md`, `ADAPTION_INTEGRATION.md`, `JUDGE_QA.md` | ready |
| 5 | Demo video (about 4 min) | script: `docs/submission/DEMO_NARRATION.md` | **to record on the laptop** after checklist A–C |
| 6 | Adaption evidence: dataset ids, enhancement job, model name, credits | `configs/adaption/model_provenance_38df1a96.json`, `reports/adaption/` | ready; **AutoScientist run id still unrecorded** (run `scripts/adaption_run_info.py` on the laptop; read-only, no credits) |
| 7 | Trained adapter + load verification | `models/adaption/38df1a96/` (gitignored, on the laptop); 476/476 tensors | done |
| 8 | Trained-model evaluation | `reports/model_eval/phase4b/frozen_subset/`, `docs/status/PHASE4B_RESULTS.md` | **done on a 50/132 subset** (labelled partial, synthetic); verified reproducible by `scripts/verify_phase4b.py` |
| 9 | Dataset documentation and audits | `docs/status/PHASE2C_STATUS.md`, `PHASE2D_STATUS.md`, `reports/adaption/` | ready |
| 10 | Baselines and grouped-vs-random diagnostic | `reports/emscad/` | ready |
| 11 | Frozen benchmark and results | `benchmark/recruit_bench_v1/` (sha256 `93504857…`), `reports/recruit_bench_v1/` | ready |
| 12 | Security notes and review | `docs/adr/`, `docs/security/ENDGAME_SECURITY_REVIEW.md` | ready |
| 13 | Limitations | `SUBMISSION_DRAFT.md` §10, `JUDGE_QA.md` | ready |
| 14 | Test evidence | backend 190 passed / 13 skipped; frontend 13/13; frontend gate F2–F8 PASS; axe 0 violations | ready (cloud). Laptop: checklist A6 |
| 15 | Windows run evidence | `reports/gpu/`, `reports/demo/phase4/`, `reports/demo/phase4b/` | ready; release-script run pending (checklist A) |
| 16 | Frontend acceptance | `docs/frontend/VISUAL_ACCEPTANCE.md`, `reports/frontend/visual/` | cloud: done. Laptop: checklist B–C |
| 17 | Contingency checks (KNIGHTFALL) | `scripts/knightfall_check.py`, `scripts/start-release.ps1 -RulesOnly`, original `frontend/` | ready; checklist D on the laptop |
| 18 | Novelty-to-evidence matrix | `docs/research/NOVELTY_EVIDENCE_MATRIX.md` | updated with the Phase 4B results |
| 19 | Example investigation report (PDF) | export from the Report tab during checklist C10 | **to export on the laptop** |

Before submitting:

- [ ] `docs/release/LAPTOP_ACCEPTANCE_CHECKLIST.md` signed off
- [ ] `git status` clean on the release branch; release tag created (owner command)
- [ ] every result is labelled as a 50-case synthetic frozen subset, not real-world accuracy
- [ ] no mock or rules output is called "trained"
- [ ] no secrets in any committed file (`git grep -I -n -E "hf_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|ADAPTION_API_KEY="`)
