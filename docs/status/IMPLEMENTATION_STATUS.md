# Implementation status — Phase 0 & Phase 1

Date: 2026-12-10. Everything below was run, not projected. No metric in this document is estimated.

## Acceptance gates

| Gate | Status | Evidence |
|---|---|---|
| G01 Independent repository and reproducible setup | **PARTIAL** | Independent git repo; legacy prototype imported byte-identical. Setup/check verified from a clean checkout in two Linux environments (Python 3.13 + scikit-learn 1.10; Python 3.10 + scikit-learn 1.7). Windows PowerShell scripts (`scripts/*.ps1`) were written but not executed on Windows. |
| G02 Real dataset acquired and audited, or blocker documented | **BLOCKED** (blocker documented) | EMSCAD hosts (original site, Kaggle, Hugging Face) refused by the network allow-list in both build environments. See `docs/datasets/EMSCAD.md`. Registration + audit code ready. |
| G03 Leakage-resistant partitions | **PARTIAL** | Grouped (exact / MinHash near-duplicate / company-profile) StratifiedGroupKFold split with leakage checks implemented and tested on a synthetic fixture; not yet run on EMSCAD. |
| G04 Reproducible baseline evaluation | **BLOCKED** | Two baselines with validation-only selection implemented and tested end-to-end on a synthetic fixture (numbers meaningless, not reported). `run_all` exits `BLOCKED` without data. |
| G05 Evidence schema and source-dependency detection tested | **PASS** | `backend/tests/test_origins.py` (7 tests): provenance fields, syndicated copies → 1 origin, upstream/canonical URL merge, boilerplate not merged, search results excluded, claim-specific authority. |
| G06 Identity decomposition tested | **PASS** | `backend/tests/test_identity.py` (8 tests) + counterfactual pairs `cf-imp-01`, `cf-imp-02`. |
| G07 Salary normalization tested | **PASS** | `backend/tests/test_salary.py` (14 tests incl. parametrized): LPA/lakh/k parsing, period conversion, currency requires explicit rate, context exclusion, anomaly ≠ fraud. |
| G08 Adaption adapter with documented limitations | **PASS** | Verified SDK surface only (`docs/adaption/INTEGRATION.md`, ADR-0007); paid-run guard tested; labelled mock; checkpoint inspector; dataset fetch/validate/group-split/export. The validator has been tested on constructed rows only, because the real output format is not available yet. |
| G09 Functional frontend/backend integration | **PASS** | Next.js → `/api` rewrite → FastAPI → SQLite, verified with HTTP calls and a headless-browser run of the fictional example. |
| G10 Tests, lint, typecheck, production build | **PASS** | See below. |

## Test results (Linux, Python 3.10.12 and 3.13; Node 22.23)

| Suite | Result |
|---|---|
| Legacy prototype `unittest` | 5 passed |
| Backend `pytest` | 62 passed |
| Backend `ruff` / `mypy` | clean / no issues (32 files) |
| ML `pytest` | 14 passed |
| ML `ruff` / `mypy` | clean / no issues (14 files) |
| Counterfactual suite (engine regression, fictional) | 16/16 cases, 8/8 pairs consistent |
| Frontend `eslint` / `tsc --noEmit` / `next build` | clean / clean / success |

## Baseline metrics
None. The dataset is not available (G02). Nothing has been estimated or substituted.

## Live verification limitations
- Live providers (official site, careers page, Greenhouse, Lever, RDAP, DNS, Brave search) were tested only with
  mocked HTTP/DNS. No request was made to a real company site during development (network allow-list).
- The user supplies the company domain; the system does not prove a domain is the official one.
- Careers pages rendered with JavaScript will show "not found in static HTML" (neutral, not contradiction).
- LinkedIn and Naukri are deliberately not accessed; their evidence must be entered manually.
- No public salary dataset or exchange-rate feed is bundled; comparisons need user-supplied references and rates.
- Authority weights and abstention thresholds are documented priors, not calibrated.

## Outstanding Adaption dependencies
1. Dataset `recruitment_fraud_assessment` must finish; then fetch + validate (`docs/adaption/INTEGRATION.md`).
2. Decision on the 1,000-row SFT minimum versus local hold-out (train on all and evaluate independently, generate
   more, or use augmentation).
3. Explicit owner authorization (and credit estimate from the app) before any `autoscientist.create` run.
4. A verified local inference path for the LoRA checkpoint (base model identity, hardware).

## Commits (local only, not pushed)
See `git log`. Milestones: backend core → ML/Adaption tooling → frontend → docs → this report.

## Recommended next phase
1. Acquire EMSCAD (≈2 min manual download), run `run_all`, record E01; then E02 (grouped vs random split gap).
2. Fetch and validate the Adaption dataset; fix generator issues before any paid training.
3. Build a small independent evaluation set of real, consented Indian recruitment cases with company-confirmed
   labels (kept out of all training data).
4. Verify live providers against a handful of real, consenting company domains and public ATS boards.
5. Only then: authorized AutoScientist run, local inference integration, and comparison against the baseline on
   the independent set.
