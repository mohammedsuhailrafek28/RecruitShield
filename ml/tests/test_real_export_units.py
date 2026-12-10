"""Regression tests for the real-export canonicaliser, using short excerpts quoted from the actual Adaption
export (recruitment_fraud_assessment.jsonl, sha256 23fd8fc7…). The export itself is not committed."""

import json

import pytest

from recruitshield_ml.adaption_data.real_export import (
    clean_text,
    extract_units,
    ground,
    map_status,
    multi_variable,
    parse_completion,
    risk_from_tags,
    split_variations,
)

LOG003 = ("As a senior HR strategist for global logistics firms, assess a potential recruitment fraud case targeting early-career leaders for "
          "'Atlanta Supply Chain Innovations.' The evidence comprises a job posting on a generic board, a recruiter's direct message demanding a $150 "
          "'assessment fee,' and a duplicated listing found under a different company name ('Global Freight Solutions'). Counterfactual Pair ID: LOG-003. "
          "Variation A (Original): The recruiter's identity cannot be verified via corporate directory, and the 'assessment fee' is demanded before any interview. "
          "Variation B (Modified): The recruiter is verified as a senior TA lead via the company's official domain email, and the 'fee' is revealed to be a "
          "misunderstanding of a legitimate background check paid directly to a third-party vendor, not the recruiter. For both variations, generate independent "
          "verification labels for company existence, vacancy existence, recruiter identity, and recruiter authorization.")


def test_fence_variants_reproduce_reported_counts_logic():
    assert parse_completion('```json\n{"a": 1}\n```')[1] == "json_fenced"
    assert parse_completion('```jsonl\n{"a": 1}\n```')[0] == {"a": 1}  # the two rows that explain 961 vs 959
    assert parse_completion('{"a": 1}\n{"b": 2}')[1] == "jsonl_multi_object"
    assert parse_completion("not json")[0] is None


def test_split_and_clean_log003():
    shared, segs = split_variations(LOG003)
    assert [v for v, _ in segs] == ["A", "B"]
    clean, removed = clean_text(shared)
    assert "senior HR strategist" not in clean and "LOG-003" not in clean
    assert "demanding a $150 'assessment fee,'" in clean
    assert any(r.startswith(("role_play", "instruction", "task_framing")) for r in removed)
    seg_b, rem_b = clean_text(segs[1][1])
    assert "generate" not in seg_b.lower() and "verified as a senior TA lead" in seg_b
    assert multi_variable(segs[1][1])  # recruiter verification AND fee reinterpretation change together


@pytest.mark.parametrize("raw,expected", [
    (True, ("supported", "boolean_true")), (False, ("unresolved", "boolean_false_not_established")), ("False", ("unresolved", "boolean_false_not_established")),
    ("Unverified", ("unresolved", "exact")), ("Unauthorized", ("contradicted", "exact")), ("impersonator", ("contradicted", "exact")),
    ("suspicious", ("unresolved", "hedged_negative_to_unresolved")), ("plausible", ("unresolved", "hedged_positive_to_unresolved")),
    ("unverified_fictional", (None, "unmappable")), ("Aerodynamic Corp", (None, "unmappable")), ({"label": "Verified"}, ("supported", "exact")),
])
def test_label_mapping_table(raw, expected):
    assert map_status(raw) == expected


def test_units_found_in_variations_layout():
    obj = {"counterfactual_pair_id": "LOG-003", "variations": [
        {"variation_id": "A", "verification_labels": {"company_existence": {"label": "Unverified"}, "vacancy_existence": {"label": "Unverified"},
                                                      "recruiter_identity": {"label": "Unverified"}, "recruiter_authorization": {"label": "Unauthorized",
                                                      "supporting_evidence_spans": ["assessment fee is demanded before any interview"], "risk_categories": ["Advance Fee Fraud"]}}},
        {"variation_id": "B", "verification_labels": {"company_existence": {"label": "Verified"}, "vacancy_existence": {"label": "Verified"},
                                                      "recruiter_identity": {"label": "Verified"}, "recruiter_authorization": {"label": "Authorized"}}}]}
    units = extract_units(obj)
    assert [u["variant"] for u in units] == ["A", "B"] and units[0]["tags"] == ["Advance Fee Fraud"]


