#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-$PWD/.venv/bin/python}"
echo "== legacy prototype tests"; (cd legacy/phase1_prototype && "$PY" -m unittest -q)
echo "== backend";  (cd backend && "$PY" -m pytest -q && "$PY" -m ruff check . && "$PY" -m mypy recruitshield)
echo "== ml";       (cd ml && "$PY" -m pytest -q && "$PY" -m ruff check . && "$PY" -m mypy recruitshield_ml)
echo "== counterfactual suite"; "$PY" -m recruitshield_ml.counterfactual.evaluate
echo "== frontend"; (cd frontend && npm run lint && npm run typecheck && npm run build)
echo "All checks passed."
