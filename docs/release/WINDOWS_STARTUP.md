# Windows startup: competition release (trained backend + frontend-stitch)

| | |
|---|---|
| Machine | Owner's laptop "hail", RTX 5050 8 GB, Windows |
| Repository | `C:\Users\HAIL\Downloads\RecruitShield_phase1\recruitshield` |
| Release branch | `feat/stitch-release-ui` |

The values below were read from the laptop on 2026-12-12. They are not assumed.

## What is where (verified)

| Item | Location / value | How it was checked |
|---|---|---|
| Python environment | `.venv\` (Python 3.12.10) | `.venv\pyvenv.cfg` |
| Inference packages in `.venv` | torch 2.11.0+cu128, transformers 5.27.0, peft 0.22.0, accelerate 1.16.0, bitsandbytes 0.50.2 | `site-packages` listing |
| Backend packages in `.venv` | fastapi 0.167.0, uvicorn 0.56.0, numpy, scikit-learn, scipy, joblib, httpx | `site-packages` listing |
| **Not installed** | `recruitshield` (not pip-installed: the scripts put `backend\` on `PYTHONPATH`), pandas, dnspython | `site-packages` listing |
| Adapter checkpoint | `models\adaption\38df1a96\` (`adapter_model.safetensors` 238 MB, `adapter_config.json`, `tokenizer.json`, `rs_serialization.json` = chat) | directory listing; gitignored |
| Adapter integrity | 476/476 tensors matched, 238 LoRA modules attached | `reports\demo\phase4b\summary.json` (`adapter_check`) |
| Base model | `google/gemma-3-4b-pt`, already in the local Hugging Face cache. The adapter config names `togethercomputer/gemma-3-4b-pt`; same architecture | Phase 4B ran with `HF_HUB_OFFLINE=1` |
| Cold model load | 36.2 s (profile), 45.8 s (end-to-end run) | `reports\gpu\phase4b_profile.json`, `reports\demo\phase4b\summary.json` |
| Trained latency per case | median 50.1 s, p90 85.7 s | frozen subset comparison |
| `frontend\node_modules` (original UI) | **missing** | directory listing |
| `frontend-stitch\` | not in the working tree until the branch is checked out | directory listing |

## Model configuration used by the release

This is the configuration chosen on **development** cases by the pre-registered rule. It is the same configuration that
produced the frozen-subset results. Nothing was changed after those results were seen.

| Variable | Value | Why |
|---|---|---|
| `RECRUITSHIELD_ADAPTION_CHECKPOINT` | `...\recruitshield\models\adaption\38df1a96` | the trained adapter |
| `RECRUITSHIELD_ADAPTION_BASE_MODEL` | `google/gemma-3-4b-pt` | cached base weights |
| `RECRUITSHIELD_ADAPTION_4BIT` | `1` | NF4 4-bit; about 3.2 GiB on the 8 GB card |
| `RECRUITSHIELD_ADAPTION_PRELOAD` | `1` | loads once at server start, in the background |
| `HF_HUB_OFFLINE` | `1` | never downloads during a demo |
| `RECRUITSHIELD_PROMPT_FORMAT` | `training_aligned` | dev-selected (also the default) |
| `RECRUITSHIELD_JSON_PREFILL` | `0` | dev-selected (default) |
| `RECRUITSHIELD_DECODING` | `free` | dev-selected (default) |
| `RECRUITSHIELD_MODEL_TIMEOUT_S` | `240` | serving bound only. p90 latency is 86 s, so the default 120 s would cut off slow cases; on timeout the rules result stands and the channel says "timed out" |
| `PYTHONPATH` | `...\recruitshield\backend` | the backend package is not pip-installed in `.venv` |

`scripts\start-release.ps1` sets all of these for the backend process it starts. It never writes them to your user
environment.

## One-time preparation (needs internet once)

Run these from the repository root in PowerShell.

1. **Preserve your local changes and check out the release branch.** A backup has already been made at
   `..\backups\pre-release-20261212T000104Z\`.

   ```powershell
   git status --short
   git stash push --include-untracked -m "pre-release local files (backed up in ..\backups\pre-release-20261212T000104Z)"
   git checkout feat/stitch-release-ui
   # move feat/trained-model-integration to the cherry-picked fixes (fast-forward only; it is no longer checked out)
   git merge-base --is-ancestor feat/trained-model-integration 0c3e6f2 ; if ($LASTEXITCODE -eq 0) { git branch -f feat/trained-model-integration 0c3e6f2 }
   git log --oneline -1 feat/trained-model-integration     # expect 0c3e6f2
   ```

   `git status` in Windows git may already show the 4 line-ending-only files as clean, depending on your
   `core.autocrlf` setting. Either way, nothing in them is lost.

   The stash is safe:
   - 17 of the untracked files are byte-identical to files committed on the branch;
   - the 6 `reports\demo\phase4\0*.json` files are now committed on the branch;
   - the 4 "modified" files differ only in line endings (CRLF).

   Keep the stash; do not drop it.

2. **Optional dependencies.** Without these the app still works: the EMSCAD column shows "unavailable" and the optional
   live DNS lookup is "unavailable".

   ```powershell
   .\.venv\Scripts\python -m pip install "pandas>=2.1,<4" "dnspython>=2.6,<3"
   ```

3. **Frontend dependencies** (`start-release.ps1` runs this automatically when they are missing):

   ```powershell
   cd frontend-stitch; npm ci; cd ..
   cd frontend; npm ci; cd ..        # only needed for the KNIGHTFALL fallback UI
   ```

4. **Verify the recorded results** (CPU only, about 10 s, no GPU):

   ```powershell
   $env:PYTHONPATH = "$PWD\backend;$PWD\ml"; .\.venv\Scripts\python scripts\verify_phase4b.py
   ```

   It should end with `PHASE 4B RESULTS: VERIFIED`.

## Start (every time)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-release.ps1 -SelfTest
```

