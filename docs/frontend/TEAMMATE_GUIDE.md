# RecruitShield frontend: teammate guide

Welcome! Your branch is **`feat/frontend-experience`**. Work and push there only; `main` is protected by convention and
the tagged releases (`v0.3.0`, `stable-fallback-v0.2`) are the KNIGHTFALL fallback, so please never move or delete tags.

## 1. Get the code

```bash
git clone https://github.com/mohammedsuhailrafek28/RecruitShield.git
cd RecruitShield
git switch feat/frontend-experience
```

## 2. Run it locally

Requirements: Python 3.11+, Node.js ≥ 20.9.

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1         # venv + backend/ml + frontend deps
powershell -ExecutionPolicy Bypass -File scripts\run-backend.ps1   # terminal 1 → http://127.0.0.1:8000
powershell -ExecutionPolicy Bypass -File scripts\run-frontend.ps1  # terminal 2 → http://localhost:3000
```

**macOS / Linux:**
```bash
./scripts/setup.sh
./scripts/run-backend.sh    # terminal 1
./scripts/run-frontend.sh   # terminal 2
```

No API keys are needed. Never commit a `.env` file or any key. To show the UI's mock-model state, start the backend
with `RECRUITSHIELD_ADAPTION_MODE=mock`. That output is **MOCK** and must always be labelled as mock, never as a trained model.

The browser talks only to Next.js; `next.config.ts` proxies `/api/*` to the backend (`RECRUITSHIELD_API_URL`, default
`http://127.0.0.1:8000`). Keep that proxy: the acceptance gate F6/F7 tests through it.

## 3. API

The full schema is in `contracts/openapi_v1.json`, and the live docs are at `http://127.0.0.1:8000/docs` while the backend runs.
The fields every UI must render are in `contracts/frontend_fields_v1.json`. TypeScript types are in `frontend/lib/types.ts`,
and a client is in `frontend/lib/api.ts`.

| Method | Path | Purpose | Responses |
|---|---|---|---|
| GET | `/api/health` | liveness | `{"status":"ok","version":…}` |
| GET | `/api/models/status` | which channels are available (rules, baseline ML, Adaption: mock or real, trained model availability) | 200 |
| POST | `/api/investigations` | start an investigation (body: `InvestigationRequest`) | **202** `{"investigation_id","status":"pending"}`; **422** if job text, recruiter message, company and URL are all empty; **413** if text > 50,000 chars |
| GET | `/api/investigations/{id}` | poll a result (`Investigation`) | 200; 404 |
| GET | `/api/investigations` | recent investigations | 200 |

**Flow:** POST, then poll GET `/api/investigations/{id}` (about every 1 s) until `status` is `completed` or `failed`, then **stop polling**.

**Request (`InvestigationRequest`):**
- free text: `job_text`, `recruiter_message`;
- `company_name`, `company_domain`, `job_url`;
- `recruiter` (name, email, …);
- `salary`, `salary_references`, `user_evidence`.

See `demo/cases/*.json` for six complete example requests with their expected highlights.

**Result (`Investigation`):**
- `status` (`pending` | `running` | `completed` | `failed`), `progress[]`, `error`;
- `risk`: category, rationale, uncertainty, abstained, decided_by, model_influence, …;
- `identity[]`: 4 dimensions, each with status, raw observations and independent origins (this is where the source dependency shows);
- `evidence[]`, `claims[]`, `signals[]`, `contradictions[]`, `provider_runs[]`;
- `salary`;
- `models[]`, including the Adaption channel's availability or mock status;
- `explanations[]`, `recommended_steps[]`, `limitations[]`.

Rules for the UI:
- "Insufficient evidence" means the system **abstained**. Don't style it as safe or as fraud.
- User-reported evidence is not live verification.
- Salary alone never establishes fraud.
- A missing trained model shows **not available**, never a placeholder score.

## 4. Acceptance before merge

Your branch is merged only after it passes:
- the automated gates F1–F8 (`scripts/frontend_gate.py`);
- the manual checklist, with the six demo cases.

Both are in **`docs/frontend/INTEGRATION.md`**. Run the automated gate yourself with:

```bash
python scripts/frontend_gate.py frontend
```

Keep changes inside `frontend/`. If you need a backend or API change, open an issue or message Hail instead of editing
`backend/`, `contracts/`, `ml/` or `demo/`, because the integration check requires those to be unchanged. Open a pull request
from `feat/frontend-experience` into `main` when ready.
