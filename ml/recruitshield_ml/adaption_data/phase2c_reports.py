"""Write the committable Phase 2C artefacts from data/adaption/canonical (which stays gitignored because it holds
dataset text): audit results, a text-free rejected-record report, and a lineage/hash manifest.
    python -m recruitshield_ml.adaption_data.phase2c_reports"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "data" / "adaption" / "canonical"
OUT = ROOT / "reports" / "adaption" / "phase2c"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    audit = json.loads((SRC / "audit_report.json").read_text(encoding="utf-8"))
    (OUT / "audit_results.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")

    rej = [json.loads(line) for line in (SRC / "rejected.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    entries = [{"source_row": r["source_row"], "example_id": r.get("example_id"), "record_sha256": r["record_sha256"],
                "reasons": r.get("all_reasons", [r["reason"]])} for r in rej]
    by_reason: Counter[str] = Counter()
    rows_by_reason: dict[str, set[int]] = {}
    for e in entries:
        for reason in e["reasons"]:
            key = reason.split(":")[0]
            by_reason[key] += 1
            rows_by_reason.setdefault(key, set()).add(e["source_row"])
    kept_rows = {json.loads(line)["source_row"] for line in (SRC / "lineage.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()}
    rejected_rows = {e["source_row"] for e in entries}
    (OUT / "rejected_records.json").write_text(json.dumps({
        "note": "Reasons overlap; an example can fail several checks. A source row can contribute some examples and lose others.",
        "rejected_example_or_row_entries": len(entries),
        "unique_source_rows_with_any_rejection": len(rejected_rows),
        "source_rows_with_no_canonical_example": len(set(range(audit["records"])) - kept_rows),
        "entries_by_reason_overlapping": dict(by_reason.most_common()),
        "unique_rows_by_reason_overlapping": {k: len(v) for k, v in sorted(rows_by_reason.items(), key=lambda kv: -len(kv[1]))},
        "entries": entries}, indent=1), encoding="utf-8")

    lineage = [json.loads(line) for line in (SRC / "lineage.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    (OUT / "lineage_manifest.json").write_text(json.dumps({
        "source": audit["source"],
        "outputs_sha256": {p.name: sha(p) for p in sorted(SRC.glob("*")) if p.is_file()},
        "transform": "ml/recruitshield_ml/adaption_data/real_export.py",
        "contract": "rs-contract-1.1 (backend/recruitshield/adaption/contract.py)",
        "examples": [{k: e[k] for k in ("example_id", "source_row", "record_sha256", "scenario_family", "variation", "input_mode",
                                        "label_mapping", "overall_risk_source", "span_grounding")} | {"removed_segments": len(e["removed_from_input"])}
                     for e in lineage]}, indent=1), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
