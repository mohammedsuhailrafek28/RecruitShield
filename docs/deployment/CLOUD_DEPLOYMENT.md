# Cloud deployment: RecruitShield prototype

Status: **prepared, not provisioned.** No paid resource was created. The files below were validated in the Linux
workspace, but no Docker daemon was available there, so the images have not been built. What was checked:

- YAML syntax and `bash -n` on the start script.
- The CPU code path run natively: same packages, public-demo mode.
- A two-browser isolation test through the real frontend.

The **first `docker compose up` is the acceptance step.**

| File | Purpose |
|---|---|
| `deploy/backend.Dockerfile` | FastAPI backend. Target `cpu` (rules + EMSCAD) or `gpu` (adds torch cu128, transformers 5.27, peft 0.22, bitsandbytes) |
| `deploy/frontend.Dockerfile` | Next.js release frontend; `/api/*` proxied server-side to `http://backend:8000` |
| `deploy/docker-compose.yml` | CPU stack, public-demo defaults; profile `tunnel` adds Cloudflare Tunnel |
| `deploy/docker-compose.gpu.yml` | GPU override: adapter mount, model settings, one NVIDIA GPU |
| `deploy/hf-space/` | Hugging Face Docker Space: single container, port 7860 |
| `deploy/.env.example` | environment template (copy to `deploy/.env`; never commit) |
| `.dockerignore` | keeps `data/` (the owner's database), `models/`, secrets and `node_modules` out of every image |

## Architecture in production

```
browser ──HTTPS──► [Cloudflare Tunnel | HF proxy | reverse proxy] ──► frontend (Next.js :3000/:7860)
                                                                        │  /api/*  (server-side rewrite, same origin)
                                                                        ▼
                                                    backend (FastAPI :8000, internal only) ──► SQLite in a container volume
                                                      rules · EMSCAD baseline · [Gemma 3 4B PT + Adaption LoRA, 4-bit, GPU]
```

The browser only calls relative `/api/...` on its own origin. Verified in the workspace: zero browser requests to
`:8000`. No browser-side code contains `localhost`. The backend port is never published.

## Public-demo safety (`RECRUITSHIELD_PUBLIC_DEMO=1`, default in all deploy files)

| Risk | Control |
|---|---|
| Owner's investigation database | `data/` is excluded from images. Containers start with an empty volume. On the laptop, `start-release.ps1 -PublicDemo` uses `reports\windows\public-demo.sqlite3`, never `data\recruitshield.sqlite3` |
| Cross-user case access | Each browser sends a random key (`X-RS-Client`, stored in localStorage). It is hashed with `RECRUITSHIELD_CLIENT_SALT` and stored per case. Other clients get **404** for a case they did not create (existence is not revealed), and the case list shows only the caller's cases. Case ids are 64-bit random |
| SSRF | Live web lookups are **forced off** in public mode (`RECRUITSHIELD_PUBLIC_ALLOW_LIVE=0`). The existing SSRF guard (global-address check, IP pinning, re-validated redirects, size, type and time caps) remains for local use |
| Inference concurrency | One uvicorn worker. The model runs one generation at a time (lock). `RECRUITSHIELD_MAX_ACTIVE=4` caps pending and running cases (then 429). Model timeout is 240 s, after which the rules result stands |
| Resource exhaustion | Request limits (413). Per-client 12 and per-IP 30 investigations per hour (429). Retention 1 day, purged on each new case. Compose CPU and memory limits. Read-only root filesystem for the CPU backend; `no-new-privileges` |
| API surface | `/docs`, `/redoc` and `/openapi.json` are disabled in public mode |

**Known limits.**

- Rate limits are in-memory and reset when the backend restarts.
- The per-IP limit trusts `CF-Connecting-IP` / `X-Forwarded-For`. A client reaching the frontend port directly could
  spoof those headers, but the global concurrency cap still applies.
- Expose the stack only through the tunnel or proxy, not a raw public port.

Tests: `backend/tests/test_public_demo.py` (5 tests) checks isolation, the missing-key rejection, forced-off lookups,
the rate limit and that default mode is unchanged.

## Model acquisition (none of this is in git)

| Asset | Size | Source | Notes |
|---|---|---|---|
| Base `google/gemma-3-4b-pt` | about 8.6 GB | Hugging Face (gated) | Accept the Gemma licence with the account whose `HF_TOKEN` (read) you use. Downloaded on first start into the data volume; then set `HF_HUB_OFFLINE=1` |
| Adaption LoRA adapter | 238 MB (+ 33 MB tokenizer) | Owner's laptop: `models\adaption\38df1a96\` (export `adaption_gemma_3_4b_pt_recruitshield_final_v2_0_38df1a96.tgz`, sha256 `cadca82a…`) | The folder contains `SHA256SUMS`; the Space start script refuses to serve on a mismatch. Derivative of Gemma: distribute privately only (a private HF model repo for the Space) |
| EMSCAD baseline | 30 MB | `models\baseline\` (`model.joblib`, `model_card.json`) | Regenerate with `python -m recruitshield_ml.emscad.run_all` from the EMSCAD data (`docs/datasets/EMSCAD.md`) |

Copy them from the laptop to a VM (PowerShell, OpenSSH):

```powershell
scp -r models\baseline models\adaption azureuser@<vm-ip>:~/RecruitShield/models/
```

## Minimum infrastructure

| Mode | Minimum | Recommended | Notes |
|---|---|---|---|
| CPU fallback (rules + EMSCAD) | 2 vCPU, 4 GB RAM, 15 GB disk | 2 vCPU, 8 GB | Investigations take about 1 s. Trained model shown as unavailable |
| GPU, evaluated configuration | NVIDIA GPU with bf16 (Ampere or newer), ≥ 8 GB VRAM; 4 vCPU, 16 GB RAM, 50 GB disk | 24 GB-class GPU (A10 / L4) | Measured on the RTX 5050 8 GB: about 3.2–3.45 GiB VRAM, cold load 36–46 s, median 50 s per case |
| GPU without bf16 (e.g. T4 16 GB) | as above | — | Runs with `float16` compute (`RECRUITSHIELD_COMPUTE_DTYPE=auto`). **Not an evaluated configuration**; disclose it |

Candidate offerings (check current regional availability and price yourself; nothing was provisioned):

- **Azure:** an NVads A10 v5 VM, or an NCasT4_v3 VM (T4, fp16 caveat). Use an Ubuntu 22.04/24.04 image with the NVIDIA
  driver and the NVIDIA Container Toolkit.
- **Hugging Face Spaces:** "Nvidia L4" (evaluated dtype), or "Nvidia T4 small" (fp16 caveat); "CPU basic" for the
  fallback.

## A. Azure (or any Linux GPU VM) with Docker Compose

```bash
# on the VM (Ubuntu, NVIDIA driver installed: `nvidia-smi` works)
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 git
# NVIDIA Container Toolkit: follow NVIDIA's install guide for your distribution, then:
sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker
git clone https://github.com/mohammedsuhailrafek28/RecruitShield.git && cd RecruitShield
git checkout feat/stitch-release-ui            # after the owner has pushed it (docs/release/OWNER_COMMANDS.md)
# models: scp from the laptop (above) into ./models/baseline and ./models/adaption/38df1a96
cp deploy/.env.example deploy/.env && nano deploy/.env   # PUBLIC_ORIGIN, RECRUITSHIELD_CLIENT_SALT, HF_TOKEN
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.gpu.yml up -d --build
docker compose -f deploy/docker-compose.yml logs -f backend   # wait for the model preload; first start downloads Gemma
curl -s localhost:8080/api/models/status                      # trained_model.available: true
# once healthy: set HF_HUB_OFFLINE=1 in deploy/.env and `up -d` again
```

CPU fallback on any small VM: `docker compose -f deploy/docker-compose.yml up -d --build`.

HTTPS: use section C (tunnel, no inbound ports) or your own reverse proxy in front of port 8080. Do not open 8080 to
the internet without TLS.

## B. Hugging Face Docker Space

1. **Create a private model repo** (for example `<user>/recruitshield-assets`) and upload `adaption/38df1a96/*` and
   `baseline/*` from the laptop's `models/` folder:

   ```bash
   huggingface-cli upload <user>/recruitshield-assets models/adaption/38df1a96 adaption/38df1a96 --private
   huggingface-cli upload <user>/recruitshield-assets models/baseline baseline
   ```

2. **Create a Space**: SDK Docker; hardware Nvidia L4 (or CPU basic for the fallback). Visibility public for the
   prototype link.

3. **Add Space secrets:**
   - `HF_TOKEN`: read token; the account accepted the Gemma licence and can read the asset repo.
   - `RECRUITSHIELD_ASSET_REPO=<user>/recruitshield-assets`.
   - `RECRUITSHIELD_CLIENT_SALT`: random hex.

4. **Push the project to the Space repo**, with the Space's Dockerfile and README at the root:

   ```bash
   git clone https://huggingface.co/spaces/<user>/recruitshield space && cd space
   rsync -a --exclude .git --exclude node_modules --exclude data --exclude models --exclude legacy --exclude frontend ../RecruitShield/ .
   cp deploy/hf-space/Dockerfile Dockerfile && cp deploy/hf-space/README.md README.md
   git add -A && git commit -m "RecruitShield prototype" && git push
   ```

   For a CPU-only Space, build with `WITH_GPU=0` by editing the `ARG` line. This avoids about 5 GB of CUDA wheels.

5. Open the Space. The status page shows whether the trained model is configured. Without a GPU, or with an adapter
   checksum mismatch, the start script logs the CPU fallback and the UI marks the trained model unavailable.

## C. Cloudflare Tunnel (emergency alternative; no inbound ports, HTTPS by Cloudflare)

- **Named tunnel with the compose stack:** create a tunnel in Cloudflare Zero Trust (Networks → Tunnels) and add a
  public hostname pointing to `http://frontend:3000`. Put the token in `deploy/.env` as `CLOUDFLARE_TUNNEL_TOKEN`, then:

  ```bash
  docker compose -f deploy/docker-compose.yml [-f deploy/docker-compose.gpu.yml] --profile tunnel up -d
  ```

- **From the RTX 5050 laptop (real GPU), fastest path:**

  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\start-release.ps1 -PublicDemo -SelfTest
  cloudflared tunnel --url http://127.0.0.1:3100       # TryCloudflare: prints a random https://<name>.trycloudflare.com URL
  ```

  `-PublicDemo` is required before exposing the laptop. It switches to a separate, fresh database and turns on
  isolation. The quick-tunnel URL changes on every run, and the laptop must stay awake and online. Install `cloudflared`
  from Cloudflare's official download page.

## Environment variables (backend)

| Variable | Default | Meaning |
|---|---|---|
| `RECRUITSHIELD_PUBLIC_DEMO` | `0` (`1` in deploy files) | public-demo isolation and limits (above) |
| `RECRUITSHIELD_PUBLIC_ALLOW_LIVE` | `0` | allow live web lookups in public mode (not recommended) |
| `RECRUITSHIELD_TRUST_PROXY` | `0` | read the client IP from `CF-Connecting-IP` / `X-Forwarded-For` |
| `RECRUITSHIELD_CLIENT_SALT` | random per process | salt for client-key hashes; set it so keys survive restarts |
| `RECRUITSHIELD_RATE_PER_CLIENT_HOUR` / `_PER_IP_HOUR` | 12 / 30 | public-mode rate limits |
| `RECRUITSHIELD_MAX_ACTIVE` | 4 public / 20 local | pending + running cases before 429 |
| `RECRUITSHIELD_RETENTION_DAYS` | 1 in public mode | case retention |
| `RECRUITSHIELD_DB` | `data/recruitshield.sqlite3` (`/data/...` in containers) | SQLite path |
| `RECRUITSHIELD_BASELINE_DIR` | `models/baseline` (`/models/baseline`) | EMSCAD artefact |
| `RECRUITSHIELD_ADAPTION_CHECKPOINT` | unset → trained model unavailable | adapter folder |
| `RECRUITSHIELD_ADAPTION_BASE_MODEL` / `_4BIT` / `_PRELOAD` | — / `1` / `1` | base model id, NF4, load at start |
| `RECRUITSHIELD_PROMPT_FORMAT` / `_JSON_PREFILL` / `_DECODING` | `training_aligned` / `0` / `free` | dev-selected configuration (do not change) |
| `RECRUITSHIELD_MODEL_TIMEOUT_S` | 120 (240 in deploy files) | after this the rules result stands |
| `RECRUITSHIELD_COMPUTE_DTYPE` | `auto` | bf16 where supported (evaluated), fp16 otherwise (not evaluated) |
| `HF_TOKEN`, `HF_HOME`, `HF_HUB_OFFLINE` | — | Gemma download and cache |

Frontend: `RECRUITSHIELD_API_URL` is a **build-time** variable (compose passes `http://backend:8000`; the Space uses
`http://127.0.0.1:8000`).
