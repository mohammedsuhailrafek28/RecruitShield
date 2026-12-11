"""Provider status semantics with mocked HTTP (no live network in tests)."""

from __future__ import annotations

import json

import httpx
import pytest

from recruitshield.core.claims import extract_claims
from recruitshield.core.schemas import InvestigationRequest, ProviderStatus, RecruiterInput, Stance
from recruitshield.providers.ats import GreenhouseProvider, LeverProvider
from recruitshield.providers.base import InvestigationContext
from recruitshield.providers.external import RestrictedPlatformProvider, WebSearchProvider
from recruitshield.providers.official import CareersPageProvider, JobUrlProvider, OfficialWebsiteProvider
from recruitshield.providers.registry import DnsProvider, RdapProvider

DOM = "northwind-analytica.example"


PUBLIC_IP = "93.184.215.14"  # documentation-style public address; DNS is faked in tests


def fake_resolver(host: str) -> list[str]:
    return [PUBLIC_IP]


def ctx(handler, pin: bool = True, resolver=fake_resolver, **kw) -> InvestigationContext:
    req = InvestigationRequest(company_name="Northwind Analytica", company_domain=DOM, vacancy_title="Data Analyst", live_providers=True, **kw)
    return InvestigationContext(request=req, claims=extract_claims(req), client=httpx.Client(transport=httpx.MockTransport(handler)),
                                resolver=resolver, pin_connections=pin)


def host_of(request: httpx.Request) -> str:
    return request.headers.get("host") or request.url.host


def site(routes: dict[str, tuple[int, str]]):
    def handler(request: httpx.Request) -> httpx.Response:
        key = f"{host_of(request)}{request.url.path}"
        code, body = routes.get(key, (404, "not found"))
        ctype = "application/json" if body.startswith(("{", "[")) else "text/html"
        return httpx.Response(code, text=body, headers={"content-type": ctype})
    return handler


HOME = "<html><title>Northwind Analytica — Data products</title><meta name='description' content='Analytics consultancy'>" \
       "<a href='https://boards.greenhouse.io/northwind'>Jobs</a></html>"


def test_official_website_success_and_ats_discovery():
    c = ctx(site({f"{DOM}/": (200, HOME), f"{DOM}/robots.txt": (200, "User-agent: *\nAllow: /")}))
    out = OfficialWebsiteProvider().run(c)
    assert out.run.status == ProviderStatus.SUCCESS
    e = out.evidence[0]
    assert e.stance == Stance.SUPPORTS and e.entity_match_confidence and e.entity_match_confidence > 0.9
    assert "northwind" in c.discovered["greenhouse"]


@pytest.mark.parametrize("code,expected", [(403, ProviderStatus.ACCESS_RESTRICTED), (429, ProviderStatus.ACCESS_RESTRICTED),
                                           (404, ProviderStatus.UNAVAILABLE), (500, ProviderStatus.ERROR)])
def test_http_status_mapping(code, expected):
    c = ctx(site({f"{DOM}/": (code, "x")}))
    assert OfficialWebsiteProvider().run(c).run.status == expected


def test_robots_disallow_is_respected():
    c = ctx(site({f"{DOM}/": (200, HOME), f"{DOM}/robots.txt": (200, "User-agent: *\nDisallow: /")}))
    out = OfficialWebsiteProvider().run(c)
    assert out.run.status == ProviderStatus.ACCESS_RESTRICTED and "robots" in out.run.detail
    assert f"https://{DOM}/" not in [u for u in c.requests_log if not u.endswith("robots.txt")]


def test_captcha_page_is_access_restricted_not_bypassed():
    c = ctx(site({f"{DOM}/": (200, "<html><div class='cf-challenge'>Are you a robot?</div></html>")}))
    assert OfficialWebsiteProvider().run(c).run.status == ProviderStatus.ACCESS_RESTRICTED


def test_connection_failure_is_unavailable():
    def boom(request):
        raise httpx.ConnectError("dns failure", request=request)
    assert OfficialWebsiteProvider().run(ctx(boom)).run.status == ProviderStatus.UNAVAILABLE


