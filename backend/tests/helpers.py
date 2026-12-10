"""Shared fixtures. All entities here are fictional (example.* / *.test domains)."""

from __future__ import annotations

from recruitshield.core.schemas import Dimension, Evidence, SourceType, Stance, VerificationStatus

LISTING = (
    "Northwind Analytica is hiring a Data Analyst in Chennai. You will build dashboards in SQL and Python, "
    "partner with finance stakeholders, and maintain weekly reporting pipelines for the operations team."
)


def ev(eid: str, dim: Dimension, stance: Stance, st: SourceType, text: str = "", url: str | None = None,
       upstream: str | None = None, vs: VerificationStatus = VerificationStatus.RETRIEVED, **attrs) -> Evidence:  # type: ignore[no-untyped-def]
    return Evidence(evidence_id=eid, dimension=dim, stance=stance, source_type=st, provider="test", supporting_text=text,
                    source_url=url, upstream_source_id=upstream, verification_status=vs, attributes=attrs)
