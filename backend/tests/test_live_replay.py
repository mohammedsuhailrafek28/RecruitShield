"""Replay of real public responses captured on 2026-12-11 (see fixtures/live_captures_2026-12-11.json).

These are regression tests built from live observations, not live tests: the network is simulated with the
captured statuses, titles, redirects, robots rules, RDAP events and Greenhouse postings.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from recruitshield.assessment.pipeline import run_investigation
from recruitshield.core.schemas import InvestigationRequest
from recruitshield.providers.ats import GreenhouseProvider
from recruitshield.providers.official import CareersPageProvider, OfficialWebsiteProvider
from recruitshield.providers.registry import RdapProvider

CAP = json.loads((Path(__file__).parent / "fixtures" / "live_captures_2026-12-11.json").read_text(encoding="utf-8"))
HOSTS = {"gitlab.com": "gitlab.com", "www.airbnb.co.in": "airbnb.co.in", "airbnb.com": "airbnb.com", "discord.com": "discord.com"}


def _html(page: dict) -> str:
    return f"<html><head><title>{page.get('title', '')}</title><meta name=\"description\" content=\"{page.get('description', '')}\"></head><body>{page.get('body_hint', '')}</body></html>"


def handler(req: httpx.Request) -> httpx.Response:
    host = (req.headers.get("host") or req.url.host).lower()
    path = req.url.path
    if host == "rdap.org":
        dom = path.rsplit("/", 1)[-1]
        if dom in CAP["rdap"]:
            return httpx.Response(200, json={"events": CAP["rdap"][dom]}, headers={"content-type": "application/rdap+json"})
        return httpx.Response(404)
    if host == "boards-api.greenhouse.io":
        parts = path.strip("/").split("/")  # v1/boards/<token>[/jobs]
        tok = parts[2] if len(parts) > 2 else ""
        g = CAP["greenhouse"].get(tok)
        if not g:
            return httpx.Response(404)
        return httpx.Response(200, json={"jobs": g["jobs"]} if path.endswith("/jobs") else g["board"])
    site_key = {"gitlab.com": "gitlab.com", "airbnb.com": "airbnb.com", "www.airbnb.com": "airbnb.com", "www.airbnb.co.in": "airbnb.com", "discord.com": "discord.com"}.get(host)
    if site_key is None:
        raise httpx.ConnectError("host not captured", request=req)
    site = CAP["sites"][site_key]
    if host in ("airbnb.com", "www.airbnb.com"):
        return httpx.Response(302, headers={"location": site["redirect_to"] + path})
    if path == "/robots.txt":
        return httpx.Response(200, text=site["robots"], headers={"content-type": "text/plain"})
    page = site["pages"].get(path if path != "" else "/")
    if page is None:
        return httpx.Response(404, text="<title>Not found</title>", headers={"content-type": "text/html"})
    if "error" in page:
        raise httpx.ConnectError(page["error"], request=req)
    if "redirect_to_path" in page:
        return httpx.Response(301, headers={"location": page["redirect_to_path"]})
    return httpx.Response(page["status"], text=_html(page), headers={"content-type": "text/html"})


def investigate(company, domain, title, gh):
    req = InvestigationRequest(company_name=company, company_domain=domain, vacancy_title=title, greenhouse_board=gh, live_providers=True)
    return run_investigation(req, client=httpx.Client(transport=httpx.MockTransport(handler)),
                             providers=[OfficialWebsiteProvider(), CareersPageProvider(), GreenhouseProvider(), RdapProvider()],
                             resolver=lambda h: ["93.184.215.14"])


def dims(inv):
    return {d.dimension.value: d.status for d in inv.identity}


def runs(inv):
    return {r.provider: r for r in inv.provider_runs}


def test_discord_real_posting_supported_and_js_careers_page_neutral():
    inv = investigate("Discord", "discord.com", "Data Engineer", "discord")
    d, r = dims(inv), runs(inv)
    assert d["vacancy_existence"] == "supported"  # Greenhouse board lists the exact title
    assert d["company_existence"] == "supported"  # site names the company + careers page + old domain
    assert r["official_careers_page"].status.value == "success"
    vac_careers = [e for e in inv.evidence if e.provider == "official_careers_page" and e.dimension and e.dimension.value == "vacancy_existence"]
    assert vac_careers and vac_careers[0].stance.value == "neutral"  # JS-rendered list: not found ≠ contradicted
    assert d["recruiter_identity"] == "insufficient_evidence" and d["recruiter_authorization"] == "insufficient_evidence"


def test_discord_nonexistent_title_stays_unresolved():
    inv = investigate("Discord", "discord.com", "Underwater Basket Weaving Lead", "discord")
    d = dims(inv)
    vac = next(x for x in inv.identity if x.dimension.value == "vacancy_existence")
    assert d["vacancy_existence"] == "insufficient_evidence" and vac.contradiction_weight == 0


def test_gitlab_user_profile_at_jobs_is_not_a_careers_page_and_challenge_is_restricted():
    inv = investigate("GitLab", "gitlab.com", "Associate Backend Engineer", "gitlab")
    r = runs(inv)
    assert r["official_website"].status.value == "unavailable"  # '/' not captured -> treated as unreachable
    assert "Stephen Sugden" not in " ".join(e.supporting_text for e in inv.evidence)
    assert dims(inv)["vacancy_existence"] == "supported"  # from the public Greenhouse board
    careers = r["official_careers_page"]
    # Phase 2B fix: gitlab.com/career (a repository titled "career · GitLab") is no longer accepted.
    assert careers.status.value == "no_evidence" and "career" in careers.detail
    assert not [e for e in inv.evidence if e.provider == "official_careers_page"]


def test_airbnb_geo_redirect_is_annotated_and_same_brand_kept():
    inv = investigate("Airbnb", "airbnb.com", "Communications Manager, Trust", "airbnb")
    site = next(e for e in inv.evidence if e.provider == "official_website")
    assert site.attributes["redirected_to_domain"] == "airbnb.co.in" and site.attributes["same_brand_redirect"] is True
    assert site.stance.value == "supports"
    assert dims(inv)["vacancy_existence"] == "supported"


@pytest.mark.parametrize("company,domain,title,gh", [("Discord", "discord.com", "Data Engineer", "discord"), ("Airbnb", "airbnb.com", "Creative Lead, Design", "airbnb")])
def test_no_live_lookup_declares_fraud(company, domain, title, gh):
    inv = investigate(company, domain, title, gh)
    assert inv.risk.category in ("insufficient_evidence", "no_major_indicators_observed")
