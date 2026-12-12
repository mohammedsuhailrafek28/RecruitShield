#!/usr/bin/env bash
# Starts the Stitch release frontend against the FastAPI backend on 127.0.0.1:8000.
#   scripts/run-frontend-stitch.sh          # development server on :3100
#   scripts/run-frontend-stitch.sh --prod   # production build + start (recommended for demos)
set -euo pipefail
cd "$(dirname "$0")/../frontend-stitch"
PORT="${PORT:-3100}"
[ -d node_modules ] || npm ci
if [ "${1:-}" = "--prod" ]; then npm run build && exec npx next start -p "$PORT"; else exec npx next dev -p "$PORT"; fi
