# RecruitShield release record

| Tag | Commit | Purpose |
|---|---|---|
| `stable-fallback-v0.2` | `78baa23` | Emergency fallback: the last known-good app before any Phase 3A change. Rollback verified (below). |
| `v0.3.0` | the Phase 3A commit (see `git show v0.3.0`) | Submission candidate: inference timeout, truthful model-channel labels, API contract, demo cases, Windows launch scripts, ingestion pipeline |
| `v1.0.0-rc1` (to be created by the owner after laptop acceptance) | head of `feat/stitch-release-ui` | Competition release: frontend-stitch, trained-model serving via `scripts/start-release.ps1`, verified Phase 4B results. See `docs/release/OWNER_COMMANDS.md` |

Neither tag has been pushed. Tags are local and travel to other clones only through the git bundle.

## Environment requirements

| Component | Requirement | Verified here (Linux cloud workspace) |
|---|---|---|
| Python | 3.10+ (3.10 run on your machine in Phase 2B; 3.13 here) | 3.13.18 |
| Node.js | ≥ 20.9.0 (Next.js 16) | v22.23.5, npm 10.9.9 |
| Backend packages | fastapi 0.166.0, uvicorn 0.56.0, pydantic 2.14.4, httpx 0.29.0, dnspython 2.9.2 | yes |
| ML packages | scikit-learn 1.10.0, numpy 2.5.5, pandas 3.1.2, scipy 1.18.1 | yes |
| Frontend (locked) | next 16.5.1, react 19.3.1, typescript 5.9.3, tailwindcss 4.3.5, eslint 9.39.5 | yes |
| Optional inference | torch cu128 build ≥ 2.7, transformers ≥ 4.50, peft, accelerate, bitsandbytes ≥ 0.49, huggingface_hub | **not installed or executed** (`requirements-inference-windows.txt`) |
| Network | none needed for the demo (`live_providers` is off by default) | — |

`python scripts/record_versions.py` prints the exact versions on any machine. `scripts\setup.ps1` writes them to `reports\windows\setup_env.json`.

## API contract

The contract is `contracts/openapi_v1.json`. A drift test (`backend/tests/test_api_contract.py`) fails if the code changes it without a re-export. The fields a frontend must render are listed in `contracts/frontend_fields_v1.json`.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | `{"status": "ok", "version": ...}` |
| `GET /api/models/status` | rules, baseline ML, and Adaption status (mock or real, SDK, API key, trained model availability) |
| `POST /api/investigations` | body `InvestigationRequest` → `202 {"investigation_id", "status": "pending"}`; 422 if nothing to investigate; 413 if text > 50,000 chars |
| `GET /api/investigations/{id}` | `Investigation` (status, progress, risk, identity[4], evidence, contradictions, signals, salary, models, explanations, limitations); 404 if unknown |
| `GET /api/investigations` | list of recent investigations |

Model channels (`models[].inference_mode`): `rules`, `baseline_ml`, `adaption_trained` (only when a checkpoint is configured and loaded), `base_unadapted` (evaluation only, never served by the app), `adaption_mock_offline` (always labelled MOCK).

## Dataset and benchmark hashes (SHA-256)

| File | SHA-256 |
|---|---|
| `benchmark/recruit_bench_v1/cases.jsonl` (frozen) | `9350485702541d0f078ebe488e75fc31bb038c2edd1830241cb2b0196620641b` |
| `benchmark/dev_cases_v1/cases.jsonl` | `086c9ece4b1ef0263fce6f255cc93fa412a9a5d14752b29b137be602abe63e0f` |
| `data/raw/fake_job_postings.csv` (EMSCAD, gitignored) | `59253295129d8b6a27607f9904f7d4ddf4dbb0ee35e079c7eb51b58b5e62bf60` |
| `data/adaption/recruitment_fraud_assessment.jsonl` (original Adaption export, gitignored) | `23fd8fc7571e3bf8d0cd003e4f2c69c8d7b922707039dcaa1e502f72e2cd6a5d` |
| `data/scenarios/v2/dataset_v2_train.jsonl` (Dataset V2, 1,600 rows) | `068fb7bc8694d042e77367ea594cc2004ea3a0c4c957e4d6e221cb273e738e3c` |
| `data/scenarios/v2/adaption_enhance_upload.jsonl` (what was sent for enhancement, gitignored) | `fa4428456393695a0d81270f7b962c72f563a0e8655c4befc0f7353b913b8292` |

## Startup

Windows (one command each; scripts not executed on Windows by me, see `docs/status/PHASE3A_STATUS.md`):

```
scripts\setup.cmd        (or: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 [-Build])
scripts\start.cmd        -> app http://127.0.0.1:3000, API http://127.0.0.1:8000/api/health, docs http://127.0.0.1:8000/docs
scripts\status.ps1
scripts\stop.cmd         stops only the PIDs start.ps1 recorded, after matching their start times
```

Linux/macOS: `scripts/setup.sh`, then `scripts/run-backend.sh` and `scripts/run-frontend.sh` in two terminals.

## Known limitations

- **No Adaption-trained model exists yet.** The trained-model channel shows "not available", and the rules decide every case.
- Dataset V2 is synthetic and template-based; text length partly predicts the class (probe macro-F1 0.40 against chance 0.25).
- RECRUIT-BENCH v1 is developer-authored and synthetic. The rules engine scores 0 of 20 on unseen mechanisms.
- The EMSCAD baseline is a separate channel and never decides the risk category.
- GPU inference has not been executed. The Windows start, stop, setup and GPU scripts have not been executed on Windows.