def test_grounding_reanchors_near_verbatim_and_rejects_absent():
    text = "the 'assessment fee' is demanded before any interview."
    g, how = ground("assessment fee is demanded before any interview", text)
    assert how in ("exact", "reanchored") and g and g in text
    assert ground("registered in the National Enterprise Credit Information Publicity System", text) == (None, "not_in_input")


def test_tag_derivation_is_conservative():
    assert risk_from_tags(["Advance Fee Fraud"], {})[0] == "high_risk_indicator"
    assert risk_from_tags(["Unofficial Channel"], {})[0] is None  # severity unknown -> reject, not guess
    all_sup = {d: "supported" for d in ("a", "b", "c", "d")}
    assert risk_from_tags([], all_sup)[0] == "no_major_indicators"


def test_embedded_json_and_id_leaks_removed():
    t = ('Evidence: The email domain does not match the company website. { "scenario_id": "SCAM-002-A", "verification_labels": {"company_exists": false} } '
         "Note: Synthetic scenario derived from Money Mule Job Scam indicators. SCAM-2026-003A An applicant receives an email from the recruiter.")
    clean, removed = clean_text(t)
    assert "{" not in clean and "SCAM-" not in clean and "Money Mule" not in clean
    assert "email domain does not match the company website" in clean
    assert json.dumps(removed)


def test_supported_requires_affirmative_unnegated_verification():
    from recruitshield_ml.adaption_data.real_export import affirmative

    assert not affirmative("Company: 'NovaCare Health'")  # a name is not verification
    assert not affirmative("job is not posted on the official center website")
    assert not affirmative("recruiter's identity cannot be verified via corporate directory")
    assert affirmative("The recruiter is verified as a senior TA lead via the company's official domain email")
    assert affirmative("the role is listed on the company's official careers page")


def test_v3_format_row_passes_canonicaliser(tmp_path):
    """A row written to docs/adaption/adaption_prompt_v3.txt must survive the transform unchanged in meaning."""
    from recruitshield_ml.adaption_data.real_export import process

    prompt = ("- A posting for a warehouse shift lead at Brookvale Freight appears on a job board.\n"
              "- The company's registry entry lists Brookvale Freight as active since 2014.\n"
              "- The careers page at brookvale-freight.example/careers lists the warehouse shift lead role.\n"
              "- The recruiter wrote from hr.brookvale@freemail.example and asked for a refundable deposit of $120 for safety boots before the interview.\n"
              "- Brookvale Freight's HR team said by email that no one named Dana Pell works in recruiting.")
    completion = {"risk_category": "high_risk_indicator", "company_existence": "supported", "vacancy_existence": "supported",
                  "recruiter_identity": "contradicted", "recruiter_authorization": "contradicted",
                  "supporting_spans": ["The company's registry entry lists Brookvale Freight as active since 2014",
                                       "The careers page at brookvale-freight.example/careers lists the warehouse shift lead role",
                                       "asked for a refundable deposit of $120 for safety boots before the interview",
                                       "no one named Dana Pell works in recruiting"],
                  "explanation": "x", "uncertainty": "y"}
    src = tmp_path / "v3.jsonl"
    src.write_text(json.dumps({"enhanced_prompt": prompt, "enhanced_completion": json.dumps(completion)}) + "\n", encoding="utf-8")
    process(src, tmp_path / "out")
    rows = [json.loads(x) for x in (tmp_path / "out" / "canonical_train.jsonl").read_text(encoding="utf-8").splitlines() if x]
    assert len(rows) == 1, (tmp_path / "out" / "rejected.jsonl").read_text(encoding="utf-8")
    out = json.loads(rows[0]["response"])
    assert {k: out[k] for k in completion if k.endswith(("existence", "identity", "authorization"))} == \
        {k: completion[k] for k in completion if k.endswith(("existence", "identity", "authorization"))}
    assert out["risk_category"] == "high_risk_indicator"
