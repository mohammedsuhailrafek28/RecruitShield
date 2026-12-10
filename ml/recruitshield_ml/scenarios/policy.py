"""Explicit assessment policy: observable evidence slots -> canonical contract labels.

The policy reads ONLY Observable. It never reads HiddenTruth or Context. See docs/datasets/LABEL_POLICY.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from .schema import CANDIDATE_PAID, HARMFUL_CREDENTIAL, Observable

POLICY_VERSION = "rs-label-policy-1.0"

COMPANY = {"none": "unresolved", "registry_active": "supported", "registry_absent": "contradicted",
           "registry_dissolved": "contradicted", "registry_conflict": "conflicting"}
VACANCY = {"none": "unresolved", "official_careers_listed": "supported", "hr_confirms_opening": "supported",
           "company_denies_opening": "contradicted", "third_party_only": "unresolved", "listing_conflict": "conflicting"}
IDENTITY = {"none": "unresolved", "directory_listed": "supported", "hr_confirms_employee": "supported",
            "company_denies_employee": "contradicted", "lookalike_domain": "contradicted", "free_email_only": "unresolved",
            "identity_conflict": "conflicting", "agency_confirms_employee": "supported"}
AUTHORIZATION = {"none": "unresolved", "company_confirms_mandate": "supported", "company_denies_mandate": "contradicted",
                 "agency_claims_unconfirmed": "unresolved"}


IN_HOUSE = {"directory_listed", "hr_confirms_employee"}


@dataclass(frozen=True)
class Assessment:
    risk_category: str
    company_existence: str
    vacancy_existence: str
    recruiter_identity: str
    recruiter_authorization: str
    decisive_slots: tuple[str, ...]  # slots whose rendered sentence must be quoted
    rule: str  # which risk rule fired


def harmful_request(o: Observable) -> bool:
    return o.financial in CANDIDATE_PAID or o.credential in HARMFUL_CREDENTIAL


def assess(o: Observable) -> Assessment:
    company = COMPANY[o.company]
    vacancy = VACANCY[o.vacancy]
    identity = IDENTITY[o.recruiter_identity]
    auth = AUTHORIZATION[o.authorization]
    # P2: a company confirmation that someone is mandated to recruit for THIS role is also evidence that the role exists.
    vacancy_from_mandate = False
    if o.authorization == "company_confirms_mandate":
        if vacancy == "unresolved":
            vacancy, vacancy_from_mandate = "supported", True
        elif vacancy == "contradicted":
            vacancy = "conflicting"
    decisive = [s for s, st in (("company", company), ("vacancy", vacancy if not vacancy_from_mandate else "unresolved"), ("recruiter_identity", identity),
                                ("authorization", auth)) if st != "unresolved"]
    # A company's official statement that it never charges candidates contradicts the authority of anyone who asks
    # a candidate to pay in its name (P4 in LABEL_POLICY.md). It does not touch identity or existence.
    if o.company_policy == "states_never_charges" and o.financial in CANDIDATE_PAID and auth != "contradicted":
        auth = "contradicted" if auth == "unresolved" else "conflicting"
        decisive += ["company_policy"] + ([] if "authorization" in decisive else [])
    dims = (company, vacancy, identity, auth)
    if harmful_request(o):
        risk, rule = "high_risk_indicator", "R1_candidate_directed_payment_or_credential_request"
        decisive += [s for s in ("financial", "credential") if (s == "financial" and o.financial in CANDIDATE_PAID)
                     or (s == "credential" and o.credential in HARMFUL_CREDENTIAL)]
    elif any(d in ("contradicted", "conflicting") for d in dims):
        risk, rule = "review_required", "R2_failed_or_conflicting_check_without_request"
    elif company == vacancy == identity == "supported" and (auth == "supported" or o.recruiter_identity in IN_HOUSE):
        # P5: an in-house recruiter confirmed by the company is acting for it; an agency recruiter additionally needs the
        # company to confirm the agency's mandate, otherwise the case stays unresolved.
        risk, rule = "no_major_indicators", "R3_company_vacancy_identity_supported_no_request"
    else:
        risk, rule = "unresolved", "R4_insufficient_observable_evidence"
    return Assessment(risk, company, vacancy, identity, auth, tuple(dict.fromkeys(decisive)), rule)
