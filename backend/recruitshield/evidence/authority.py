"""Claim-specific source authority.

Authority is a property of (source type, claim dimension), not of the source
alone. A job board can weakly evidence that a vacancy is advertised but carries
no authority about whether a particular recruiter is authorized to fill it.
Values are ordinal design priors documented in docs/adr/0004-claim-specific-authority.md,
not learned or calibrated probabilities.
"""

from __future__ import annotations

from ..core.schemas import Dimension, Evidence, SourceType, VerificationStatus

_C, _V, _R, _A = (d.value for d in Dimension)

AUTHORITY: dict[SourceType, dict[str, float]] = {
    SourceType.OFFICIAL_WEBSITE: {_C: 0.9, _V: 0.5, _R: 0.4, _A: 0.3},
    SourceType.OFFICIAL_CAREERS: {_C: 0.8, _V: 0.95, _R: 0.3, _A: 0.3},
    SourceType.ATS_BOARD: {_C: 0.6, _V: 0.9, _R: 0.2, _A: 0.2},
    SourceType.JOB_BOARD: {_C: 0.3, _V: 0.35, _R: 0.15, _A: 0.05},
    SourceType.SEARCH_RESULT: {_C: 0.0, _V: 0.0, _R: 0.0, _A: 0.0},
    SourceType.RDAP: {_C: 0.35, _V: 0.0, _R: 0.0, _A: 0.0},
    SourceType.DNS: {_C: 0.25, _V: 0.0, _R: 0.3, _A: 0.0},
    SourceType.SALARY_REFERENCE: {_C: 0.0, _V: 0.0, _R: 0.0, _A: 0.0},
    SourceType.RECRUITER_MESSAGE: {_C: 0.0, _V: 0.0, _R: 0.0, _A: 0.0},  # self-assertion
    SourceType.USER_SUBMISSION: {_C: 0.0, _V: 0.0, _R: 0.0, _A: 0.0},
    SourceType.USER_REPORTED: {_C: 0.3, _V: 0.3, _R: 0.3, _A: 0.3},
    SourceType.COMPANY_CONFIRMATION: {_C: 0.9, _V: 0.9, _R: 0.95, _A: 0.95},
}

# Discount for evidence the system did not retrieve itself.
_VERIFICATION_FACTOR = {
    VerificationStatus.RETRIEVED: 1.0,
    VerificationStatus.DERIVED: 1.0,
    VerificationStatus.USER_REPORTED: 0.6,
    VerificationStatus.SELF_ASSERTED: 0.0,
}


def authority_for(e: Evidence, dimension: str | None) -> float:
    dim = dimension or (e.dimension.value if e.dimension else None)
    if dim is None:
        return 0.0
    base = AUTHORITY.get(e.source_type, {}).get(dim, 0.0)
    # Derived evidence (e.g. email-domain mismatch) keeps its own explicit weight.
    if e.verification_status == VerificationStatus.DERIVED and "authority" in e.attributes:
        base = float(e.attributes["authority"])
    factor = _VERIFICATION_FACTOR[e.verification_status]
    match = 1.0 if e.entity_match_confidence is None else e.entity_match_confidence
    return base * factor * match
