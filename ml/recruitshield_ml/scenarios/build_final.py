"""Build the final training-ready JSONL once the Adaption enhancement export arrives.

    python -m recruitshield_ml.scenarios.build_final <adaption_download.(jsonl|json|csv|parquet)> [--no-legacy]

Steps (all local, deterministic):
 1. ingest + validate the download (enhancement.ingest): match, ignore generated completions, check facts, re-ground quotes
 2. merge: each V2 row is replaced by its accepted enhanced version, otherwise kept as is (all 480 pair rows always kept)
 3. re-run the complete integrity audit (Phase 2C audit + extended checks + counterfactual integrity) on the merged set
 4. append the 22 reviewed legacy rows (already audited in Phase 2D) unless --no-legacy
 5. write data/scenarios/v2/dataset_final_train.jsonl (instruction/response) and reports/adaption/phase3a/final_build.json
Exit code 1 if any gate fails; the previous training file is never overwritten.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from . import audit_v2, enhancement
from .audit_v2 import OUT_DATA

REPORT_DIR = audit_v2.ROOT / "reports" / "adaption" / "phase3a"


def build(download: Path, with_legacy: bool = True) -> int:
    base = [json.loads(x) for x in (OUT_DATA / "dataset_v2_full.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    ing = enhancement.ingest(download)
    cands = {r["example_id"][:-3]: r for r in
             (json.loads(x) for x in (OUT_DATA / "adaption_enhanced_candidates.jsonl").read_text(encoding="utf-8").splitlines() if x.strip())}
    merged = [cands.get(r["example_id"], r) for r in base]
    summary = audit_v2.run(merged, prefix="dataset_final_v2part", report="audit_final")
    kept = [json.loads(x) for x in (OUT_DATA / "dataset_final_v2part_full.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    legacy = [json.loads(x) for x in (OUT_DATA / "legacy_supplement.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] \
        if with_legacy and (OUT_DATA / "legacy_supplement.jsonl").exists() else []
    final = kept + legacy
    labels = Counter(r["labels"]["risk_category"] for r in final)
    pairs_kept = summary["counterfactuals"]["pairs_valid"]
    enhanced_kept = sum(1 for r in kept if r["provenance"].get("adaption_generated"))
    gates = {
        "G01_at_least_1000": len(final) >= 1000,
        "G02_each_class_15pct": all(labels[k] / len(final) >= 0.15 for k in audit_v2.RISKS),
        "G03_G05_audit_gates": all(v["pass"] for v in summary["gates"].values()),
        "pairs_preserved_240": pairs_kept == 240,
        "no_row_lost": len(kept) == len(base),
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DATA / "dataset_final_train.jsonl"
    rep = {"ingest": ing, "rows": {"v2_base": len(base), "enhanced_accepted_after_full_audit": enhanced_kept,
                                   "kept_original_wording": len(kept) - enhanced_kept, "legacy": len(legacy), "final": len(final)},
           "class_distribution": dict(labels), "pairs_valid": pairs_kept, "gates": gates,
           "audit_report": "reports/adaption/phase2d/audit_final.json"}
    if all(gates.values()):
        with open(out, "w", encoding="utf-8") as f:
            for r in final:
                f.write(json.dumps({"instruction": r["instruction"], "response": r["response"]}, ensure_ascii=False) + "\n")
        rep["output"] = {"path": str(out.relative_to(audit_v2.ROOT)), "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
    else:
        rep["output"] = None
    (REPORT_DIR / "final_build.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "ingest"}, indent=1))
    print("ingest rejections:", json.dumps(ing["rejections"]))
    return 0 if all(gates.values()) else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(build(Path(sys.argv[1]), with_legacy="--no-legacy" not in sys.argv))
