#!/usr/bin/env bash
# Hugging Face Space entrypoint. Secrets (Space settings): HF_TOKEN (Gemma licence accepted), RECRUITSHIELD_ASSET_REPO
# (private model repo holding adaption/38df1a96/* and baseline/*), RECRUITSHIELD_CLIENT_SALT.
set -euo pipefail
DATA="${SPACE_DATA:-/data}"; [ -w "$DATA" ] || DATA=/tmp/rsdata          # /data only with persistent storage
mkdir -p "$DATA/models" "$DATA/hf"
export HF_HOME="$DATA/hf" RECRUITSHIELD_DB="$DATA/recruitshield.sqlite3" RECRUITSHIELD_BASELINE_DIR="$DATA/models/baseline"

if [ -n "${RECRUITSHIELD_ASSET_REPO:-}" ] && [ ! -f "$DATA/models/adaption/38df1a96/adapter_model.safetensors" ]; then
  python - <<'PY'
import os
from huggingface_hub import snapshot_download
snapshot_download(os.environ["RECRUITSHIELD_ASSET_REPO"], repo_type="model", local_dir=os.environ["RECRUITSHIELD_BASELINE_DIR"].rsplit("/", 1)[0],
                  token=os.environ.get("HF_TOKEN"), allow_patterns=["adaption/38df1a96/*", "baseline/*"])
PY
fi
ADIR="$DATA/models/adaption/38df1a96"
if [ -f "$ADIR/SHA256SUMS" ] && python -c "import torch,sys;sys.exit(0 if torch.cuda.is_available() else 1)" 2>/dev/null; then
  (cd "$ADIR" && sha256sum -c --quiet SHA256SUMS) || { echo "Adapter checksum mismatch: refusing to serve it" >&2; ADIR=""; }
  if [ -n "$ADIR" ]; then
    export RECRUITSHIELD_ADAPTION_CHECKPOINT="$ADIR" RECRUITSHIELD_ADAPTION_BASE_MODEL=google/gemma-3-4b-pt RECRUITSHIELD_ADAPTION_4BIT=1 \
           RECRUITSHIELD_ADAPTION_PRELOAD=1 RECRUITSHIELD_PROMPT_FORMAT=training_aligned RECRUITSHIELD_JSON_PREFILL=0 \
           RECRUITSHIELD_DECODING=free RECRUITSHIELD_MODEL_TIMEOUT_S=240 RECRUITSHIELD_COMPUTE_DTYPE=auto
  fi
else
  echo "No GPU or no adapter: CPU fallback (rules + EMSCAD); the trained-model channel will report itself unavailable."
fi

cd /app/backend
uvicorn recruitshield.api.main:app --host 127.0.0.1 --port 8000 --workers 1 &
cd /app/web
exec npx --no-install next start -p 7860 -H 0.0.0.0
