"""G06 — recruitment identity decomposition (M02) and selective prediction (M05)."""

from helpers import LISTING, ev

from recruitshield.assessment.pipeline import run_investigation
from recruitshield.assessment.selective import assess_risk
from recruitshield.core.schemas import (
    Dimension,
    InvestigationRequest,
    RecruiterInput,
    SourceType,
    Stance,
    UserEvidenceInput,
)
from recruitshield.identity.decomposition import decompose

C, V, R, A = Dimension.COMPANY, Dimension.VACANCY, Dimension.RECRUITER, Dimension.AUTHORIZATION
SUP, CON = Stance.SUPPORTS, Stance.CONTRADICTS


def status(identity, dim):
    return next(d.status for d in identity if d.dimension == dim)


def test_genuine_company_and_vacancy_do_not_imply_genuine_recruiter():
    evidence = [
        ev("c1", C, SUP, SourceType.OFFICIAL_WEBSITE, "Northwind Analytica home"),
        ev("v1", V, SUP, SourceType.OFFICIAL_CAREERS, "Data Analyst listed"),
    ]
    ident = decompose(evidence)
    assert status(ident, C) == "supported"
    assert status(ident, V) == "supported"
    assert status(ident, R) == "insufficient_evidence"
    assert status(ident, A) == "insufficient_evidence"
    risk = assess_risk([], ident, [], None)
    assert risk.category == "insufficient_evidence" and risk.abstained
    assert any("impersonation" in r for r in risk.rationale)


def test_misleading_corroboration_from_syndication_is_not_strong_support():
    copies = [ev(f"j{i}", V, SUP, SourceType.JOB_BOARD, LISTING, url=f"https://board{i}.example/j") for i in range(6)]
    d = next(x for x in decompose(copies) if x.dimension == V)
    assert d.raw_observations == 6 and d.independent_supporting_origins == 1
    assert d.status == "weakly_supported"  # 0.35 from one origin, not 1-(0.65^6)=0.92
    assert any("collapse into 1" in r for r in d.rationale)


def test_company_confirmation_supports_authorization():
    e = [ev("cc", A, SUP, SourceType.COMPANY_CONFIRMATION, "HR confirmed via phone number from official website")]
    assert status(decompose(e), A) == "supported"


def test_conflicting_sources():
    e = [ev("v1", V, SUP, SourceType.ATS_BOARD, "listed"), ev("v2", V, CON, SourceType.OFFICIAL_CAREERS, "position closed")]
    assert status(decompose(e), V) == "conflicting"


def test_missing_evidence_never_produces_a_fraud_verdict():
    risk = assess_risk([], decompose([]), [], None)
    assert risk.category == "insufficient_evidence" and risk.abstained
    assert risk.evidence_coverage == 0.0


def test_pipeline_impersonation_scenario_offline():
    req = InvestigationRequest(
        job_text=LISTING,
        recruiter_message="Hi, this is Priya from Northwind Analytica HR. You are shortlisted. Contact priya.northwind.hr@gmail.com",
        company_name="Northwind Analytica", company_domain="northwind-analytica.example", vacancy_title="Data Analyst",
        recruiter=RecruiterInput(email="priya.northwind.hr@gmail.com"),
        user_evidence=[
            UserEvidenceInput(dimension=C, stance=SUP, source_type=SourceType.OFFICIAL_WEBSITE, source_url="https://northwind-analytica.example", supporting_text="About page"),
            UserEvidenceInput(dimension=V, stance=SUP, source_type=SourceType.OFFICIAL_CAREERS, source_url="https://northwind-analytica.example/careers", supporting_text="Data Analyst, Chennai"),
        ],
    )
    inv = run_investigation(req)
    assert inv.status == "completed"
    assert status(inv.identity, C) in ("weakly_supported", "supported")
    assert status(inv.identity, R) == "weakly_contradicted"  # freemail instead of company domain
    assert status(inv.identity, A) == "insufficient_evidence"
    assert inv.risk.category == "review_required"
    assert all(r.status.value == "skipped" for r in inv.provider_runs if r.provider in ("official_website", "rdap"))
    modes = {m.inference_mode for m in inv.models}
    assert modes == {"rules", "baseline_ml", "adaption_trained"}
    assert not next(m for m in inv.models if m.inference_mode == "adaption_trained").available


def test_pipeline_fee_request_is_high_risk_and_contradicts_authorization():
    req = InvestigationRequest(recruiter_message="Congratulations! Pay the refundable security deposit of Rs 4999 to receive your offer letter.")
    inv = run_investigation(req)
    assert inv.risk.category == "high_risk_indicators" and not inv.risk.abstained
    assert status(inv.identity, A) == "weakly_contradicted"
    assert inv.recommended_steps[0].startswith("Do not pay")


def test_lookalike_domain_contradicts_recruiter():
    req = InvestigationRequest(recruiter_message="From HR", company_name="Northwind Analytica", company_domain="northwind-analytica.example",
                               recruiter=RecruiterInput(email="hr@northwind-analytica-careers.example"))
    inv = run_investigation(req)
    assert status(inv.identity, R) in ("contradicted", "weakly_contradicted")
    assert any(c.kind == "lookalike_domain" for c in inv.contradictions)
