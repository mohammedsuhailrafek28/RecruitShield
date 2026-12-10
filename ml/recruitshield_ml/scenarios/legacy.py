"""P1: reassess the Phase 2C rows accepted from the original Adaption export against the revised label policy.

    python -m recruitshield_ml.scenarios.legacy

The legacy rows have no evidence slots, so the policy is applied through observable proxies on the canonical input:
  R1 high_risk_indicator  needs a candidate-directed demand sentence in the input
  R2 review_required      needs a contradicted/conflicting dimension and no demand
  R3 no_major_indicators  needs company, vacancy and recruiter identity supported, no demand, no failed check, and either a
                          confirmed mandate or an in-house identity cue
  R4 unresolved           no demand, nothing failed, not enough supported
A row whose stored label disagrees with the rule it must satisfy is rejected (never relabelled). Retained high-risk rows
are capped so the legacy material cannot shift Dataset V2's class balance (P1: "do not let their imbalance distort V2").
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter
from typing import Any

from recruitshield_ml.adaption_data.real_export import demand_sentence

from .audit_v2 import LEAK, OUT_DATA, OUT_REP, _norm, bench_material
from .generate import ROOT

LEGACY = ROOT / "data" / "adaption" / "canonical" / "canonical_train.jsonl"
LEGACY_LINEAGE = ROOT / "data" / "adaption" / "canonical" / "lineage.jsonl"
HIGH_RISK_CAP = 24  # 5% of the 480 high-risk target
# Manual review (Phase 2D) of every row that survived the automated proxies and the cap. Recorded separately from the
# automated checks; rejected rows are not replaced by unreviewed ones.
MANUAL_REJECT = {
    "rfa-0633": "identity labelled supported, but the input only shows a networking-site message and a request to move to another app",
    "rfa-0634": "recruiter writes from a different company than the hiring one; identity labelled supported without evidence",
    "rfa-0716": "identity 'verified via LinkedIn': a networking profile is not verification under the label policy (P1)",
    "rfa-0743-A": "company 'supported' rests on 'email domain is registered to a third party' (heuristic misread of 'registered')",
    "rfa-0859-A": "company 'supported' rests on 'domain is registered to a third party' (heuristic misread of 'registered')",
    "rfa-0352": "company existence labelled supported with no registry or official evidence in the input",
    "rfa-0121-A": "vacancy labelled contradicted from 'broken links to the compliance page', which is not a failed vacancy check",
    "rfa-0204": "uses names of a well-known comic-book character and brand ('Frank Castle', 'Punisher')",
}
IN_HOUSE_CUE = re.compile(r"\b(?:directory|employee|employed by|works at|in-house|internal|HR (?:team|director|department))\b", re.I)
SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def material(instruction: str) -> str:
    m = re.search(r"<case_material>\n(.*?)\n</case_material>", instruction, re.S)
    return m.group(1) if m else instruction


def reassess(row: dict[str, Any]) -> list[str]:
    out = json.loads(row["response"])
    text = material(row["instruction"])
    dims = [out[d] for d in ("company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization")]
    demand = any(demand_sentence(s) for s in SPLIT.split(text) if s.strip())
    failed = any(d in ("contradicted", "conflicting") for d in dims)
    risk = out["risk_category"]
    problems = []
    if risk == "high_risk_indicator" and not demand:
        problems.append("R1_high_risk_without_observable_demand")
    if risk == "review_required" and (demand or not failed):
        problems.append("R2_review_without_failed_check_or_with_demand")
    if risk == "no_major_indicators":
        if demand or failed or dims[:3] != ["supported"] * 3:
            problems.append("R3_no_major_without_three_supported_or_with_failure")
        elif dims[3] != "supported" and not any(IN_HOUSE_CUE.search(s) for s in out["supporting_spans"]):
            problems.append("R3_P5_mandate_not_established_for_non_in_house_recruiter")
    if risk == "unresolved" and (demand or failed):
        problems.append("R4_unresolved_with_demand_or_failure")
    m = LEAK.search(text)
    if m:
        problems.append(f"leakage:{m.group(0).lower()}")
    return problems


def main() -> None:
    rows = [json.loads(x) for x in LEGACY.read_text(encoding="utf-8").splitlines() if x.strip()]
    lineage = {json.loads(x)["example_id"]: json.loads(x) for x in LEGACY_LINEAGE.read_text(encoding="utf-8").splitlines() if x.strip()}
    b_sents, b_grams, _ = bench_material()
    report = []
    for r in rows:
        probs = reassess(r)
        toks = _norm(material(r["instruction"])).split()
        if any(tuple(toks[i:i + 8]) in b_grams for i in range(len(toks) - 7)):
            probs.append("benchmark:8gram_overlap")
        report.append({"example_id": r["example_id"], "risk_category": json.loads(r["response"])["risk_category"], "problems": probs})
    valid = [r for r, rep in zip(rows, report, strict=True) if not rep["problems"]]
    rng = random.Random(2026)
    high = [r for r in valid if json.loads(r["response"])["risk_category"] == "high_risk_indicator"]
    other = [r for r in valid if json.loads(r["response"])["risk_category"] != "high_risk_indicator"]
    fams: dict[str, list[dict[str, Any]]] = {}
    for r in high:  # cap by taking at most one row per scenario family first, for diversity
        fams.setdefault(r.get("scenario_family") or r["example_id"], []).append(r)
    picks = [rng.choice(v) for v in fams.values()]
    rng.shuffle(picks)
    capped = other + picks[:HIGH_RISK_CAP]
    kept = [r for r in capped if r["example_id"] not in MANUAL_REJECT]
    out_rows = []
    for r in kept:
        lin = lineage.get(r["example_id"], {})
        out_rows.append({"example_id": "legacy-" + r["example_id"], "instruction": r["instruction"], "response": r["response"],
                         "labels": {k: v for k, v in json.loads(r["response"]).items() if k in ("risk_category", "company_existence", "vacancy_existence",
                                                                                                    "recruiter_identity", "recruiter_authorization")},
                         "provenance": {"generator": "adaption-invent-a-dataset", "adaption_generated": True, "synthetic": True,
                                        "dataset_id": "f799cb80-38bf-480b-abd9-31074cdad92f", "source_row": lin.get("source_row"),
                                        "record_sha256": lin.get("record_sha256"), "transform": "real_export.py (Phase 2C, corrected Phase 2D rule)",
                                        "reassessed_with": "rs-label-policy-1.0 proxies (legacy.py)"}})
    with open(OUT_DATA / "legacy_supplement.jsonl", "w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {
        "legacy_rows_in": len(rows), "semantically_valid_automated": len(valid), "after_cap_before_manual_review": len(capped),
        "manual_review": {"reviewed": len(capped), "rejected": {k: v for k, v in MANUAL_REJECT.items() if any(r["example_id"] == k for r in capped)}},
        "retained": len(out_rows),
        "retained_by_class": dict(Counter(r["labels"]["risk_category"] for r in out_rows)),
        "valid_high_risk_not_retained_due_to_cap": len(high) - min(len(picks), HIGH_RISK_CAP), "high_risk_cap": HIGH_RISK_CAP,
        "problems": dict(Counter(p.split(":")[0] for rep in report for p in rep["problems"])),
        "in_by_class": dict(Counter(rep["risk_category"] for rep in report)),
        "sha256_legacy_supplement": hashlib.sha256((OUT_DATA / "legacy_supplement.jsonl").read_bytes()).hexdigest(),
        "rows": report,
    }
    OUT_REP.mkdir(parents=True, exist_ok=True)
    (OUT_REP / "legacy_reassessment.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()
