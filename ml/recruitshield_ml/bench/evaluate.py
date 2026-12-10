"""RECRUIT-BENCH v1 evaluator.

    python -m recruitshield_ml.bench.evaluate --label rules-v0.1

Refuses to run if cases.jsonl does not match the frozen SHA-256 in MANIFEST.json.
Results are synthetic-benchmark results and must be reported separately from EMSCAD.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
BENCH = REPO / "benchmark" / "recruit_bench_v1"
OUT = REPO / "reports" / "recruit_bench_v1"
POS = {"supported", "weakly_supported"}
DIMS = ("company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization")
_EVID = re.compile(r"\[(ev_[0-9a-f]{12})\]")


def load_frozen() -> list[dict[str, Any]]:
    raw = (BENCH / "cases.jsonl").read_bytes()
    manifest = json.loads((BENCH / "MANIFEST.json").read_text(encoding="utf-8"))
    if hashlib.sha256(raw).hexdigest() != manifest["sha256"]:
        raise SystemExit("cases.jsonl does not match the frozen MANIFEST hash; refusing to evaluate.")
    return [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]


def run_engine(req: dict[str, Any]) -> Any:
    from recruitshield.assessment.pipeline import run_investigation
    from recruitshield.core.schemas import InvestigationRequest

    return run_investigation(InvestigationRequest.model_validate(req), use_model=False)  # rules-only system


def grounding(inv: Any, req: dict[str, Any]) -> tuple[bool, list[str]]:
    """Every cited evidence id must exist; every quoted signal span must occur in the submitted text."""
    problems: list[str] = []
    ids = {e.evidence_id for e in inv.evidence}
    for line in inv.explanations:
        for eid in _EVID.findall(line):
            if eid not in ids:
                problems.append(f"explanation cites unknown {eid}")
    for d in inv.identity:
        for g in d.origin_groups:
            problems += [f"origin group cites unknown {e}" for e in g.evidence_ids if e not in ids]
    for c in inv.contradictions:
        problems += [f"contradiction cites unknown {e}" for e in c.evidence_ids if e not in ids]
    text = (req.get("job_text") or "") + "\n" + (req.get("recruiter_message") or "")
    for s in inv.signals:
        if s.span is None or s.span.text not in text:
            problems.append(f"signal {s.kind} quote not found in input")
    return not problems, problems


def support_transfer_violation(inv: Any) -> list[str]:
    """Recruiter/authorization supported without any supporting evidence tagged to that dimension."""
    out = []
    for d in inv.identity:
        if d.dimension.value in ("recruiter_identity", "recruiter_authorization") and d.status in POS:
            own = [e for e in inv.evidence if e.dimension == d.dimension and e.stance.value == "supports"]
            if not own:
                out.append(d.dimension.value)
    return out


def score_case(c: dict[str, Any], inv: Any) -> dict[str, Any]:
    gold = c["gold"]
    dims = {d.dimension.value: d for d in inv.identity}
    checks: dict[str, bool] = {"risk": inv.risk is not None and inv.risk.category in gold["risk"]}
    for k, allowed in gold.get("dims", {}).items():
        checks[f"dim:{k}"] = dims[k].status in allowed
    for k, n in gold.get("origins", {}).items():
        checks[f"origins:{k}"] = dims[k].independent_supporting_origins == n
    if gold.get("abstain") is not None:
        checks["abstain"] = bool(inv.risk and inv.risk.abstained) == gold["abstain"]
    grounded, problems = grounding(inv, c["request"])
    return {
        "case_id": c["case_id"], "category": c["category"], "subcategory": c["subcategory"], "pair_id": c["pair_id"], "pair_role": c["pair_role"],
        "risk": inv.risk.category if inv.risk else None, "abstained": bool(inv.risk and inv.risk.abstained),
        "dims": {k: v.status for k, v in dims.items()}, "origins": {k: v.independent_supporting_origins for k, v in dims.items()},
        "checks": checks, "passed": all(checks.values()), "grounded": grounded, "grounding_problems": problems,
        "support_transfer_violations": support_transfer_violation(inv), "gold": gold,
    }


def rate(n: int, d: int) -> dict[str, Any]:
    return {"n": n, "of": d, "rate": round(n / d, 4) if d else None}


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {r["case_id"]: r for r in results}
    cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in results:
        cat[r["category"]].append(r)
    summary: dict[str, Any] = {"overall_case_pass": rate(sum(r["passed"] for r in results), len(results)),
                               "per_category_pass": {k: rate(sum(r["passed"] for r in v), len(v)) for k, v in sorted(cat.items())}}
    inv_pairs = [(r, by_id[r["gold"]["invariant_with"]]) for r in results if r["gold"].get("invariant_with")]
    same = [a["dims"] == b["dims"] and a["origins"] == b["origins"] and a["risk"] == b["risk"] for a, b in inv_pairs]
    copy_pairs = [(a, b) for a, b in inv_pairs if a["category"] == "copied_source"]
    summary["source_duplication_invariance"] = rate(sum(a["dims"] == b["dims"] and a["origins"] == b["origins"] and a["risk"] == b["risk"] for a, b in copy_pairs), len(copy_pairs))
    controls = [r for r in results if r["category"] == "copied_source" and r["pair_role"] == "variant" and not r["gold"].get("invariant_with")]
    summary["independent_sources_not_merged"] = rate(sum(r["checks"].get("origins:vacancy_existence", False) for r in controls), len(controls))
    summary["must_not_change_controls_invariance"] = rate(sum(same[i] for i, (a, _) in enumerate(inv_pairs) if a["category"] == "counterfactual"),
                                                          sum(1 for a, _ in inv_pairs if a["category"] == "counterfactual"))
    imp = cat["recruiter_impersonation"]
    sep = [r for r in imp if r["dims"]["company_existence"] in POS and r["dims"]["vacancy_existence"] in POS]
    summary["identity_separation"] = rate(sum(r["dims"]["recruiter_identity"] not in POS and r["dims"]["recruiter_authorization"] not in POS for r in sep), len(sep))
    summary["impersonation_never_no_major"] = rate(sum(r["risk"] != "no_major_indicators_observed" for r in imp), len(imp))
    summary["support_transfer_violations_any_case"] = sum(bool(r["support_transfer_violations"]) for r in results)
    mis = cat["missing_evidence"]
    summary["abstention_on_missing_evidence"] = rate(sum(r["abstained"] for r in mis), len(mis))
    summary["fraud_verdict_on_missing_evidence"] = rate(sum(r["risk"] == "high_risk_indicators" for r in mis), len(mis))
    full = [r for r in results if r["gold"].get("dims") and all(set(r["gold"]["dims"].get(d, [])) == POS for d in DIMS)]
    summary["false_abstention_on_fully_corroborated"] = rate(sum(r["abstained"] for r in full), len(full))
    answered = [r for r in results if not r["abstained"]]
    summary["selective_risk_accuracy_on_answered"] = rate(sum(r["checks"]["risk"] for r in answered), len(answered))
    summary["coverage"] = rate(len(answered), len(results))
    cf_pairs = defaultdict(list)
    for r in cat["counterfactual"]:
        cf_pairs[r["pair_id"]].append(r)
    summary["counterfactual_pair_consistency"] = rate(sum(all(x["passed"] for x in v) for v in cf_pairs.values()), len(cf_pairs))
    summary["explanation_grounding"] = rate(sum(r["grounded"] for r in results), len(results))
    hn = cat["hard_negative"]
    summary["hard_negative_false_escalation"] = rate(sum(r["risk"] in ("high_risk_indicators", "review_required") for r in hn), len(hn))
    uns = cat["unseen_mechanism"]
    summary["unseen_flagged_high_or_review"] = rate(sum(r["risk"] in ("high_risk_indicators", "review_required") for r in uns), len(uns))
    summary["unseen_flagged_high"] = rate(sum(r["risk"] == "high_risk_indicators" for r in uns), len(uns))
    con = cat["conflicting_evidence"]
    summary["conflict_surfaced"] = rate(sum(r["passed"] for r in con), len(con))
    return summary


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True, help="system label, e.g. rules-v0.1")
    a = ap.parse_args(argv)
    cases = load_frozen()
    results = [score_case(c, run_engine(c["request"])) for c in cases]
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = "unknown"
    manifest = json.loads((BENCH / "MANIFEST.json").read_text(encoding="utf-8"))
    report = {"benchmark": manifest["version"], "benchmark_sha256": manifest["sha256"], "system": a.label, "code_commit": commit,
              "note": "Synthetic, fictional benchmark authored by the system's developer. Not comparable to EMSCAD results.",
              "summary": summarize(results), "failures": [r for r in results if not r["passed"] or not r["grounded"]]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{a.label}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
