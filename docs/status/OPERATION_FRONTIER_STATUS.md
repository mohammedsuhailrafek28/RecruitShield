# OPERATION FRONTIER: status

**Date:** 2026-12-12. **Branch:** `feat/stitch-release-ui`, local only and not pushed.

## Scope delivered

The work had two parts: the Phase 4B results recovery (a mid-operation supplement) and the frontend build.

### Phase 4B results recovery

This was a supplement received mid-operation. The full record is in `docs/status/PHASE4B_RESULTS.md`.

- **Scoring crash.** The scorer failed with `No module named 'recruitshield'` because PYTHONPATH was missing. The
  scorer now falls back to the backend path, and the runner scripts set PYTHONPATH.
- **Re-scoring.** All recorded responses were re-scored on the CPU. **No GPU rerun and no regenerated responses.**
- **Demo failures (cases 01, 02, 04).** The baseline channel imported pandas, which is not installed on the laptop, and
  that crashed whole investigations. Fixed: an unavailable optional channel now degrades to "unavailable" (commit
  `591fb0b`, with a test).
- **Case 06 did not escalate.** This was not a regression. The model quoted spans that contain no fraud mechanism, and
  the unchanged E6 safeguard rejected them correctly. The rejected spans are now shown in the fusion notes.
- **Scorer integrity.** Values of 0 for rules and hybrid on the development set meant "not evaluated" because of the
  crash, not zero. After re-scoring, the numbers are real.

### Frontend: `frontend-stitch/`

- All 12 Stitch screens, plus a demo-mode screen, rebuilt on the real API. See `docs/frontend/STITCH_IMPLEMENTATION.md`
  and `docs/frontend/ROUTE_API_MATRIX.md`.
- The kinetic-atrium landing page, with geometric clearance proven by tests. See `docs/frontend/ARCHITECTURAL_ENGINE.md`.
- Browser and accessibility acceptance. See `docs/frontend/VISUAL_ACCEPTANCE.md`.
- Readiness and run instructions. See `docs/release/FRONTEND_RELEASE_READINESS.md`.

## Verified Phase 4B metrics (frozen benchmark, prioritised subset: 50 of 132 cases)

These come from synthetic fictional cases written by the developer. They are not real-world accuracy.

| | Rules | Trained (alone) | Hybrid (deployed) |
|---|---|---|---|
| Accuracy | 30/50 | 49/50 | 43/50 |
| Unseen mechanisms flagged | 0/20 | 19/20 | 13/20 |
| Hard-negative false escalations | 0/20 | 0/20 | 0/20 |
| Abstains on missing evidence | 10/10 | 10/10 | 10/10 |

- The base model produced 0/50 valid outputs.
- Hybrid model-driven verdict changes: 13, all correct (13 right, 0 wrong). Exact McNemar test, hybrid vs rules: p = 0.0002.

## Release-blocking defects

None open in the cloud-validated scope. Three items remain unverified until the laptop pass (see the readiness doc):

- the trained-model UI rendered from a live response;
- the processing screen during a live run;
- landing-page frame rate on real hardware.

## Constraint log

- **No pushes, merges, force-pushes or history rewrites.** Protected refs are unchanged: `stable-fallback-v0.2`,
  `v0.3.0`, `dataset-final-049031fb`, `feat/frontend-experience` and `feat/trained-model-integration`.
- The original `frontend/` is untouched, and so is the teammate's branch.
- No credentials are in the bundle or the repository. No GPU runs, no training, and no Adaption credits spent.
- Frozen benchmark files are unmodified. No configuration was tuned on frozen outcomes.

## Final release preparation (2026-12-12, 05:30–06:30 IST)

| Item | Result |
|---|---|
| Laptop uncommitted changes | Inspected and backed up to `RecruitShield_phase1\backups\pre-release-20261212T000104Z\`: tar of all 27 files, SHA256SUMS, git status, raw and EOL-ignoring patches. 17 untracked files are byte-identical to the branch. The 4 "modified" files differ only in line endings (empty patch when CR is ignored). The 6 untracked Phase 4 per-case demo records are now committed. Nothing discarded |
| Cherry-pick | `feat/trained-model-integration` fast-forwarded `aaae950` → `0c3e6f2` (the two fixes were direct descendants, so the cherry-pick is a fast-forward with identical commits). Backend tests on it: 189 passed, 14 skipped (the extra skips need gitignored artefacts absent from a fresh checkout). Tags and the teammate's branch unchanged |
| Phase 4B reproducibility | `scripts/verify_phase4b.py`: benchmark and raw-output sha256 match; re-scoring the recorded outputs gives **0 differences** from the committed comparison; cases.csv identical; all headline figures asserted. No GPU used |
| Startup | `scripts/start-release.ps1` / `stop-release.ps1`, documented in `docs/release/WINDOWS_STARTUP.md`, with the real checkpoint path and the laptop's verified packages. **Not executed yet** (no PowerShell here); the backend configuration was rehearsed with uvicorn |
| Ports | Release UI moved to 3100; original UI stays on 3000; one backend on 8000; busy ports are reported, never killed |
| Acceptance checklist | `docs/release/LAPTOP_ACCEPTANCE_CHECKLIST.md` (A startup and model, B landing, C application, D rules-only fallback) |
| Submission materials | `docs/submission/`: PITCH, PROJECT_DESCRIPTION, ARCHITECTURE, ADAPTION_INTEGRATION, DEMO_NARRATION, JUDGE_QA, final write-up, artifact checklist; novelty matrix updated |
| Owner commands | `docs/release/OWNER_COMMANDS.md` (tag, push, PR or fast-forward merge); nothing pushed or merged |
| Checks | backend 190 passed / 13 skipped; ruff clean; frontend 13/13, typecheck, lint, build; frontend gate F2–F8 PASS; KNIGHTFALL B, C, D, E, F, H PASS |

### Remaining laptop validation (cannot be done from the cloud)

1. First run of `start-release.ps1 -SelfTest`: script execution, model preload over HTTP, trained model actually running in a served investigation. Phase 4B ran the model through the in-process pipeline; the HTTP-served trained backend has not yet run on the laptop.
2. Checklist B: landing-page rendering, rotation, choreography and framing on the real GPU; record smoothness.
3. Checklist C3–C5: processing screen during a live run; trained-model column; case 07 grounded escalation.
4. Checklist D: rules-only fallback and the original UI (needs `npm ci` in `frontend\`).
5. Record the AutoScientist run id (`scripts/adaption_run_info.py`, read-only).
6. Record the demo video; export one report PDF.
