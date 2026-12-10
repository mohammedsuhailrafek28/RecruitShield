"""Price an augmentation WITHOUT running it (no credits spent).

Verified in the official SDK (adaption 0.21.0, DatasetAugmentParams): with
`estimate=True` the API "validates the request and returns the estimated credit
cost without starting a run or creating a dataset". Omitting row counts returns
the recommended fill as a quote.

    python -m recruitshield_ml.adaption_data.estimate --dataset-id <ID> [--domain-rows N] [--general-rows N]
"""

from __future__ import annotations

import argparse
import json
import os


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-id", required=True)
    ap.add_argument("--domain-rows", type=int)
    ap.add_argument("--general-rows", type=int)
    a = ap.parse_args(argv)
    if not os.environ.get("ADAPTION_API_KEY"):
        print("ADAPTION_API_KEY is not set; nothing requested.")
        return 2
    from adaption import Adaption

    kwargs: dict[str, object] = {"estimate": True}
    if a.domain_rows is not None:
        kwargs["domain_rows"] = a.domain_rows
    if a.general_rows is not None:
        kwargs["general_rows"] = a.general_rows
    res = Adaption().datasets.augment(a.dataset_id, **kwargs)
    if not getattr(res, "estimate", False):
        print("WARNING: the API did not confirm this was an estimate-only request.")
    print(json.dumps({"estimate": res.estimate, "domain_rows": res.domain_rows, "general_rows": res.general_rows,
                      "estimated_credits_consumed": res.estimated_credits_consumed, "dataset_id": res.dataset_id}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
