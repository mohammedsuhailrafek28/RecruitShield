# Competition artifact manifest: RecruitShield (AI BuildFest 2026, Track 01, PS01)

Every result below comes from a **selected 50-case subset of the frozen, synthetic, developer-authored RECRUIT-BENCH v1**.
None of it is real-world accuracy. Hashes are SHA-256; the first 16 hex characters are shown.

## 1. Repository

| Item | Value |
|---|---|
| Repository | `https://github.com/mohammedsuhailrafek28/RecruitShield` (remote `origin`; currently has `main` and `feat/frontend-experience`) |
| Release branch | `feat/stitch-release-ui` (local + laptop; **not yet pushed**). Push, tag and merge commands: `docs/release/OWNER_COMMANDS.md` |
| Release tag | `v1.0.0-rc1`, to be created by the owner after laptop acceptance |
| Fallback tags | `v0.3.0`, `stable-fallback-v0.2`, `dataset-final-049031fb` |
| Key commits | `591fb0b` and `0c3e6f2` (Phase 4B fixes and results); `c195a89` and `22bdcd9` (frontend); `7b9c876` and `db41c89` (release preparation); `886d0a5` (visual polish); final backend and deployment commit: see `git log -1` |

## 2. Adaption workflow (details: `docs/submission/ADAPTION_INTEGRATION.md`)

| Step | Artifact / id | Outcome |
|---|---|---|
| Invent-a-Dataset (V1) | dataset `f799cb80…`, export `23fd8fc7…` | Audited, **rejected** for training (label leakage, ungrounded quotes); 22 reviewed rows kept, flagged |
| Adaptive Data prompt rephrasing | export `f97fab22…`, `reports/adaption/phase3b/` | 125 enhanced rows accepted after audits (12 credits) |
| Raw dataset upload | `043ad70a-a9f0-40c9-8d05-c36c559609b6`, 1,622 rows, `049031fb…` (`reports/adaption/phase3c/upload_result.json`) | Training dataset |
| AutoScientist SFT/LoRA | model `adaption_gemma_3_4b_pt_recruitshield_final_v2_0_38df1a96`, export `cadca82a…`, 476/476 tensors verified (`configs/adaption/model_provenance_38df1a96.json`) | Deployed adapter (Gemma 3 4B PT, LoRA r32/α64) |
| Platform evaluation | win rate base 2% vs adapted 98% | A preference metric on our own holdout; **not accuracy** |
| AutoScientist run id | **not recorded yet** | Record read-only with `scripts/adaption_run_info.py` |

## 3. Datasets

| Dataset | Location | Hash / size | Role |
|---|---|---|---|
| Final training set (V2 + enhanced) | `data/scenarios/v2/dataset_final_train.jsonl` (gitignored; reproducible: `docs/ops/ENHANCEMENT_INGESTION_RUNBOOK.md`) | `049031fb…`, 1,622 rows | Adaption training |
| Controlled V2 generator output | `data/scenarios/v2/dataset_v2_train.jsonl` (committed) | 1,600 rows, 240 counterfactual pairs | Base of the final set |
| RECRUIT-BENCH v1 (frozen) | `benchmark/recruit_bench_v1/cases.jsonl` | `93504857…`, 132 cases, frozen in `ba0913e` before any evaluation | Evaluation only |
| Development set | `benchmark/dev_cases_v1/` | 27 cases | Configuration choice (pre-registered rule) |
| Demonstration cases | `demo/cases/` (6), `demo/model_cases/` (2, from frozen UNS-001/003) | fictional | Demo only, not evaluation |

## 4. External data sources

| Source | Use | Licence / terms |
|---|---|---|
| EMSCAD (Vidros et al., *Future Internet* 9(1):6, 2017), via Kaggle `shivamb/real-or-fake-fake-jobposting-prediction` | Statistical baseline (grouped splits); `data/raw/MANIFEST.json`, file `59253295…`, 17,880 rows | CC0 as shown on the Kaggle page (2026-12-11); credits the University of the Aegean |
| `google/gemma-3-4b-pt` | Base model | Gemma terms (gated); the adapter is a derivative, distributed privately only |
| Live providers (opt-in, local use): company website and careers pages, Greenhouse and Lever public boards, RDAP, DNS | Evidence | Public endpoints. LinkedIn and Naukri are never fetched. Disabled in public-demo mode |

## 5. Results (`docs/status/PHASE4B_RESULTS.md`; reproduce model-free with `python scripts/verify_phase4b.py`)

| | Rules only | Trained model alone | Evidence-grounded hybrid |
|---|---|---|---|
| Correct risk category | 30/50 | 49/50 | 43/50 |
| Unseen synthetic fraud mechanisms | 0/20 | 19/20 | 13/20 |
| Legitimate offers wrongly escalated | 0/20 | 0/20 | 0/20 |
| Abstention on missing evidence | 10/10 | 10/10 | 10/10 |

The hybrid made 13 model-driven verdict changes, all correct (13 vs 0 discordant). Paired exact McNemar test, hybrid
vs rules: p = 0.0002.

## 6. Working demo

| Item | Value |
|---|---|
| Local, trained model (RTX 5050 laptop) | `scripts\start-release.ps1 -SelfTest` → `http://127.0.0.1:3100` (`docs/release/WINDOWS_STARTUP.md`). Acceptance: `docs/release/LAPTOP_ACCEPTANCE_CHECKLIST.md` |
| Demo script | `docs/submission/DEMO_NARRATION.md`; demo video: **to record** |
| Example report PDF | **to export** (checklist C10) |

## 7. Deployed prototype link

**Not deployed yet**: no link exists. The ready options, all in `docs/deployment/CLOUD_DEPLOYMENT.md`:

- **Hugging Face Docker Space:** L4 GPU, or CPU fallback.
- **Linux GPU VM** (Azure NVads A10 v5 or similar) with Docker Compose.
- **Emergency:** Cloudflare Tunnel from the laptop, with `start-release.ps1 -PublicDemo` and `cloudflared tunnel --url http://127.0.0.1:3100`.

Every public deployment runs in public-demo mode: per-browser case isolation, no live lookups, rate limits, and a fresh
database. Record the link here once live: `__________________`.

## 8. Submission documents

- `docs/submission/SUBMISSION_DRAFT.md`: final write-up
- `PITCH.md`, `PROJECT_DESCRIPTION.md`, `ARCHITECTURE.md`, `ADAPTION_INTEGRATION.md`, `JUDGE_QA.md`
- `docs/research/NOVELTY_EVIDENCE_MATRIX.md`
- `docs/submission/ARTIFACT_CHECKLIST.md`
