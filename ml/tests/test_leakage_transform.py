"""Target-leakage detection and inference-aligned transformation (constructed rows, fictional entities)."""

import json

from recruitshield.adaption.contract import extract_json, validate_output

from recruitshield_ml.adaption_data.audit import audit
from recruitshield_ml.adaption_data.leakage import changed_regions, pair_flags, row_flags
from recruitshield_ml.adaption_data.transform import transform

CASE_MSG = "Hi, I am Leela from Saffronwave Logistics HR. Please pay a refundable onboarding deposit of Rs 2,400 to confirm your joining date."


def resp(risk, spans, extra=None, rec="contradicted"):
    t = {"risk_category": risk, "company_existence": "supported", "vacancy_existence": "unresolved", "recruiter_identity": rec,
         "recruiter_authorization": "unresolved", "supporting_spans": spans, "provenance": "synthetic"}
    t.update(extra or {})
    return json.dumps(t)


def test_row_flags_detect_each_leak():
    f = row_flags("Ground truth: fraudulent. Expected assessment: high_risk_indicator. " + CASE_MSG, ["pay a refundable onboarding deposit"])
    assert "L1_embedded_ground_truth" in f and "L2_explicit_expected_category" in f and "L5_span_not_in_input" not in f
    assert "L3_generation_task" in row_flags("Generate a fictional recruitment scenario where a recruiter impersonates HR.", [])
    assert "L6_synthetic_evidence_as_retrieved" in row_flags("The official careers page confirms the vacancy. " + CASE_MSG, [])
    assert "L5_span_not_in_input" in row_flags(CASE_MSG, ["send your OTP"])
    assert "recruiter_identity" in str(row_flags("recruiter_identity: contradicted. " + CASE_MSG, []))


def test_option_list_is_not_a_label():
    f = row_flags("Return risk_category as one of high_risk_indicator, review_required or unresolved. " + CASE_MSG, [])
    assert "L2_explicit_expected_category" not in f and "L1_embedded_ground_truth" not in f


def test_counterfactual_multiple_changes_detected():
    a = "Recruiter uses company email. No fee is requested. Vacancy listed on the careers page."
    one = a.replace("No fee is requested.", "A fee of Rs 500 is requested.")
    two = one.replace("company email", "gmail address")
    assert len(changed_regions(a, one)) == 1 and "L4_multiple_causal_changes" not in pair_flags(a, one)
    assert "L4_multiple_causal_changes" in pair_flags(a, two)


def test_transform_strips_labels_rebuilds_generation_rows_and_never_invents(tmp_path):
    rows = [
        # 1) leaky assessment prompt -> label sentences removed
        {"instruction": "Ground truth: fraudulent. Expected assessment: high_risk_indicator.\n" + CASE_MSG,
         "response": resp("high_risk_indicator", ["pay a refundable onboarding deposit of Rs 2,400"], {"scenario_id": "s1"})},
        # 2) generation prompt whose response carries an observable case -> rebuilt from the case fields only
        {"instruction": "Generate a fictional counterfactual scenario of recruiter impersonation with label high_risk_indicator.",
         "response": resp("high_risk_indicator", ["pay a refundable onboarding deposit of Rs 2,400"],
                          {"scenario_id": "s1", "recruitment_message": CASE_MSG, "evidence": [{"source": "careers page", "stance": "supports", "label": "fraud"}]})},
        # 3) generation prompt with no observable case -> rejected (nothing invented)
        {"instruction": "Create a synthetic example of a fake job offer.", "response": resp("high_risk_indicator", ["fake job"], {"scenario_id": "s2"})},
        # 4) high risk whose only span is not in the input -> rejected
        {"instruction": "Hello from Saffronwave HR, please join the call at 4 pm to discuss the analyst opening and next steps.",
         "response": resp("high_risk_indicator", ["send your OTP"], {"scenario_id": "s3"})},
        # 5) clean unresolved row survives
        {"instruction": "Hello from Saffronwave HR, please join the call at 4 pm to discuss the analyst opening and next steps.",
         "response": resp("unresolved", [], {"scenario_id": "s4"}, rec="unverified")},
    ]
    src = tmp_path / "export.jsonl"
    src.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    before = src.read_bytes()
    rep = transform(src, tmp_path / "aligned")
    assert src.read_bytes() == before and rep["source_unmodified"]
    acc = [json.loads(x) for x in (tmp_path / "aligned" / "accepted.jsonl").read_text().splitlines()]
    assert {a["source_row"] for a in acc} == {0, 1, 4}
    rr = rep["rejection_reasons"]
    assert rr["generation_without_observable_case"] == 1 and rr["high_risk_without_grounded_span_after_transformation"] == 1
    for a in acc:
        assert "Ground truth" not in a["instruction"] and "Expected assessment" not in a["instruction"] and "Generate" not in a["instruction"]
        out = json.loads(a["response"])
        assert validate_output(out) == []
        assert all(s.lower() in a["instruction"].lower() for s in out["supporting_spans"])
        assert out["uncertainty"]
    rebuilt = next(a for a in acc if a["source_row"] == 1)
    assert "reported, not independently retrieved" in rebuilt["instruction"] and "fraud" not in rebuilt["instruction"].split("<evidence")[0].split("Evidence described")[1]
    assert rep["shortfall_rows"] == 1000 - 3


def test_audit_rejects_leaky_rows(tmp_path):
    rows = [{"instruction": "Ground truth label: scam. " + CASE_MSG, "response": resp("high_risk_indicator", ["pay a refundable onboarding deposit"], {"scenario_id": "a"})},
            {"instruction": "Write a fictional scenario about a fake recruiter.", "response": resp("unresolved", [], {"scenario_id": "b"})}]
    src = tmp_path / "x.jsonl"
    src.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    rep, acc, _ = audit(src)
    assert not acc and rep["target_leakage"]["L1_embedded_ground_truth"] == 1 and rep["target_leakage"]["L3_generation_task"] == 1


def test_contract_parser_and_validator():
    obj = extract_json('```json\n{"risk_category":"review_required","company_existence":"supported","vacancy_existence":"unresolved",'
                       '"recruiter_identity":"unresolved","recruiter_authorization":"unresolved","supporting_spans":[],"explanation":"x","uncertainty":"high"}\n```')
    assert validate_output(obj) == []
    assert validate_output({"risk_category": "fraud"})[0].startswith("missing")
