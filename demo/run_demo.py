"""Run the fictional demonstration cases through the real pipeline, offline, and record what actually happens.

    python demo/run_demo.py            # writes reports/demo/demo_results.json and prints a summary

No network is used (live_providers is false in every case). The model channel is whatever is configured: with no
checkpoint it reports the trained model as not available, and the rules decide. Nothing is presented as live verification.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from recruitshield.assessment.pipeline import run_investigation  # noqa: E402
from recruitshield.core.schemas import InvestigationRequest  # noqa: E402


def main() -> int:
    out = []
    for f in sorted((ROOT / "demo" / "cases").glob("*.json")):
        case = json.loads(f.read_text(encoding="utf-8"))
        inv = run_investigation(InvestigationRequest(**case["request"]), investigation_id=case["id"])
        ident = {d.dimension.value: f"{d.status} ({d.raw_observations} obs -> {d.independent_supporting_origins + d.independent_contradicting_origins} origins)"
                 for d in inv.identity}
        exp = case["expected"]["risk_category"]
        out.append({"case": case["id"], "status": inv.status, "risk": inv.risk.category, "expected": exp,
                    "matches_expectation": None if exp == "pending_trained_model" else inv.risk.category == exp,
                    "decided_by": inv.risk.decided_by, "identity": ident, "contradictions": [c.kind for c in inv.contradictions],
                    "signals": [s.kind for s in inv.signals], "salary": inv.salary.status if inv.salary else None,
                    "model_channels": {m.inference_mode: ("available" if m.available else "not available") for m in inv.models}})
    dest = ROOT / "reports" / "demo"
    dest.mkdir(parents=True, exist_ok=True)
    meta = {"mock_mode": os.environ.get("RECRUITSHIELD_ADAPTION_MOCK"), "checkpoint": bool(os.environ.get("RECRUITSHIELD_ADAPTION_CHECKPOINT"))}
    (dest / "demo_results.json").write_text(json.dumps({"environment": meta, "results": out}, indent=1), encoding="utf-8")
    for r in out:
        flag = {True: "OK ", False: "DIFF", None: "PEND"}[r["matches_expectation"]]
        print(f"[{flag}] {r['case']}: {r['risk']} (expected {r['expected']}) | {r['identity']} | signals={r['signals']} | salary={r['salary']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