def test_careers_page_found_but_title_absent_is_neutral_not_contradiction():
    c = ctx(site({f"{DOM}/careers": (200, "<title>Careers</title><h2>Open positions</h2><p>Software Engineer</p>")}))
    out = CareersPageProvider().run(c)
    assert out.run.status == ProviderStatus.SUCCESS
    vac = [e for e in out.evidence if e.dimension and e.dimension.value == "vacancy_existence"]
    assert vac and vac[0].stance == Stance.NEUTRAL


def test_careers_page_lists_title():
    c = ctx(site({f"{DOM}/jobs": (200, "<title>Jobs</title><p>Apply now</p><li>Data Analyst - Chennai</li>")}))
    out = CareersPageProvider().run(c)
    assert any(e.stance == Stance.SUPPORTS and e.dimension.value == "vacancy_existence" for e in out.evidence)


def test_greenhouse_match_and_no_match():
    board = json.dumps({"name": "Northwind Analytica"})
    jobs = json.dumps({"jobs": [{"id": 11, "title": "Data Analyst", "location": {"name": "Chennai"}, "absolute_url": "https://boards.greenhouse.io/northwind/jobs/11"}]})
    routes = {"boards-api.greenhouse.io/v1/boards/northwind": (200, board), "boards-api.greenhouse.io/v1/boards/northwind/jobs": (200, jobs)}
    out = GreenhouseProvider().run(ctx(site(routes), greenhouse_board="northwind"))
    assert out.run.status == ProviderStatus.SUCCESS
    e = out.evidence[0]
    assert e.upstream_source_id == "greenhouse:northwind:11" and e.entity_match_confidence == 0.95
    jobs2 = json.dumps({"jobs": [{"id": 12, "title": "Plant Operator", "location": {"name": "Pune"}}]})
    routes["boards-api.greenhouse.io/v1/boards/northwind/jobs"] = (200, jobs2)
    out2 = GreenhouseProvider().run(ctx(site(routes), greenhouse_board="northwind"))
    assert out2.run.status == ProviderStatus.NO_EVIDENCE and out2.evidence[0].stance == Stance.NEUTRAL


def test_lever_unavailable_and_skip():
    assert LeverProvider().run(ctx(site({}), lever_company="nobody")).run.status == ProviderStatus.UNAVAILABLE
    assert LeverProvider().run(ctx(site({}))).run.status == ProviderStatus.SKIPPED


def test_lever_match():
    body = json.dumps([{"id": "abc", "text": "Data Analyst", "categories": {"location": "Chennai"}, "hostedUrl": "https://jobs.lever.co/nw/abc"}])
    out = LeverProvider().run(ctx(site({"api.lever.co/v0/postings/nw": (200, body)}), lever_company="nw"))
    assert out.run.status == ProviderStatus.SUCCESS and out.evidence[0].attributes["location"] == "Chennai"


def test_rdap_young_domain_is_neutral():
    body = json.dumps({"events": [{"eventAction": "registration", "eventDate": "2026-11-20T00:00:00Z"}]})
    out = RdapProvider().run(ctx(site({f"rdap.org/domain/{DOM}": (200, body)})))
    assert out.run.status == ProviderStatus.SUCCESS
    assert out.evidence[0].stance == Stance.NEUTRAL and out.evidence[0].attributes["young_domain"]


def test_rdap_old_domain_supports_company():
    body = json.dumps({"events": [{"eventAction": "registration", "eventDate": "2009-01-01T00:00:00Z"}]})
    out = RdapProvider().run(ctx(site({f"rdap.org/domain/{DOM}": (200, body)})))
    assert out.evidence[0].stance == Stance.SUPPORTS


class FakeResolver:
    def __init__(self, table):
        self.table = table

    def resolve(self, domain, rtype, lifetime=5.0):
        import dns.resolver
        v = self.table.get(domain)
        if v == "NX":
            raise dns.resolver.NXDOMAIN()
        if v is None:
            raise dns.resolver.NoAnswer()

        class R:
            def __init__(self, x):
                self.exchange = x + "."
        return [R(x) for x in v]


