"""Read-only retrieval of a finished Adaption dataset (status + download; no credits spent on training).

Verified SDK calls (adaption>=0.7.0, introspected 0.21.0):
    client.datasets.get_status(dataset_id) -> .status, .row_count, .error_data
    client.datasets.download(dataset_id, file_format="jsonl").write_to_file(path)

Usage:
    set ADAPTION_API_KEY=...            (Windows)  /  export ADAPTION_API_KEY=...  (macOS/Linux)
    python -m recruitshield_ml.adaption_data.fetch --dataset-id <ID>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone

from .validate import OUT_DIR


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-id", required=True)
    ap.add_argument("--format", default="jsonl", choices=["jsonl", "json", "csv", "parquet"])
    a = ap.parse_args(argv)
    if not os.environ.get("ADAPTION_API_KEY"):
        print("ADAPTION_API_KEY is not set; nothing fetched.")
        return 2
    from adaption import Adaption

    client = Adaption()
    st = client.datasets.get_status(a.dataset_id)
    print(f"status={st.status} row_count={st.row_count}")
    if st.status != "succeeded":
        print("Dataset is not finished yet; try again later.")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"recruitment_fraud_assessment.{a.format}"
    client.datasets.download(a.dataset_id, file_format=a.format).write_to_file(out)
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    (OUT_DIR / "PROVENANCE.json").write_text(json.dumps({
        "dataset_id": a.dataset_id, "name": "recruitment_fraud_assessment", "file": out.name, "sha256": sha,
        "row_count_reported": st.row_count, "provenance": "synthetic (Adaption Adaptive Data)",
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, indent=2), encoding="utf-8")
    print(f"Saved {out} sha256={sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
