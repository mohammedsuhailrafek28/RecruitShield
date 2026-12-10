from recruitshield.core.claims import detect_signals, extract_claims
from recruitshield.core.schemas import Dimension, InvestigationRequest, RecruiterInput, SourceType

S = SourceType.RECRUITER_MESSAGE


def kinds(text: str) -> set[str]:
    return {s.kind for s in detect_signals(text, S)}


def test_fee_request_detected_including_legacy_gap():
    assert "advance_fee_request" in kinds("Please pay a registration fee of Rs 1500 to confirm your slot.")
    # Missed by the legacy prototype's narrower pattern:
    assert "advance_fee_request" in kinds("Kindly pay Rs 2000 for laptop verification before joining.")
    assert "advance_fee_request" in kinds("A refundable deposit is mandatory.")


def test_negated_fee_statement_is_not_flagged():
    assert "advance_fee_request" not in kinds("We never ask candidates to pay any fee at any stage.")
    assert "advance_fee_request" not in kinds("There is no registration fee for this programme.")


def test_credential_and_document_requests():
    assert "credential_request" in kinds("Share the OTP you receive to activate your employee account.")
    assert "early_identity_document_request" in kinds("Send your Aadhaar and PAN card on WhatsApp today.")
    assert "off_platform_channel" in kinds("Send your Aadhaar and PAN card on WhatsApp today.")


def test_signal_spans_point_into_text():
    text = "Hello. Please pay a training fee of 999."
    s = [x for x in detect_signals(text, S) if x.kind == "advance_fee_request"][0]
    assert s.span is not None and text[s.span.start : s.span.end] == s.span.text


def test_benign_text_has_no_high_signals():
    sig = detect_signals("We are hiring a backend engineer. Interviews are held on our office premises.", S)
    assert not [s for s in sig if s.severity == "high"]


def test_claim_extraction_dimensions():
    req = InvestigationRequest(
        job_text="Data Analyst role", recruiter_message="Hi, I am Priya from Northwind Analytica HR. Mail me at priya.hr@gmail.com",
        company_name="Northwind Analytica", company_domain="https://www.northwind-analytica.example/about",
        vacancy_title="Data Analyst", recruiter=RecruiterInput(name="Priya"),
    )
    claims = {c.kind: c for c in extract_claims(req)}
    assert claims["company_domain"].value == "northwind-analytica.example"
    assert claims["recruiter_email"].value == "priya.hr@gmail.com"
    assert claims["recruiter_email"].dimension == Dimension.RECRUITER
    assert claims["claimed_authorization"].dimension == Dimension.AUTHORIZATION
    assert len({c.claim_id for c in claims.values()}) == len(claims)


def test_legacy_false_positive_no_fee_required():
    assert "advance_fee_request" not in kinds("No registration fee is required at any stage.")
