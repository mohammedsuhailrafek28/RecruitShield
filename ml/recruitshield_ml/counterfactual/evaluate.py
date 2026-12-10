"""Run the counterfactual suite against the RecruitShield rules + fusion engine (offline).

    python -m recruitshield_ml.counterfactual.evaluate            # writes reports/counterfactual/
    python -m recruitshield_ml.counterfactual.evaluate --export   # also writes instruction/response JSONL
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .suite import Case, build

REPO = Path(__file__).resolve().parents[3]


def run_case(c: Case) -> dict[str, Any]:
    from recruitshield.assessment.pipeline import run_investigation
    from recruitshield.core.schemas import InvestigationRequest

    inv = run_investigation(InvestigationRequest.model_validate(c.request), providers=None)
    dims = {d.dimension.value: d for d in inv.identity}
    checks = {"risk": inv.risk is not None and inv.risk.category in c.expect_risk}
    for dim, allowed in c.expect_dims.items():
        checks[f"dim:{dim}"] = dims[dim].status in allowed
    for dim, n in c.expect_origins.items():
        checks[f"origins:{dim}"] = dims[dim].independent_supporting_origins == n
    return {"case_id": c.case_id, "scenario_id": c.scenario_id, "family": c.family, "role": c.role, "change": c.change,
            "risk": inv.risk.category if inv.risk else None, "expected_risk": sorted(c.expect_risk),
            "dims": {k: v.status for k, v in dims.items()},
            "origins": {k: v.independent_supporting_origins for k, v in dims.items()},
            "checks": checks, "passed": all(checks.values())}


def evaluate() -> dict[str, Any]:
    results = [run_case(c) for c in build()]
    by_sid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in results:
        by_sid[r["scenario_id"]].append(r)
    pair_ok = sum(1 for rs in by_sid.values() if all(r["passed"] for r in rs))
    return {
        "note": "Designed fictional scenarios; a regression/sanity suite for the deterministic engine, not an independent benchmark.",
        "cases": len(results), "cases_passed": sum(r["passed"] for r in results),
        "pairs": len(by_sid), "pairs_fully_consistent": pair_ok, "results": results,
    }


def export_instruction_jsonl(path: Path) -> int:
    rows = 0
    with open(path, "w", encoding="utf-8") as f:
        for c, r in zip(build(), evaluate()["results"], strict=True):
            f.write(json.dumps({"instruction": json.dumps(c.request, ensure_ascii=False), "response": json.dumps({"risk_category": r["risk"], **r["dims"]}),
                                "scenario_id": c.scenario_id, "variant": c.role, "provenance": "synthetic:recruitshield_counterfactual_suite"},
                               ensure_ascii=False) + "\n")
            rows += 1
    return rows


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--export", action="store_true")
    a = ap.parse_args(argv)
    rep = evaluate()
    out = REPO / "reports" / "counterfactual"
    out.mkdir(parents=True, exist_ok=True)
    (out / "suite_results.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    if a.export:
        export_instruction_jsonl(out / "counterfactual_suite.jsonl")
    print(f"cases {rep['cases_passed']}/{rep['cases']} passed; pairs fully consistent {rep['pairs_fully_consistent']}/{rep['pairs']}")
    for r in rep["results"]:
        if not r["passed"]:
            print("FAIL", r["case_id"], r["risk"], {k: v for k, v in r["checks"].items() if not v}, r["dims"], r["origins"])
    return 0 if rep["cases_passed"] == rep["cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
