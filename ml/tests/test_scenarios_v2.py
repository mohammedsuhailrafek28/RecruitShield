"""Phase 2D regression tests: label policy, schema, generator, counterfactuals, enhancement checks, legacy reassessment."""

import json

from recruitshield_ml.scenarios.audit_v2 import LEAK
from recruitshield_ml.scenarios.enhancement import check_enhanced
from recruitshield_ml.scenarios.generate import build_row, counterfactual, generate, sentence_diff
from recruitshield_ml.scenarios.legacy import reassess
from recruitshield_ml.scenarios.policy import assess
from recruitshield_ml.scenarios.schema import Context, Entities, HiddenTruth, Observable, Scenario, validate

ENT = Entities(company="Velquor Foods Ltd", domain="velquor.example", lookalike_domain="velquor-careers.example", recruiter="Ana Mensah",
               agency="Dorvel Talent", role="Data Analyst", role_source="generator", country="United Kingdom", city="Leeds",
               currency="£", amount="£180", board="a general job board", salary_text="£32,000 a year")
CTX = Context(stage="first_contact", channel="email", format="case_notes", salary="market", writing="formal", company_profile="present")


def scen(o: Observable, ctx: Context = CTX, fam: str = "test-1") -> Scenario:
    return Scenario(family_id=fam, variant="base", hidden=HiddenTruth(True, "advance_fee", "full"), observable=o, context=ctx, entities=ENT, seed=0)


# ---- label policy -------------------------------------------------------------------------------------------
def test_genuine_company_does_not_establish_recruiter_or_authorization():
    a = assess(Observable(company="registry_active", vacancy="official_careers_listed"))
    assert a.company_existence == "supported" and a.recruiter_identity == "unresolved" and a.recruiter_authorization == "unresolved"
    assert a.risk_category == "unresolved"


def test_absence_of_evidence_is_not_fraud():
    assert assess(Observable()).risk_category == "unresolved"
    assert assess(Observable(vacancy="third_party_only", recruiter_identity="free_email_only")).risk_category == "unresolved"


def test_hidden_fraud_without_observable_evidence_is_not_high_risk():
    s = scen(Observable(recruiter_identity="free_email_only"))
    assert s.hidden.fraudulent and assess(s.observable).risk_category == "unresolved"


def test_candidate_payment_request_is_high_risk_even_with_verified_identity():
    a = assess(Observable(company="registry_active", vacancy="official_careers_listed", recruiter_identity="directory_listed",
                          financial="crypto_or_giftcard"))
    assert a.risk_category == "high_risk_indicator" and "financial" in a.decisive_slots


def test_lawful_hard_negatives_are_not_risk():
    base = dict(company="registry_active", vacancy="official_careers_listed", recruiter_identity="directory_listed")
    for kw in ({"financial": "employer_paid_check"}, {"financial": "optional_service_separate"}, {"financial": "employer_provides_equipment"},
               {"credential": "payroll_via_official_portal"}, {"credential": "id_check_via_official_portal"}):
        assert assess(Observable(**base, **kw)).risk_category == "no_major_indicators", kw


def test_failed_check_without_request_needs_review():
    assert assess(Observable(company="registry_active", recruiter_identity="lookalike_domain")).risk_category == "review_required"


def test_policy_statement_contradicts_authority_of_a_payment_request_only():
    o = Observable(company="registry_active", company_policy="states_never_charges", financial="upfront_fee")
    assert assess(o).recruiter_authorization == "contradicted"
    assert assess(o.with_(financial="none")).recruiter_authorization == "unresolved"


def test_p2_mandate_confirms_vacancy_and_p5_agency_needs_mandate():
    o = Observable(company="registry_active", recruiter_identity="agency_confirms_employee", authorization="company_confirms_mandate")
    a = assess(o)
    assert a.vacancy_existence == "supported" and a.risk_category == "no_major_indicators"
    o2 = Observable(company="registry_active", vacancy="official_careers_listed", recruiter_identity="agency_confirms_employee",
                    authorization="agency_claims_unconfirmed")
    assert assess(o2).risk_category == "unresolved"


def test_irrelevant_context_never_changes_labels():
    o = Observable(company="registry_active", vacancy="official_careers_listed", recruiter_identity="directory_listed")
    for ctx in (CTX, Context(stage="offer", channel="messaging_app", format="narrative", salary="high", writing="informal",
                             company_profile="sparse", hiring_speed="fast", n_details=3)):
        assert build_row(scen(o, ctx), assess(o))["labels"]["risk_category"] == "no_major_indicators"


