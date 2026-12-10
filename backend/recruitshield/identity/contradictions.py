"""Contradiction detection across claims and evidence."""

from __future__ import annotations

from ..core.schemas import Claim, Contradiction, DimensionAssessment, Evidence, Stance
from ..core.text import normalize_text


def _tokens(s: str) -> set[str]:
    stop = {"the", "a", "an", "and", "of", "for", "in", "at", "remote", "india", "team", "senior", "junior"}
    return {t for t in normalize_text(s).split() if t not in stop and len(t) > 1}


def detect(claims: list[Claim], evidence: list[Evidence], identity: list[DimensionAssessment]) -> list[Contradiction]:
    out: list[Contradiction] = []

    for d in identity:
        if d.status == "conflicting":
            sup = [e.evidence_id for e in evidence if e.dimension == d.dimension and e.stance == Stance.SUPPORTS]
            con = [e.evidence_id for e in evidence if e.dimension == d.dimension and e.stance == Stance.CONTRADICTS]
            out.append(
                Contradiction(
                    kind="stance_conflict",
                    description=f"Independent sources disagree about {d.dimension.value.replace('_', ' ')}.",
                    evidence_ids=sup + con,
                    dimension=d.dimension,
                )
            )

    claimed_title = next((c.value for c in claims if c.kind == "vacancy_title"), None)
    claimed_loc = next((c.value for c in claims if c.kind == "vacancy_location"), None)
    for e in evidence:
        attrs = e.attributes
        if attrs.get("posting_state") == "closed":
            out.append(
                Contradiction(
                    kind="vacancy_closed_at_source",
                    description=f"Source reports the posting as closed: {e.source_url or e.provider}.",
                    evidence_ids=[e.evidence_id],
                    dimension=e.dimension,
                )
            )
        if claimed_loc and attrs.get("location") and e.stance == Stance.SUPPORTS:
            if not (_tokens(claimed_loc) & _tokens(str(attrs["location"]))):
                out.append(
                    Contradiction(
                        kind="location_mismatch",
                        description=f"Claimed location '{claimed_loc}' differs from source location '{attrs['location']}'.",
                        evidence_ids=[e.evidence_id],
                        dimension=e.dimension,
                    )
                )
        if claimed_title and attrs.get("matched_title") and attrs.get("title_similarity", 1.0) < 0.5:
            out.append(
                Contradiction(
                    kind="title_mismatch",
                    description=f"Closest official posting '{attrs['matched_title']}' only partially matches claimed title '{claimed_title}'.",
                    evidence_ids=[e.evidence_id],
                    dimension=e.dimension,
                )
            )
        if attrs.get("contradiction_kind"):
            out.append(
                Contradiction(
                    kind=str(attrs["contradiction_kind"]),
                    description=e.supporting_text,
                    evidence_ids=[e.evidence_id],
                    dimension=e.dimension,
                )
            )
    # deduplicate by (kind, evidence)
    seen: set[tuple[str, tuple[str, ...]]] = set()
    uniq = []
    for c in out:
        key = (c.kind, tuple(sorted(c.evidence_ids)))
        if key not in seen:
            seen.add(key)
            uniq.append(c)
    return uniq
