"""Official website, official careers page and job-URL providers (live, robots-respecting)."""

from __future__ import annotations

import re
import time
from typing import Any

from ..core.schemas import Dimension, Evidence, ProviderStatus, SourceType, Stance, VerificationStatus
from ..core.text import normalize_text, registrable_domain, stable_id
from .base import InvestigationContext, ProviderOutput, finish, html_description, html_text, html_title
from .safety import sanitize_untrusted

OFFICIAL_NAME_MATCH = 0.65  # below this the site does not clearly identify as the named company

CAREER_PATHS = ("/careers", "/jobs", "/career", "/careers/jobs", "/join-us", "/work-with-us")
CAREER_HOST_PREFIXES = ("careers", "jobs")  # careers.<domain>, jobs.<domain>
# A page only counts as a careers page if its title or main heading says so. Live check (2026-12-11):
# gitlab.com/jobs is a user profile and gitlab.com/career a repository — same domain, not careers pages.
CAREERS_MARKER = re.compile(r"\b(?:careers?|jobs?|join (?:us|our team)|open (?:roles|positions)|work (?:with|at) us|we(?:'| a)re hiring|vacanc(?:y|ies)|openings)\b", re.I)
_H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S | re.I)
# Positive evidence that a page actually advertises jobs (title, description or body).
JOB_CUES = re.compile(r"\b(?:apply(?: now| for)?|open (?:roles|positions)|job openings|current openings|view (?:all )?(?:jobs|roles|openings)|"
                      r"we(?:'| a)re hiring|join (?:us|our team)|life at|career opportunities|explore (?:jobs|roles|careers))\b", re.I)
# Structural signs of a code-hosting repository or a user/profile page served on the same domain.
NON_CAREERS_CUES = re.compile(r"\b(?:commits?|branch(?:es)?|forks?|forked|merge requests?|pull requests?|repository|readme|"
                              r"followers|following|contributions|member since|joined on|clone)\b", re.I)
ATS_HOSTS = {
    "greenhouse": re.compile(r"(?:boards|job-boards)\.greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)", re.I),
    "lever": re.compile(r"jobs\.(?:eu\.)?lever\.co/([A-Za-z0-9_-]+)", re.I),
}
JOB_BOARD_HOSTS = ("linkedin.com", "naukri.com", "indeed.", "monster", "glassdoor.", "foundit.", "shine.com", "timesjobs.com", "internshala.com", "apna.co", "workindia.in")


def _name_match(company: str | None, text: str) -> float | None:
    if not company:
        return None
    toks = [t for t in normalize_text(company).split() if t not in {"pvt", "ltd", "private", "limited", "inc", "llp", "technologies", "solutions"}]
    if not toks:
        return None
    hay = normalize_text(text)
    hits = sum(1 for t in toks if t in hay)
    return round(0.3 + 0.65 * hits / len(toks), 2)


def title_similarity(a: str, b: str) -> float:
    ta, tb = set(normalize_text(a).split()), set(normalize_text(b).split())
    if not ta or not tb:
        return 0.0
    return round(len(ta & tb) / len(ta | tb), 3)