# ---- schema and rendering ------------------------------------------------------------------------------------
def test_schema_rejects_inconsistent_combinations():
    assert validate(scen(Observable(credential="payroll_via_official_portal")))  # before an offer
    assert validate(scen(Observable(recruiter_identity="lookalike_domain", authorization="agency_claims_unconfirmed")))
    assert not validate(scen(Observable(company="registry_active")))


def test_rendered_row_is_grounded_and_leak_free():
    o = Observable(company="registry_absent", recruiter_identity="lookalike_domain", financial="upfront_fee")
    row = build_row(scen(o), assess(o))
    out = json.loads(row["response"])
    assert out["risk_category"] == "high_risk_indicator"
    assert all(sp in row["case_material"] for sp in out["supporting_spans"])
    assert not LEAK.search(row["case_material"])
    assert "advance_fee" not in row["instruction"] and "fraudulent" not in row["instruction"]  # hidden truth never rendered


def test_counterfactual_changes_one_variable_and_one_sentence():
    import random

    base = scen(Observable(company="registry_active", vacancy="official_careers_listed", recruiter_identity="directory_listed"), fam="cf-fam")
    cf = counterfactual(base, random.Random(3), want_change=True)
    assert cf is not None and len(base.observable.diff(cf.observable)) + (base.context != cf.context) == 1
    ra, rb = build_row(base, assess(base.observable)), build_row(cf, assess(cf.observable))
    removed, added = sentence_diff(ra["case_material"], rb["case_material"])
    assert len(removed) <= 1 and len(added) <= 1 and (removed or added)


def test_generator_is_deterministic_and_hits_small_targets():
    t = {"high_risk_indicator": 6, "review_required": 5, "no_major_indicators": 5, "unresolved": 4}
    r1, m1 = generate(seed=7, targets=t, n_pairs=3)
    r2, _ = generate(seed=7, targets=t, n_pairs=3)
    assert [r["case_material"] for r in r1] == [r["case_material"] for r in r2]
    assert m1["counts"] == t and m1["pairs"] == 3
    assert all(r["provenance"]["adaption_generated"] is False for r in r1)


# ---- enhancement checks (hand-written fixtures; NOT Adaption output) -------------------------------------------
def _orig():
    o = Observable(company="registry_active", vacancy="official_careers_listed", recruiter_identity="directory_listed", financial="training_fee")
    return build_row(scen(o, fam="enh-1"), assess(o))


def test_enhancement_accepts_faithful_rephrase():
    row = _orig()
    new = ("Ana Mensah reached the candidate by email about a Data Analyst job at Velquor Foods Ltd in Leeds. "
           "Velquor Foods Ltd is registered in the national register and has been active since 2003. "
           "The Data Analyst vacancy appears on the careers page at velquor.example. "
           "Ana Mensah is listed in the staff directory at velquor.example. "
           "Ana Mensah told the candidate to pay £180 for compulsory training before starting. "
           "The salary on offer is £32,000 a year.")
    problems, quotes = check_enhanced(row, new)
    assert problems == [], problems
    assert set(quotes) >= {"company", "vacancy", "recruiter_identity", "financial"}


def test_enhancement_rejects_lost_fact_and_injected_demand():
    row = _orig()
    lost = ("Ana Mensah reached the candidate by email about a Data Analyst job at Velquor Foods Ltd in Leeds. "
            "The Data Analyst vacancy appears on the careers page at velquor.example. Ana Mensah is listed in the staff directory "
            "at velquor.example. Ana Mensah told the candidate to pay £180 for compulsory training before starting.")
    assert any(p.startswith("decisive_fact_lost:company") for p in check_enhanced(row, lost)[0])
    o = Observable(company="registry_active", vacancy="official_careers_listed", recruiter_identity="directory_listed")
    clean = build_row(scen(o, fam="enh-2"), assess(o))
    injected = clean["case_material"] + " Ana Mensah asked the candidate to send £180 for a laptop deposit."
    assert "new_fact_introduced:demand" in check_enhanced(clean, injected)[0]


# ---- legacy reassessment ---------------------------------------------------------------------------------------
def test_legacy_high_risk_without_demand_is_rejected():
    from recruitshield.adaption import contract

    out = {"risk_category": "high_risk_indicator", "company_existence": "unresolved", "vacancy_existence": "unresolved",
           "recruiter_identity": "unresolved", "recruiter_authorization": "unresolved", "supporting_spans": [], "explanation": "x", "uncertainty": "y"}
    row = {"instruction": contract.render("Case material:\n- The salary is very high.\n- The recruiter replied within minutes."),
           "response": json.dumps(out)}
    assert "R1_high_risk_without_observable_demand" in reassess(row)
