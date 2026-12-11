"""Read-only: record the AutoScientist run(s) for the final dataset (run id, iterations, best win rate, best hyperparameters).

    .venv\\Scripts\\python scripts\\adaption_run_info.py

Uses only ``autoscientist.list`` (GET). It never creates, cancels or downloads anything and spends no credits.
Needs ADAPTION_API_KEY in this terminal only (see docs/ops/ADAPTION_UPLOAD.md); the key is never printed or written.
Output: reports/adaption/phase4/run_info.json
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET_ID = "043ad70a-a9f0-40c9-8d05-c36c559609b6"
OUT = ROOT / "reports" / "adaption" / "phase4" / "run_info.json"


def main() -> int:
    if not os.environ.get("ADAPTION_API_KEY"):
        raise SystemExit("STOP: ADAPTION_API_KEY is not set in this terminal (session-only; see docs/ops/ADAPTION_UPLOAD.md).")
    import adaption
    from adaption import Adaption

    c = Adaption()
    runs = []
    for r in c.autoscientist.list(dataset_id=DATASET_ID, limit=100):
        d = r.model_dump(mode="json")
        runs.append({k: d.get(k) for k in ("id", "dataset_id", "model", "status", "created_at", "completed_at", "iterations_completed", "max_iterations",
                                           "target_win_rate", "best_win_rate", "training_method", "best_hyperparams", "column_mapping", "download_available",
                                           "error")})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"sdk_version": adaption.__version__, "dataset_id": DATASET_ID, "runs": runs}, indent=2), encoding="utf-8")
    for r in runs:
        print(f"{r['id']}  {r['status']}  iterations {r['iterations_completed']}/{r['max_iterations']}  best_win_rate {r['best_win_rate']}")
        print(f"  best_hyperparams: {json.dumps(r['best_hyperparams'])}")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