Or double-click `scripts\start-release.cmd`, which runs without `-SelfTest`.

What the script does, in order:

1. Checks the prerequisites.
2. Checks that ports 8000 and 3100 are free. If one is busy it names the owner and exits; it never kills anything.
3. Checks that the checkpoint files, CUDA and the inference packages are present.
4. Builds `frontend-stitch` if needed. The build is pinned to the backend URL; a stamp file triggers a rebuild if the port changes.
5. Starts uvicorn without `--reload`, so the model is loaded once, then waits for `/api/health`.
6. Prints `/api/models/status`, starts the frontend, then watches the backend log for 50 s for preload errors.
7. With `-SelfTest`, runs fictional demo case 06 through the live API and reports whether the trained model ran.

Then open **http://127.0.0.1:3100**.

| Option | Use |
|---|---|
| `-RulesOnly` | KNIGHTFALL C: no GPU and no model. The UI labels the trained model as not configured |
| `-RequireModel` | fail instead of falling back to rules-only when the model prerequisites are missing |
| `-BackendPort 8001 -FrontendPort 3200` | if the defaults are busy. The frontend is rebuilt for the new API port |
| `-Rebuild` | force a fresh frontend build |
| `-Checkpoint <dir>` | a different adapter folder |

**Stop:** `powershell -ExecutionPolicy Bypass -File scripts\stop-release.ps1`. It stops only the two processes that
`start-release.ps1` recorded in `reports\windows\release-servers.json`, matched by PID **and** start time.

**Logs:** `reports\windows\release-backend.log`, `release-backend.log.err` (uvicorn writes INFO lines there too) and
`release-frontend.log`.

## Ports

| Port | User | Notes |
|---|---|---|
| 8000 | backend (release, or the original `start.ps1`, or `run-backend.ps1`) | Only one backend can hold 8000. Stop the other one or use `-BackendPort` |
| 3100 | frontend-stitch (release default, also `run-frontend-stitch.ps1`) | changed from 3000 so it never collides with the original UI |
| 3000 | original `frontend\` (`start.ps1`, `run-frontend.ps1`) | the KNIGHTFALL fallback UI |

The release backend allows both 3000 and 3100 in CORS. With the release backend running you can therefore also start the
original UI against it with `.\scripts\run-frontend.ps1` (port 3000), as a side-by-side fallback.

## Fallbacks during the demo (KNIGHTFALL)

| Problem | Action |
|---|---|
| Model fails to load (preload error in the log), or the GPU is busy | Investigations still complete on rules and say "trained model did not run". For a clean state: `stop-release.ps1`, then `start-release.ps1 -RulesOnly` |
| A case is slow | It is bounded at 240 s, after which the rules result stands. Use demo case 05 or 03 (rules-only, instant) while it finishes |
| New frontend misbehaves | Leave the backend running and start `.\scripts\run-frontend.ps1`, then open http://127.0.0.1:3000. Or stop everything and run `scripts\start.ps1` |
| 3D landing stutters | Use the "Lightweight rendering" toggle, or go straight to http://127.0.0.1:3100/app |
| Everything fails | `git checkout v0.3.0` and run `scripts\start.ps1` (tagged fallback; see `docs/release/ROLLBACK.md`) |

## Execution status (honest)

`start-release.ps1` and `stop-release.ps1` were written and reviewed in the Linux workspace, which has **no PowerShell**
(installing it was not permitted). **They have not been executed yet.**

The backend configuration they set was rehearsed in the workspace: same variables, uvicorn, real demo case. The server
stayed healthy, the failed preload was logged as `Exception in thread model-preload` (the script's log check matches it),
and the investigation completed on rules with the trained channel labelled as failed.

The first laptop run of `start-release.ps1 -SelfTest` is the acceptance step for the script itself.
