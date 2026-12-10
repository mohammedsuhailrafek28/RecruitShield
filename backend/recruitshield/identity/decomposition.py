"""M02 — recruitment identity decomposition with M01 fusion.

Each of the four dimensions is assessed only from evidence tagged with that
dimension. Support for company or vacancy existence is never propagated to
recruiter identity or recruiter authorization.
"""

from __future__ import annotations

from ..core.schemas import Dimension, DimensionAssessment, Evidence, Stance
from ..evidence.origins import group_origins

SUPPORTED, WEAK = 0.7, 0.25
CONFLICT = 0.5


def _noisy_or(values: list[float]) -> float:
    p = 1.0
    for v in values:
        p *= 1.0 - max(0.0, min(1.0, v))
    return round(1.0 - p, 4)


def assess_dimension(dim: Dimension, evidence: list[Evidence]) -> DimensionAssessment:
    own = [e for e in evidence if e.dimension == dim]
    sup = [e for e in own if e.stance == Stance.SUPPORTS]
    con = [e for e in own if e.stance == Stance.CONTRADICTS]
    sup_groups = group_origins(sup, dim.value)
    con_groups = group_origins(con, dim.value)
    sw = _noisy_or([g.authority for g in sup_groups])
    cw = _noisy_or([g.authority for g in con_groups])

    if sw >= CONFLICT and cw >= CONFLICT:
        status = "conflicting"
    elif cw >= CONFLICT and cw > sw:
        status = "contradicted"
    elif sw >= SUPPORTED and cw < WEAK:
        status = "supported"
    elif sw >= WEAK and cw < WEAK:
        status = "weakly_supported"
    elif cw >= WEAK and sw < WEAK:
        status = "weakly_contradicted"
    elif sw >= WEAK and cw >= WEAK:
        status = "conflicting"
    else:
        status = "insufficient_evidence"

    rationale: list[str] = []
    raw_s = len(sup)
    if raw_s and raw_s > len(sup_groups):
        rationale.append(
            f"{raw_s} supporting observations collapse into {len(sup_groups)} independent origin(s) after duplicate/syndication grouping."
        )
    zero_auth = [g for g in sup_groups if g.authority == 0]
    if zero_auth:
        rationale.append(
            f"{len(zero_auth)} supporting origin(s) carry no authority for this claim (self-assertion or non-authoritative source type)."
        )
    if dim in (Dimension.RECRUITER, Dimension.AUTHORIZATION):
        rationale.append("Company and vacancy evidence are not transferred to this dimension.")
    if status == "insufficient_evidence":
        rationale.append("Missing evidence is treated as unknown, not as support or contradiction.")

    return DimensionAssessment(
        dimension=dim,
        status=status,
        support_weight=sw,
        contradiction_weight=cw,
        independent_supporting_origins=sum(1 for g in sup_groups if g.authority > 0),
        independent_contradicting_origins=sum(1 for g in con_groups if g.authority > 0),
        raw_observations=len(own),
        origin_groups=sup_groups + con_groups,
        rationale=rationale,
    )


def decompose(evidence: list[Evidence]) -> list[DimensionAssessment]:
    return [assess_dimension(d, evidence) for d in Dimension]
