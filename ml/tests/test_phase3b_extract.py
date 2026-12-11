"""Phase 3B: extraction of case text from Adaption adapt output, and the stricter equivalence checks.
Snippets are short hand-written examples shaped like the real export's structure (task scaffolding, persona-driven
assessments, judgement labels); the last test runs invariants on the real export when it is present locally."""

import json
from pathlib import Path

import pytest

from recruitshield_ml.scenarios.adaption_extract import extract_case
from recruitshield_ml.scenarios.enhancement import _anchor_present, phase3b_checks

ROOT = Path(__file__).resolve().parents[2]
EXPORT = ROOT / "data" / "adaption" / "enhanced" / "job_scam_detection_samples.jsonl"
FULL = ROOT / "data" / "scenarios" / "v2" / "dataset_v2_full.jsonl"


def test_scaffolding_is_stripped_and_case_kept():
    field = ("Analyze the following scenario to identify potential red flags.\n\n### Scenario Context\nA candidate applied for a QA role.\n\n"
             "### Candidate's Findings\n- The registry lists Velquor Ltd as active.\n\n### Task Requirements\n1. **Risk Assessment**: rate it.\n"
             "2. Recommend next steps for the candidate.")
    text, why, removed = extract_case(field)
    assert why == "ok" and "registry lists Velquor Ltd as active" in text
    assert "Analyze" not in text and "Risk Assessment" not in text and "Recommend" not in text and "#" not in text


@pytest.mark.parametrize("field", [
    "### Scenario Details\n- The fee is £20.\n\n### Final Verdict\nThis is a scam.",
    "### Scenario Details\n- The fee is £20.\n\n## Identified Red Flags\n- Upfront fee.",
    "- Salary Anomaly: The salary is £90,000 a year.",
    "- Urgency Tactics: Reply requested within hours.",
    "- Advert Consistency: Identical copies appear on three boards.",
    "- Contradiction: HR says nobody of that name works there.",
    "The offer appears to be legitimate.",
])
def test_generated_assessments_and_judgement_labels_are_rejected(field):
    assert extract_case(field)[0] is None


def test_salary_period_must_survive_but_wording_may_change():
    assert _anchor_present("salary_text", "AED 21,840 a month", "pays AED 21,840 per month")
    assert not _anchor_present("salary_text", "AED 21,840 a month", "pays AED 21,840.")
    assert not _anchor_present("salary_text", "£32,000 a year", "£32,500 annually")


@pytest.mark.skipif(not FULL.exists(), reason="dataset_v2_full.jsonl not generated")
def test_phase3b_checks_numbers_negation_affiliation():
    rows = [json.loads(x) for x in FULL.read_text(encoding="utf-8").splitlines() if x]
    r = next(x for x in rows if x["labels"]["recruiter_identity"] == "unresolved" and x["entities"]["recruiter"] in x["case_material"]
             and x["entities"]["company"] in x["case_material"])
    t = r["case_material"]
    assert phase3b_checks(r, t, {}) == []
    assert "numbers_changed" in phase3b_checks(r, t + " It was posted 99 days ago.", {})
    e = r["entities"]
    asserted = t + f" {e['recruiter']}, representing {e['company']}, followed up."
    assert "uncertainty_changed:recruiter_affiliation_asserted" in phase3b_checks(r, asserted, {})


@pytest.mark.skipif(not (EXPORT.exists() and FULL.exists()), reason="real Adaption export not present locally")
def test_real_export_invariants(tmp_path):
    from recruitshield_ml.scenarios.enhancement import ingest

    rep = ingest(EXPORT, out_dir=tmp_path, report_dir=tmp_path)
    assert rep["download_rows"] == 1120 and rep["columns_used"]["row_ref"] == "row_ref"
    assert sum(rep["row_outcomes"].values()) == 1120  # every record matched to exactly one original and decided
    acc = [json.loads(x) for x in (tmp_path / "adaption_enhanced_candidates.jsonl").read_text(encoding="utf-8").splitlines() if x]
    for a in acc:
        assert a["variant"] == "base" and a["provenance"]["adaption_generated"] is True
        assert a["provenance"]["word_similarity_to_original"] <= 0.95  # stored rounded to 3 decimals; raw value < 0.95
        assert all(sp in a["case_material"] for sp in json.loads(a["response"])["supporting_spans"])
        assert extract_case(a["case_material"])[1] == "ok"  # no scaffolding or judgement language survived
