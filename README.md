# RecruitShield

Research-driven recruitment fraud intelligence for AI BuildFest 2026 (Track 01, PS01).

> **Competition release (2026-12-12):** branch `feat/stitch-release-ui`.
> - Start the trained backend and the release UI with `scripts\start-release.ps1 -SelfTest` (Windows) → http://127.0.0.1:3100. See `docs/release/WINDOWS_STARTUP.md`.
> - Submission materials: `docs/submission/`. Results: `docs/status/PHASE4B_RESULTS.md`, on a selected 50-case synthetic frozen subset, not real-world accuracy.
> - Acceptance: `docs/release/LAPTOP_ACCEPTANCE_CHECKLIST.md`.
> - The status table below is historical (Phase 1); current status: `docs/status/OPERATION_FRONTIER_STATUS.md`.

RecruitShield is **not** a fake-job text classifier and not an LLM wrapper. It investigates a recruitment
case as a set of claims, gathers evidence with explicit provenance, collapses duplicated/syndicated
evidence into independent origins, assesses four identity dimensions separately, and abstains when the
evidence is insufficient. A classical baseline and (later) an Adaption-trained model are shown as
separate, labelled channels.

| Mechanism | Where | Status |
|---|---|---|
| M01 source-dependence-aware fusion | `backend/recruitshield/evidence/` | implemented + tested |
| M02 identity decomposition (company / vacancy / recruiter / authorization) | `backend/recruitshield/identity/` | implemented + tested |
| M03 counterfactual evidence training infrastructure | `ml/recruitshield_ml/counterfactual/`, `ml/recruitshield_ml/adaption_data/` | suite + validators; no model trained yet |
| M05 evidence-aware selective prediction | `backend/recruitshield/assessment/selective.py` | implemented + tested |
| M04, M06 | — | not started (optional) |

See `docs/status/IMPLEMENTATION_STATUS.md` for gate status and honest limitations.

## Layout

```
backend/    FastAPI API, evidence engine, providers, SQLite store, Adaption adapter
ml/         EMSCAD audit/splits/baselines, Adaption dataset fetch+validation, counterfactual suite
frontend/   original Next.js 16 UI (KNIGHTFALL fallback, port 3000)
frontend-stitch/  release UI from the Stitch design (port 3100)
docs/       research registry, ADRs, dataset & Adaption notes, status report
legacy/     the original Phase 1 prototype, unmodified, with its audit
scripts/    setup / run / check scripts (PowerShell and POSIX shell)
data/       local data (git-ignored): raw EMSCAD, processed splits, Adaption downloads, SQLite DB
reports/    generated reports (audit, baselines, counterfactual suite)
```

## Requirements

- Python 3.10 – 3.13
- Node.js 20.9+ (tested with 22) and npm

## Setup and launch — Windows (PowerShell)

```powershell
cd recruitshield
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1      # venv + backend/ml + frontend deps

# terminal 1 — API on http://127.0.0.1:8000
powershell -ExecutionPolicy Bypass -File scripts\run-backend.ps1

# terminal 2 — UI on http://localhost:3000
powershell -ExecutionPolicy Bypass -File scripts\run-frontend.ps1

# all quality gates (pytest, ruff, mypy, eslint, tsc, next build, counterfactual suite)
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

## Setup and launch — macOS / Linux

```bash
cd recruitshield
./scripts/setup.sh
./scripts/run-backend.sh      # terminal 1
./scripts/run-frontend.sh     # terminal 2
./scripts/check.sh
```

Open http://localhost:3000, click **Load fictional example**, then **Run investigation**.

## Configuration (all optional)

Copy `.env.example` and set variables in your shell. Nothing is required for local development.

| Variable | Effect |
|---|---|
| `RECRUITSHIELD_DB` | SQLite path (default `data/recruitshield.sqlite3`) |
| `RECRUITSHIELD_API_URL` | Backend URL used by the Next.js proxy (default `http://127.0.0.1:8000`) |
| `RECRUITSHIELD_SEARCH_PROVIDER=brave` + `BRAVE_SEARCH_API_KEY` | Enables discovery-only web search |
| `ADAPTION_API_KEY` | Enables read-only Adaption dataset status/download |
| `RECRUITSHIELD_ADAPTION_MODE=mock` | Shows the clearly labelled **offline mock** channel (tests/UI only) |
| `RECRUITSHIELD_ALLOW_PAID_ADAPTION_JOBS=1` | Required (together with an explicit argument) before any paid AutoScientist run |

## Phase 2 results

See `docs/status/PHASE2_STATUS.md` (EMSCAD baselines + leakage diagnostic, RECRUIT-BENCH v1, live provider
validation, security tests, model-integration status). One-click Windows validation:
`scripts\windows-validate.cmd` (logs to `reports\windows\`).

## EMSCAD baseline

The registered copy is described in `data/raw/MANIFEST.json`. To reproduce from a fresh download:

```bash
python -m recruitshield_ml.emscad.data path/to/fake_job_postings.csv --source-url "<where you got it>" --license-note "<terms shown there>"
python -m recruitshield_ml.emscad.run_all
```

This writes `reports/emscad/{audit,baselines}.{json,md}`, `data/processed/emscad_splits.csv` and the
served baseline in `models/baseline/`. Without the dataset, `run_all` exits with `BLOCKED` and produces no metrics.

## Adaption dataset (when generation finishes)

```bash
set ADAPTION_API_KEY=...        # PowerShell: $env:ADAPTION_API_KEY="..."
python -m recruitshield_ml.adaption_data.fetch --dataset-id <ID>
python -m recruitshield_ml.adaption_data.audit data/adaption/recruitment_fraud_assessment.jsonl   # writes data/adaption/validated/
python -m recruitshield_ml.adaption_data.estimate --dataset-id <ID>                             # free augmentation quote
```

No paid Adaption job is ever started by this code without explicit authorization.

## RECRUIT-BENCH v1

`python -m recruitshield_ml.bench.evaluate --label <system>` — refuses to run if the frozen hash changes.

## Research integrity

No experimental result in this repository is invented. Synthetic fixtures use fictional entities on
reserved `.example` domains and are never reported as dataset results. The system reports indicators and
evidence; it never declares a real company or recruiter fraudulent.

## Live Competition Prototype

- Live demo: https://using-train-detector-collaboration.trycloudflare.com
- Model service: https://huggingface.co/spaces/hail28/RecruitShield
- Infrastructure: Azure, Cloudflare and Hugging Face ZeroGPU
- Model: Adaption-trained Gemma 3 4B with LoRA
- Training dataset: 1,622 examples

The hosted demonstration accepts bundled fictional cases only.
Trained-model inference is subject to free GPU quota.
The system retains a rules-based fallback when inference is unavailable.

