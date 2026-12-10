import json

from recruitshield_ml.adaption_data.validate import check_pairs_within_partition, group_split, load_rows, validate


def row(sid, prompt, risk, recruiter="unverified", spans=("pay a deposit",), prov="synthetic"):
    target = {"scenario_id": sid, "risk_category": risk, "provenance": prov,
              "identity": {"company_existence": "supported", "vacancy_existence": "supported", "recruiter_identity": recruiter, "recruiter_authorization": "unresolved"},
              "supporting_spans": list(spans)}
    return {"instruction": prompt, "response": "```json\n" + json.dumps(target) + "\n```"}


BASE = "Fictional recruiter from Lumen Ridge Labs asks the candidate to pay a deposit before the interview for the analyst role."


def test_valid_pair_counts_as_minimal_counterfactual():
    rows = [row("s1", BASE, "high_risk_indicator"),
            row("s1", BASE.replace("pay a deposit", "attend a call"), "review_required", spans=("attend a call",))]
    norm, rep = validate(rows)
    assert rep["parse_rate"] == 1.0
    assert rep["counterfactual_pairs"]["minimal_pairs"] == 1
    assert "span_not_found_in_prompt" not in rep["issues"]
    assert rep["meets_autoscientist_sft_minimum_rows"] is False


def test_detects_problems():
    rows = [row("s2", BASE, "fraud"),  # invalid label
            row("s2", BASE, "high_risk_indicator"),  # identical prompt in pair
            row("s3", "Google is hiring; pay a deposit.", "high_risk_indicator", prov="real"),
            {"instruction": "x", "response": "not json"},
            row("s4", BASE, "unresolved", spans=("text that is absent",))]
    _, rep = validate(rows)
    iss = rep["issues"]
    assert iss["invalid_or_missing_risk_label"]["count"] == 1
    assert iss["possible_real_entity_mentioned"]["count"] == 1
    assert iss["synthetic_provenance_not_labelled"]["count"] == 1
    assert iss["response_not_json"]["count"] == 1
    assert iss["span_not_found_in_prompt"]["count"] == 1
    assert rep["counterfactual_pairs"]["pairs_identical_prompt"] == 1
    assert rep["exact_duplicate_prompts"] >= 1


def test_group_split_keeps_pairs_together():
    rows = [row(f"s{i // 2}", BASE + f" v{i}", "review_required") for i in range(200)]
    norm, _ = validate(rows)
    assign = group_split(norm)
    assert check_pairs_within_partition(norm, assign) == 0
    assert set(assign.values()) == {"train", "validation", "test"}
    assert group_split(norm) == assign  # deterministic


def test_load_formats(tmp_path):
    p = tmp_path / "d.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in [row("a", BASE, "unresolved")]))
    assert len(load_rows(p)) == 1
