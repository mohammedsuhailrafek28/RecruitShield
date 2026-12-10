"""Web search, LinkedIn/Naukri, salary references and user-reported evidence."""

from __future__ import annotations

import os
import time

from ..core.schemas import Dimension, Evidence, ProviderStatus, SourceType, VerificationStatus
from ..core.text import registrable_domain, stable_id
from .base import InvestigationContext, ProviderOutput, finish


class WebSearchProvider:
    """Discovery only. Results are stored as SEARCH_RESULT evidence with zero authority.

    Only the company name and vacancy title are sent to the search API, never the
    recruiter message. Disabled unless RECRUITSHIELD_SEARCH_PROVIDER=brave and
    BRAVE_SEARCH_API_KEY are set (Brave Search Web Search API, subscription token).
    """

    name = "web_search"
    live = True
    ENDPOINT = "https://api.search.brave.com/res/v1/web/search"

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        if os.environ.get("RECRUITSHIELD_SEARCH_PROVIDER", "").lower() != "brave" or not os.environ.get("BRAVE_SEARCH_API_KEY"):
            return finish(self.name, ProviderStatus.NOT_CONFIGURED,
                          "No permitted search API configured (set RECRUITSHIELD_SEARCH_PROVIDER=brave and BRAVE_SEARCH_API_KEY). Search engines are never scraped.", t0)
        company, title = ctx.claim("company_name"), ctx.claim("vacancy_title")
        if not company:
            return finish(self.name, ProviderStatus.SKIPPED, "No company name to search.", t0)
        q = f'"{company}"' + (f' "{title}"' if title else "") + " careers"
        try:
            r = ctx.client.get(self.ENDPOINT, params={"q": q, "count": 10},
                               headers={"X-Subscription-Token": os.environ["BRAVE_SEARCH_API_KEY"], "Accept": "application/json"})
        except Exception as exc:  # noqa: BLE001 - surface any transport failure as ERROR
            return finish(self.name, ProviderStatus.ERROR, str(exc), t0, requests=[self.ENDPOINT])
        if r.status_code in (401, 403, 429):
            return finish(self.name, ProviderStatus.ACCESS_RESTRICTED, f"HTTP {r.status_code}", t0, requests=[self.ENDPOINT])
        if r.status_code >= 400:
            return finish(self.name, ProviderStatus.ERROR, f"HTTP {r.status_code}", t0, requests=[self.ENDPOINT])
        results = (r.json().get("web") or {}).get("results", [])
        ev = [
            Evidence(
                evidence_id=stable_id("ev", self.name, res.get("url")),
                dimension=None, source_url=res.get("url"), source_type=SourceType.SEARCH_RESULT, provider=self.name,
                supporting_text=(res.get("title") or "")[:200], verification_status=VerificationStatus.RETRIEVED,
                attributes={"discovery_only": True, "host": registrable_domain(res.get("url"))},
            )
            for res in results[:10] if isinstance(res, dict) and res.get("url")
        ]
        return finish(self.name, ProviderStatus.SUCCESS if ev else ProviderStatus.NO_EVIDENCE,
                      f"{len(ev)} discovery results (not evidence origins).", t0, ev, [self.ENDPOINT])


class RestrictedPlatformProvider:
    """LinkedIn / Naukri: no authorized programmatic access is configured, so nothing is fetched."""

    live = False

    def __init__(self, name: str, platform: str) -> None:
        self.name = name
        self.platform = platform

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        return finish(
            self.name, ProviderStatus.ACCESS_RESTRICTED,
            f"{self.platform} prohibits automated access without an authorized partner API; RecruitShield does not scrape it, log in, or bypass CAPTCHAs. "
            f"Check the profile/posting manually and add what you observe as user-reported evidence.",
            t0,
        )


class UserEvidenceProvider:
    name = "user_reported_evidence"
    live = False

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        items = ctx.request.user_evidence
        if not items:
            return finish(self.name, ProviderStatus.NO_EVIDENCE, "No user-reported evidence.", t0)
        ev = []
        for i, u in enumerate(items):
            ev.append(Evidence(
                evidence_id=stable_id("ev", self.name, i, u.dimension.value, u.source_url, u.supporting_text),
                dimension=u.dimension, stance=u.stance, source_url=u.source_url, source_type=u.source_type,
                provider=self.name, upstream_source_id=u.upstream_source_id, supporting_text=u.supporting_text,
                verification_status=VerificationStatus.USER_REPORTED,
            ))
        return finish(self.name, ProviderStatus.SUCCESS, f"{len(ev)} user-reported item(s); not independently fetched.", t0, ev)


class SalaryReferenceProvider:
    name = "public_salary_reference"
    live = False

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        refs = ctx.request.salary_references
        if not refs:
            return finish(self.name, ProviderStatus.NOT_CONFIGURED,
                          "No public salary data source is bundled; supply references (with source URLs) to enable comparison.", t0)
        ev = [
            Evidence(
                evidence_id=stable_id("ev", self.name, i, r.source_url, r.low, r.high),
                dimension=None, source_url=r.source_url, source_type=SourceType.SALARY_REFERENCE, provider=self.name,
                upstream_source_id=r.source_url or r.source_name,
                supporting_text=f"{r.source_name or 'Reference'}: {r.low:g}-{r.high:g} {r.currency}/{r.period} for {r.role or 'unspecified role'} in {r.location or 'unspecified location'}.",
                verification_status=VerificationStatus.USER_REPORTED, attributes=r.model_dump(),
            )
            for i, r in enumerate(refs)
        ]
        return finish(self.name, ProviderStatus.SUCCESS, f"{len(ev)} salary reference(s) supplied.", t0, ev)


def default_providers() -> list:  # type: ignore[type-arg]
    from .ats import GreenhouseProvider, LeverProvider
    from .official import CareersPageProvider, JobUrlProvider, OfficialWebsiteProvider
    from .registry import DnsProvider, RdapProvider

    return [
        UserEvidenceProvider(),
        SalaryReferenceProvider(),
        JobUrlProvider(),
        OfficialWebsiteProvider(),
        CareersPageProvider(),
        GreenhouseProvider(),
        LeverProvider(),
        RdapProvider(),
        DnsProvider(),
        WebSearchProvider(),
        RestrictedPlatformProvider("linkedin", "LinkedIn"),
        RestrictedPlatformProvider("naukri", "Naukri"),
    ]


__all__ = ["Dimension", "default_providers"]