class OfficialWebsiteProvider:
    name = "official_website"
    live = True

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        domain = ctx.claim("company_domain")
        if not domain:
            return finish(self.name, ProviderStatus.SKIPPED, "No company domain supplied.", t0)
        url = f"https://{domain}/"
        res = ctx.fetch(url)
        if res.status != ProviderStatus.SUCCESS:
            return finish(self.name, res.status, res.detail, t0, requests=[url])
        title, t_flag = sanitize_untrusted(html_title(res.text), 200)
        desc, d_flag = sanitize_untrusted(html_description(res.text), 300)
        match = _name_match(ctx.claim("company_name"), title + " " + desc + " " + html_text(res.text)[:5000])
        for host, pat in ATS_HOSTS.items():
            for m in pat.finditer(res.text):
                ctx.discovered.setdefault(host, set()).add(m.group(1).lower())
        final_dom = registrable_domain(res.final_url or url)
        cross = bool(final_dom and final_dom != domain)
        same_brand = cross and final_dom is not None and final_dom.split(".")[0] == domain.split(".")[0]
        consistent = match is not None and match >= OFFICIAL_NAME_MATCH and (not cross or same_brand)
        ctx.discovered.setdefault("domain_name_match", set()).add(str(match))
        officialness = "name_consistent_but_unverified" if consistent else "unverified_user_supplied"
        ev = Evidence(
            evidence_id=stable_id("ev", self.name, res.final_url or url),
            dimension=Dimension.COMPANY,
            stance=Stance.SUPPORTS if consistent else Stance.NEUTRAL,
            source_url=res.final_url or url,
            source_type=SourceType.OFFICIAL_WEBSITE,
            provider=self.name,
            upstream_source_id=f"site:{domain}",
            supporting_text=((title + " — " + desc).strip(" —") or "Website responded (no title).")
            + ("" if consistent else f" [The site does not clearly identify itself as '{ctx.claim('company_name') or 'the named company'}'.]"),
            verification_status=VerificationStatus.RETRIEVED,
            entity_match_confidence=match,
            attributes={"http_status": res.http_status, "domain": domain, "domain_officialness": officialness,
                        "redirected_to_domain": final_dom if cross else None, "same_brand_redirect": same_brand,
                        "untrusted_instruction_like_text": t_flag or d_flag,
                        "note": "Domain was supplied by the user. RecruitShield checks that the site names the company, but does not establish that it is the company's official domain."},
        )
        return finish(self.name, ProviderStatus.SUCCESS, f"Fetched {res.final_url or url}", t0, [ev], [url])


class CareersPageProvider:
    name = "official_careers_page"
    live = True

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        domain = ctx.claim("company_domain")
        if not domain:
            return finish(self.name, ProviderStatus.SKIPPED, "No company domain supplied.", t0)
        title_claim = ctx.claim("vacancy_title")
        tried: list[str] = []
        statuses: list[ProviderStatus] = []
        rejected: list[str] = []
        candidates = [f"https://{domain}{p}" for p in CAREER_PATHS] + [f"https://{h}.{domain}/" for h in CAREER_HOST_PREFIXES]
        for url in candidates:
            tried.append(url)
            res = ctx.fetch(url)
            statuses.append(res.status)
            if res.status != ProviderStatus.SUCCESS:
                continue
            final_dom = registrable_domain(res.final_url or url)
            for host, pat in ATS_HOSTS.items():
                for m in pat.finditer(res.text):
                    ctx.discovered.setdefault(host, set()).add(m.group(1).lower())
            text = html_text(res.text)
            site_match = _name_match(ctx.claim("company_name"), html_title(res.text) + " " + text[:5000])
            ev_common: dict[str, Any] = dict(
                source_url=res.final_url or url,
                provider=self.name,
                verification_status=VerificationStatus.RETRIEVED,
                entity_match_confidence=site_match,
            )
            if final_dom and final_dom != domain and not any(p.search(res.final_url or "") for p in ATS_HOSTS.values()):
                rejected.append(f"{url} redirected off the supplied domain to {res.final_url}")
                continue
            h1 = _H1.search(res.text)
            heading = html_title(res.text) + " " + (re.sub(r"<[^>]+>", " ", h1.group(1)) if h1 else "")
            page_title = sanitize_untrusted(html_title(res.text), 80)[0]
            if not CAREERS_MARKER.search(heading):
                rejected.append(f"{url} exists but does not present itself as a careers page (title: {page_title!r})")
                continue
            scan = f"{html_title(res.text)} {html_description(res.text)} {text[:20000]}"
            non_careers = {m.group(0).lower() for m in NON_CAREERS_CUES.finditer(scan)}
            has_ats = any(p.search(res.text) for p in ATS_HOSTS.values())
            if len(non_careers) >= 2 or not (JOB_CUES.search(scan) or has_ats):
                why = f"looks like a repository/profile page ({', '.join(sorted(non_careers))})" if len(non_careers) >= 2 else "no job-listing cues (apply/openings/ATS link)"
                rejected.append(f"{url} titled {page_title!r} rejected: {why}")
                continue
            evidence: list[Evidence] = []
            if title_claim:
                found = normalize_text(title_claim) in normalize_text(text)
                if found:
                    evidence.append(Evidence(
                        evidence_id=stable_id("ev", self.name, url, "title"),
                        dimension=Dimension.VACANCY, stance=Stance.SUPPORTS, source_type=SourceType.OFFICIAL_CAREERS,
                        upstream_source_id=f"careers:{domain}", supporting_text=f"Careers page on the supplied domain lists '{title_claim}'.",
                        attributes={"matched_title": title_claim, "title_similarity": 1.0}, **ev_common))
                else:
                    evidence.append(Evidence(
                        evidence_id=stable_id("ev", self.name, url, "notfound"),
                        dimension=Dimension.VACANCY, stance=Stance.NEUTRAL, source_type=SourceType.OFFICIAL_CAREERS,
                        upstream_source_id=f"careers:{domain}",
                        supporting_text=f"Careers page retrieved but '{title_claim}' not found in static HTML (page may render jobs with JavaScript or via an ATS).",
                        attributes={"not_listed_in_static_html": True}, **ev_common))
            evidence.append(Evidence(
                evidence_id=stable_id("ev", self.name, url, "exists"),
                dimension=Dimension.COMPANY, stance=Stance.SUPPORTS, source_type=SourceType.OFFICIAL_CAREERS,
                upstream_source_id=f"site:{domain}", supporting_text=f"Careers page exists on {domain}: {sanitize_untrusted(html_title(res.text), 150)[0]}",
                **ev_common))
            return finish(self.name, ProviderStatus.SUCCESS, f"Careers page found at {res.final_url or url}", t0, evidence, tried)
        if rejected:
            return finish(self.name, ProviderStatus.NO_EVIDENCE, "No careers page identified. " + "; ".join(rejected[:4]), t0, requests=tried)
        if ProviderStatus.ACCESS_RESTRICTED in statuses:
            return finish(self.name, ProviderStatus.ACCESS_RESTRICTED, "Careers paths restricted (robots/authorization); not bypassed.", t0, requests=tried)
        if all(s == ProviderStatus.UNAVAILABLE for s in statuses):
            return finish(self.name, ProviderStatus.UNAVAILABLE, "No careers page at common paths.", t0, requests=tried)
        return finish(self.name, ProviderStatus.ERROR, "Careers lookup failed: " + ", ".join(s.value for s in statuses), t0, requests=tried)


