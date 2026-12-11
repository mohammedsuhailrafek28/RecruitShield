# Route ↔ API matrix (frontend-stitch)

All calls go through `lib/api.ts` to relative `/api/*` paths. Next.js rewrites those paths to `RECRUITSHIELD_API_URL`,
which defaults to `http://127.0.0.1:8000`. The browser never sees the backend origin or any credential, and no API key
is read by, or bundled into, the frontend.

Every endpoint below already exists in `backend/recruitshield/api/main.py`. **No endpoint or field was invented.**

| Route | Calls | Fields used | Error / empty handling |
|---|---|---|---|
| `/` | none at runtime (research figures are compiled in from committed reports) | `research.json` | Missing report → "not evaluated" |
| `/app` | `GET /api/investigations`, then `GET /api/investigations/{id}` for each (concurrency 4) | id, created_at, status, risk, claims | Retry notice; empty state with links to new case and demo |
| `/app/new` | `POST /api/investigations` | request schema only (`lib/request.ts`) | 413 → too large; 422 → invalid input; 429 → busy (retry later); network → backend unreachable. Double-submit guard |
| `/app/cases/[id]` (+ tabs) | `GET /api/investigations/{id}`, polled at 1 s with backoff to 8 s | full record | Invalid id format → notice without a request; 404 → "case not found"; network error → keeps the last record and shows a "reconnecting" tag; `failed` → the backend's error text |
| `/app/cases/[id]/evidence` | (shared record) | evidence, provider_runs | No evidence → empty state |
| `/app/cases/[id]/relationships` | (shared record) | identity[].origin_groups, evidence | No evidence → empty state |
| `/app/cases/[id]/decision` | (shared record) | models[], risk.rules_category, risk.decided_by, risk.model_influence | Channel unavailable → its `detail` text |
| `/app/cases/[id]/report` | (shared record) | all | Shown only once the case is `completed` |
| `/app/archive` | as `/app` | id, created_at, status, risk, claims | States that the API returns the latest 20 |
| `/app/demo` | none until "Load", then the `/app/new` flow | `demo-cases.json`, `recorded-demo.json` | Recorded runs are labelled; runs that failed before the baseline fix are flagged |
| `/app/research` | none at runtime | `research.json` (8 sections, each with a source path) | Missing section → "not evaluated" |
| `/app/status` | `GET /api/health`, `GET /api/models/status` | status, version, rules, baseline_ml, adaption.trained_model | Backend down → error notice; trained model "not configured / configured / loaded" |
| sidebar (all `/app` pages) | `GET /api/models/status` | availability flags | Silent degrade to "unknown" |

## Build-time data (`scripts/sync-data.mjs`)

This script runs before `dev`, `build`, `typecheck` and `test`. It reads the repository's committed reports and writes
`lib/generated/*.json`, which is gitignored and regenerated on every build.

| Output | Sources |
|---|---|
| demo-cases.json | `demo/cases/*.json` (6 fictional case requests; inputs only) |
| recorded-demo.json | `reports/demo/phase4/summary.json`, `reports/demo/phase4b/summary.json` |
| research.json | `reports/recruit_bench_v1/rules-endgame.json` (and `rules-v0.3-phase2b.json`), `reports/adaption/phase3b/audit_final.json`, `configs/adaption/model_provenance_38df1a96.json`, `reports/emscad/{baselines,leakage_diagnostic}.json`, `reports/model_eval/phase4b/{frozen_subset/comparison.json, dev_summary_rescored.json, partial_10_original/comparison.json}`, `reports/gpu/{phase4b_profile,phase4b_frozen_run}.json` |
