"""M05 — evidence-aware selective prediction.

The assessor may abstain. Missing evidence lowers coverage and can trigger
abstention; it never raises or lowers risk by itself. The output vocabulary
deliberately has no "legitimate" or "fraudulent" verdict.
"""

from __future__ import annotations

from ..core.schemas import Contradiction, Dimension, DimensionAssessment, RiskAssessment, SalaryAssessment, Signal

RESOLVED = {"supported", "weakly_supported", "contradicted", "weakly_contradicted", "conflicting"}
POSITIVE = {"supported", "weakly_supported"}
NEGATIVE = {"contradicted", "weakly_contradicted", "conflicting"}
MIN_COVERAGE = 0.5


def assess_risk(signals: list[Signal], identity: list[DimensionAssessment], contradictions: list[Contradiction],
                salary: SalaryAssessment | None) -> RiskAssessment:
    by_dim = {d.dimension: d for d in identity}
    resolved = [d for d in identity if d.status in RESOLVED]
    coverage = round(len(resolved) / max(1, len(identity)), 2)
    high = [s for s in signals if s.severity == "high"]
    medium = [s for s in signals if s.severity == "medium"]
    negative = [d for d in identity if d.status in NEGATIVE]
    rationale: list[str] = []

    if high:
        rationale += [f"High-severity indicator: {s.kind.replace('_', ' ')} — \"{s.quote[:90]}\"" for s in high]
        rationale.append("Indicators are present in the material itself, so this does not depend on missing evidence.")
        return RiskAssessment(category="high_risk_indicators", abstained=False, evidence_coverage=coverage,
                              uncertainty="Low uncertainty that the indicator is present; it does not by itself identify who is responsible.",
                              rationale=rationale)

    if negative or medium or contradictions:
        rationale += [f"{d.dimension.value.replace('_', ' ')}: {d.status.replace('_', ' ')}" for d in negative]
        rationale += [f"Medium-severity indicator: {s.kind.replace('_', ' ')}" for s in medium]
        rationale += [f"Contradiction: {c.description}" for c in contradictions[:5]]
        return RiskAssessment(category="review_required", abstained=False, evidence_coverage=coverage,
                              uncertainty="Moderate: specific inconsistencies were observed and need human verification.",
                              rationale=rationale)

    recruiter = by_dim.get(Dimension.RECRUITER)
    auth = by_dim.get(Dimension.AUTHORIZATION)
    company = by_dim.get(Dimension.COMPANY)
    vacancy = by_dim.get(Dimension.VACANCY)

    if coverage < MIN_COVERAGE:
        rationale.append(f"Only {len(resolved)} of {len(identity)} identity dimensions have resolvable evidence (coverage {coverage}).")
        rationale.append("Abstaining: missing evidence is not treated as proof of fraud or of legitimacy.")
        return RiskAssessment(category="insufficient_evidence", abstained=True, evidence_coverage=coverage,
                              uncertainty="High: too little independent evidence to assess.", rationale=rationale)

    if (company and company.status in POSITIVE and vacancy and vacancy.status in POSITIVE
            and (recruiter is None or recruiter.status not in POSITIVE or auth is None or auth.status not in POSITIVE)):
        rationale.append("Company and vacancy are supported, but the recruiter's identity and/or authorization for this vacancy are unverified.")
        rationale.append("A genuine company and vacancy do not establish that this recruiter is genuine (common impersonation pattern).")
        return RiskAssessment(category="insufficient_evidence", abstained=True, evidence_coverage=coverage,
                              uncertainty="High for the recruiter dimensions; verify through an independently obtained company contact.",
                              rationale=rationale)

    if salary and salary.status == "above_range" and (salary.deviation_ratio or 0) >= 1.5:
        rationale.append("Salary is markedly above comparable references (contextual indicator only).")
    rationale.append("No major indicators observed in the available evidence. This is not a certification of legitimacy.")
    return RiskAssessment(category="no_major_indicators_observed", abstained=False, evidence_coverage=coverage,
                          uncertainty="Residual: evidence can be incomplete or fabricated; continue normal caution.",
                          rationale=rationale)


STEPS = {
    Dimension.COMPANY: "Confirm the company through an official registry (e.g. MCA for Indian companies) and its official website found independently, not via links in the message.",
    Dimension.VACANCY: "Find the same vacancy on the company's official careers page or its public ATS board (Greenhouse/Lever/etc.).",
    Dimension.RECRUITER: "Look up the recruiter on the company's official channels; contact the company's HR using details you find yourself, not those in the message.",
    Dimension.AUTHORIZATION: "Ask the company (via an independently obtained contact) to confirm this recruiter or agency is authorized for this specific vacancy.",
}


def recommended_steps(identity: list[DimensionAssessment], signals: list[Signal]) -> list[str]:
    steps = [STEPS[d.dimension] for d in identity if d.status not in POSITIVE]
    kinds = {s.kind for s in signals}
    if "advance_fee_request" in kinds:
        steps.insert(0, "Do not pay any fee, deposit or charge. Legitimate employers do not charge candidates for hiring.")
    if "credential_request" in kinds:
        steps.insert(0, "Never share OTPs, passwords, PINs or CVVs. If already shared, contact your bank and change passwords immediately.")
    if "early_identity_document_request" in kinds:
        steps.append("Withhold identity and bank documents until a verified written offer is confirmed through the company.")
    if kinds & {"advance_fee_request", "credential_request", "task_based_earning"}:
        steps.append("In India you can report cyber fraud at cybercrime.gov.in or helpline 1930.")
    return list(dict.fromkeys(steps))
