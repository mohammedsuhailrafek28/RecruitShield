"""Derived (offline, deterministic) evidence about recruiter identity and authorization."""

from __future__ import annotations

from ..core.claims import email_domain, is_freemail
from ..core.schemas import Claim, Dimension, Evidence, Signal, SourceType, Stance, VerificationStatus
from ..core.text import stable_id


def _label(domain: str) -> str:
    return domain.split(".")[0]


def _derived(key: str, dim: Dimension, stance: Stance, text: str, authority: float, **attrs: object) -> Evidence:
    return Evidence(
        evidence_id=stable_id("ev", "derived", key),
        dimension=dim,
        stance=stance,
        source_type=SourceType.RECRUITER_MESSAGE,
        provider="derived_analysis",
        upstream_source_id=f"derived:{key}",
        supporting_text=text,
        verification_status=VerificationStatus.DERIVED,
        attributes={"authority": authority, **attrs},
    )


def recruiter_domain_evidence(claims: list[Claim]) -> list[Evidence]:
    company_dom = next((c.value for c in claims if c.kind == "company_domain"), None)
    out: list[Evidence] = []
    for c in claims:
        if c.kind != "recruiter_email":
            continue
        rdom = email_domain(c.value)
        if not rdom:
            continue
        if company_dom and rdom == company_dom:
            out.append(_derived(f"same:{rdom}", Dimension.RECRUITER, Stance.SUPPORTS,
                                f"Recruiter address {c.value} uses the company domain {company_dom}. Sender addresses can be spoofed; confirm through an independently found company channel.",
                                0.2, domain=rdom))
        elif is_freemail(rdom):
            if company_dom:
                out.append(_derived(f"freemail:{rdom}", Dimension.RECRUITER, Stance.CONTRADICTS,
                                    f"Recruiter uses a free webmail address ({rdom}) rather than the company domain {company_dom}.",
                                    0.3, domain=rdom, contradiction_kind="freemail_instead_of_company_domain"))
            else:
                out.append(_derived(f"freemail-nocompany:{rdom}", Dimension.RECRUITER, Stance.NEUTRAL,
                                    f"Recruiter uses a free webmail address ({rdom}); no company domain was supplied for comparison.", 0.0, domain=rdom))
        elif company_dom and (_label(company_dom) in rdom or _label(rdom).replace("-", "").startswith(_label(company_dom))):
            out.append(_derived(f"lookalike:{rdom}", Dimension.RECRUITER, Stance.CONTRADICTS,
                                f"Recruiter domain {rdom} resembles but differs from the company domain {company_dom} (possible look-alike domain).",
                                0.6, domain=rdom, contradiction_kind="lookalike_domain"))
        elif company_dom:
            out.append(_derived(f"other:{rdom}", Dimension.AUTHORIZATION, Stance.NEUTRAL,
                                f"Recruiter domain {rdom} differs from the company domain {company_dom}; this may be a third-party agency whose authorization must be confirmed with the company.",
                                0.0, domain=rdom))
    return out


def conduct_evidence(signals: list[Signal]) -> list[Evidence]:
    """High-severity requests made by the recruiter are inconsistent with authorized recruitment conduct."""
    out = []
    for s in signals:
        if s.severity == "high" and s.source == SourceType.RECRUITER_MESSAGE:
            out.append(_derived(f"conduct:{s.kind}", Dimension.AUTHORIZATION, Stance.CONTRADICTS,
                                f"Recruiter message contains a high-severity indicator ({s.kind.replace('_', ' ')}: '{s.quote[:80]}'), conduct inconsistent with authorized recruitment.",
                                0.45, signal=s.kind))
    return out
