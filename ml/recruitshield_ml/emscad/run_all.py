"""End-to-end, reproducible EMSCAD pipeline: verify -> audit -> split -> baselines.

Usage (after registering the CSV with `python -m recruitshield_ml.emscad.data`):
    python -m recruitshield_ml.emscad.run_all
"""

from __future__ import annotations

import json
import sys

from . import audit, baselines, splits
from .data import MANIFEST, load, locate


def main() -> int:
    path = locate()
    if path is None:
        print("BLOCKED: EMSCAD is not registered. See docs/datasets/EMSCAD.md for acquisition steps. No metrics were produced.", file=sys.stderr)
        return 2
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    df = load(path)
    rep = audit.audit(df, manifest["sha256"])
    audit.write(rep)
    assign, srep = splits.make_splits(df)
    splits.write(assign, srep)
    if not srep["leakage_checks"]["passed"]:
        print("Leakage checks failed; refusing to train.", json.dumps(srep["leakage_checks"]), file=sys.stderr)
        return 3
    res = baselines.run(df, assign, manifest["sha256"])
    diag = baselines.leakage_diagnostic(df, assign)
    print("leakage diagnostic:", json.dumps({k: diag[k] for k in ("delta_test_pr_auc_random_minus_grouped", "delta_test_f1_random_minus_grouped",
                                                                  "random_test_rows_with_group_mate_in_train", "random_test_rows")}))
    print(json.dumps({k: {s: v[s] for s in ("validation", "test")} for k, v in res["models"].items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
