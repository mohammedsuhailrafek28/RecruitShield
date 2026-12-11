"""Phase 3A ingestion tests. Downloads here are HAND-MADE TEST FIXTURES built from real V2 rows with trivial,
meaning-preserving rewording ('candidate' -> 'applicant'). They are not Adaption output and are never written to the repo."""

import csv
import json
from pathlib import Path

import pytest

from recruitshield_ml.scenarios import enhancement
from recruitshield_ml.scenarios.enhancement import ingest

ROOT = Path(__file__).resolve().parents[2]
FULL = ROOT / "data" / "scenarios" / "v2" / "dataset_v2_full.jsonl"
pytestmark = pytest.mark.skipif(not FULL.exists(), reason="dataset_v2_full.jsonl not generated (python -m recruitshield_ml.scenarios.generate)")


def _rows():
    rows = [json.loads(x) for x in FULL.read_text(encoding="utf-8").splitlines() if x.strip()]
    paired = {r["family_id"] for r in rows if r["variant"] == "cf"}
    singles = [r for r in rows if r["family_id"] not in paired and "candidate" in r["case_material"]]
    pair_row = next(r for r in rows if r["variant"] == "cf")  # the counterfactual member; its cf_of marks it as paired
    return singles[:12], pair_row


def _reword(t: str) -> str:
    return t.replace("the candidate", "the applicant").replace("The candidate", "The applicant")


def _setup(tmp_path, records, name="dl.jsonl"):
    singles, pair_row = _rows()
    sub = tmp_path / "full.jsonl"
    sub.write_text("".join(json.dumps(r) + "\n" for r in singles + [pair_row]), encoding="utf-8")
    dl = tmp_path / name
    if name.endswith(".csv"):
        with open(dl, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=sorted({k for r in records for k in r}))
            w.writeheader()
            w.writerows(records)
    else:
        dl.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return ingest(dl, full_path=sub, out_dir=tmp_path, report_dir=tmp_path), tmp_path


def _accepted(out_dir):
    return [json.loads(x) for x in (out_dir / "adaption_enhanced_candidates.jsonl").read_text(encoding="utf-8").splitlines() if x]


@pytest.fixture()
def mechanics_only(monkeypatch):
    """The fixtures' rewording is deliberately tiny; these tests check matching mechanics, so lift the
    near-identical threshold that (correctly) refuses to count such rewording as an enhancement."""
    monkeypatch.setattr(enhancement, "NEAR_IDENTICAL", 1.01)


def test_near_identical_rewording_is_not_counted_as_enhancement(tmp_path):
    singles, _ = _rows()
    recs = [{"row_ref": r["example_id"], "original_prompt": r["case_material"], "enhanced_prompt": _reword(r["case_material"])} for r in singles]
    rep, out = _setup(tmp_path, recs)
    assert rep["accepted_before_full_audit"] == 0 and rep["row_outcomes"] == {"near_identical_kept_original": len(singles)}


def test_shuffled_rows_matched_by_row_ref_and_labels_reattached(tmp_path, mechanics_only):
    singles, _ = _rows()
    recs = [{"row_ref": r["example_id"], "original_prompt": r["case_material"], "enhanced_prompt": _reword(r["case_material"]),
             "enhanced_completion": '{"risk_category": "no_major_indicators"}'} for r in singles][::-1]  # reversed order
    rep, out = _setup(tmp_path, recs)
    acc = _accepted(out)
    assert rep["accepted_before_full_audit"] == len(singles) == len(acc)
    by = {r["example_id"]: r for r in singles}
    for a in acc:
        o = by[a["example_id"][:-3]]
        assert a["labels"] == o["labels"]  # labels from the original slots, never from the generated completion
        assert all(sp in a["case_material"] for sp in json.loads(a["response"])["supporting_spans"])
        assert a["provenance"]["adaption_generated"] is True and a["family_id"] == o["family_id"]


def test_renamed_columns_and_csv_are_handled(tmp_path, mechanics_only):
    singles, _ = _rows()
    recs = [{"source_row_ref": r["example_id"], "original_text": r["case_material"], "prompt_enhanced": _reword(r["case_material"])}
            for r in singles]
    rep, _ = _setup(tmp_path, recs, "dl.csv")
    assert rep["format"] == ".csv" and rep["columns_used"]["enhanced"] == "prompt_enhanced"
    assert rep["accepted_before_full_audit"] == len(singles)


def test_ambiguous_conflicting_and_unverifiable_matches_are_rejected(tmp_path):
    singles, _ = _rows()
    a, b, c, d = singles[:4]
    recs = [
        {"row_ref": a["example_id"], "enhanced_prompt": _reword(a["case_material"])},                       # duplicate ref ...
        {"row_ref": a["example_id"], "enhanced_prompt": _reword(a["case_material"]) + " Extra."},           # ... with other text
        {"row_ref": b["example_id"], "original_prompt": c["case_material"], "enhanced_prompt": _reword(b["case_material"])},  # disagree
        {"row_ref": "rsv2-99999-base", "enhanced_prompt": "x"},                                                # unknown ref
        {"row_ref": d["example_id"], "enhanced_prompt": "A recruiter wrote about a job."},                     # anchors missing
        {"enhanced_prompt": _reword(c["case_material"])},                                                       # no identifier
    ]
    rep, out = _setup(tmp_path, recs)
    r = rep["rejections"]
    assert rep["accepted_before_full_audit"] == 0 and _accepted(out) == []
    assert r["ambiguous_multiple_enhancements_for_one_original"] == 2
    assert r["row_ref_and_original_text_disagree"] == 1 and r["unknown_row_ref"] == 1
    assert r["row_ref_not_verified_by_anchors"] == 1 and r["no_identifier"] == 1


def test_leakage_pairs_and_changed_facts_are_rejected(tmp_path, mechanics_only):
    singles, pair_row = _rows()
    a, b, c = singles[:3]
    first_decisive = next(iter(json.loads(c["response"])["supporting_spans"]), None)
    recs = [
        {"row_ref": a["example_id"], "enhanced_prompt": _reword(a["case_material"]) + " (rsv2-00001)"},     # id injected
        {"row_ref": b["example_id"], "enhanced_prompt": _reword(b["case_material"]) + " risk_category: unresolved"},  # label injected
        {"row_ref": pair_row["example_id"], "original_prompt": pair_row["case_material"], "enhanced_prompt": _reword(pair_row["case_material"])},
    ]
    if first_decisive:
        recs.append({"row_ref": c["example_id"], "enhanced_prompt": _reword(c["case_material"].replace(first_decisive, ""))})  # fact removed
    rep, _ = _setup(tmp_path, recs)
    r, fr = rep["rejections"], rep["field_reasons"]["enhanced_prompt"]
    assert rep["accepted_before_full_audit"] == 0
    assert fr.get("metadata_or_label_injected_into_text", 0) + fr.get("conclusion_or_evaluative_language:risk_category", 0) == 2
    assert r["counterfactual_pair_row_not_eligible"] == 1
    if first_decisive:
        assert any(k.startswith(("decisive_fact_lost", "numbers_changed")) for k in fr)