def test_dns_mx_and_nxdomain_recruiter():
    c = ctx(site({}), recruiter=RecruiterInput(email="hr@nw-fake-mail.example"))
    out = DnsProvider(FakeResolver({DOM: ["mx1." + DOM], "nw-fake-mail.example": "NX"})).run(c)
    assert out.run.status == ProviderStatus.SUCCESS
    assert any(e.stance == Stance.CONTRADICTS and e.attributes.get("contradiction_kind") == "nonexistent_email_domain" for e in out.evidence)


def test_restricted_platforms_and_unconfigured_search(monkeypatch):
    monkeypatch.delenv("RECRUITSHIELD_SEARCH_PROVIDER", raising=False)
    c = ctx(site({}))
    assert RestrictedPlatformProvider("linkedin", "LinkedIn").run(c).run.status == ProviderStatus.ACCESS_RESTRICTED
    assert WebSearchProvider().run(c).run.status == ProviderStatus.NOT_CONFIGURED


def test_search_results_are_discovery_only(monkeypatch):
    monkeypatch.setenv("RECRUITSHIELD_SEARCH_PROVIDER", "brave")
    monkeypatch.setenv("BRAVE_SEARCH_API_KEY", "test-key")
    body = json.dumps({"web": {"results": [{"url": "https://board.example/j/1", "title": "Data Analyst at Northwind"}]}})
    out = WebSearchProvider().run(ctx(site({"api.search.brave.com/res/v1/web/search": (200, body)})))
    assert out.run.status == ProviderStatus.SUCCESS
    assert out.evidence[0].source_type.value == "search_result" and out.evidence[0].dimension is None


def test_job_url_on_job_board_is_not_fetched():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, text="x")
    out = JobUrlProvider().run(ctx(handler, job_url="https://www.linkedin.com/jobs/view/123"))
    assert out.run.status == ProviderStatus.ACCESS_RESTRICTED and seen == []


@pytest.mark.parametrize("html", [
    "<title>careers \u00b7 CodeHost</title><p>README.md</p><p>12 commits</p><p>3 branches</p><p>Fork</p>",
    "<title>Jobs \u00b7 CodeHost</title><p>Member since 2019</p><p>120 followers</p><p>Contributions in the last year</p>",
    "<title>career \u00b7 GitLab</title><meta name='description' content='careers docs'>",
])
def test_repository_and_profile_pages_are_not_careers_pages(html):
    c = ctx(site({f"{DOM}/careers": (200, html)}))
    out = CareersPageProvider().run(c)
    assert out.run.status == ProviderStatus.NO_EVIDENCE and not out.evidence
    assert "rejected" in out.run.detail


def test_real_careers_page_with_ats_link_accepted_without_apply_wording():
    html = "<title>Careers at Northwind Analytica</title><a href='https://boards.greenhouse.io/northwind'>Openings</a>"
    c = ctx(site({f"{DOM}/careers": (200, html)}))
    out = CareersPageProvider().run(c)
    assert out.run.status == ProviderStatus.SUCCESS and "northwind" in c.discovered["greenhouse"]


def test_dns_nxdomain_from_a_blind_resolver_is_not_evidence():
    """ENDGAME defect: offline/filtering resolvers answer NXDOMAIN for everything; that must not contradict the recruiter."""
    c = ctx(site({}), recruiter=RecruiterInput(email="hr@nw-fake-mail.example"))
    out = DnsProvider(FakeResolver({DOM: "NX", "nw-fake-mail.example": "NX", "iana.org": "NX"})).run(c)
    assert not any(e.stance == Stance.CONTRADICTS for e in out.evidence)
    assert out.run.status == ProviderStatus.UNAVAILABLE and "cannot see public DNS" in out.run.detail


def test_dns_nxdomain_with_healthy_resolver_still_contradicts():
    c = ctx(site({}), recruiter=RecruiterInput(email="hr@nw-fake-mail.example"))
    out = DnsProvider(FakeResolver({DOM: ["mx1." + DOM], "nw-fake-mail.example": "NX", "iana.org": ["mx.iana.org"]})).run(c)
    assert any(e.attributes.get("contradiction_kind") == "nonexistent_email_domain" for e in out.evidence)