class JobUrlProvider:
    """Classifies the submitted job URL; fetches it only when it is on the official domain or a public ATS."""

    name = "job_posting_url"
    live = True

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        url = ctx.claim("job_url")
        if not url:
            return finish(self.name, ProviderStatus.SKIPPED, "No job URL supplied.", t0)
        dom = registrable_domain(url)
        company_dom = ctx.claim("company_domain")
        for host, pat in ATS_HOSTS.items():
            m = pat.search(url)
            if m:
                ctx.discovered.setdefault(host, set()).add(m.group(1).lower())
                return finish(self.name, ProviderStatus.NO_EVIDENCE, f"URL is a public {host} posting; verified through the {host} provider.", t0)
        if dom and any(h in dom for h in JOB_BOARD_HOSTS):
            return finish(self.name, ProviderStatus.ACCESS_RESTRICTED,
                          f"{dom} is a third-party job platform; automated retrieval is not performed (platform terms). Open it manually and record findings as user-reported evidence.", t0)
        if not company_dom or dom != company_dom:
            return finish(self.name, ProviderStatus.NO_EVIDENCE,
                          f"URL host {dom} is not the supplied company domain; not fetched as official evidence.", t0)
        res = ctx.fetch(url)
        if res.status != ProviderStatus.SUCCESS:
            return finish(self.name, res.status, res.detail, t0, requests=[url])
        title = ctx.claim("vacancy_title")
        page_title, _ = sanitize_untrusted(html_title(res.text), 200)
        sim = title_similarity(title, page_title) if title else None
        ev = Evidence(
            evidence_id=stable_id("ev", self.name, res.final_url or url),
            dimension=Dimension.VACANCY, stance=Stance.SUPPORTS if (sim is None or sim >= 0.5) else Stance.NEUTRAL,
            source_url=res.final_url or url, source_type=SourceType.OFFICIAL_CAREERS, provider=self.name,
            upstream_source_id=f"url:{res.final_url or url}", supporting_text=f"Posting page on official domain: {page_title}",
            verification_status=VerificationStatus.RETRIEVED,
            attributes={"matched_title": page_title, "title_similarity": sim if sim is not None else 1.0},
        )
        return finish(self.name, ProviderStatus.SUCCESS, f"Fetched {url}", t0, [ev], [url])
