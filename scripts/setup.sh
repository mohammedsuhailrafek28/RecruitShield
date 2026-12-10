#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e "backend[dev,ml]" -e "ml[dev]"
(cd frontend && npm ci --no-audit --no-fund)
echo "Setup complete. Run scripts/run-backend.sh and scripts/run-frontend.sh in two terminals."
