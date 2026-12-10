"""Public ATS job-board providers (Greenhouse Job Board API, Lever Postings API).

Both APIs are documented as public, unauthenticated GET endpoints:
  * https://docs.greenhouse.io/job-board.html
  * https://github.com/lever/postings-api
"""

from __future__ import annotations

import time
from typing import Any

from ..core.schemas import Dimension, Evidence, ProviderStatus, SourceType, Stance, VerificationStatus
from ..core.text import normalize_text, stable_id
from .base import InvestigationContext, ProviderOutput, finish
from .official import title_similarity
from .safety import sanitize_untrusted

MATCH_THRESHOLD = 0.5


def _best_match(title: str, postings: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float]:
    best, score = None, 0.0
    for p in postings:
        s = title_similarity(title, p["title"])
        if s > score:
            best, score = p, s
    return best, score


def _name_conf(company: str | None, board_name: str | None) -> float | None:
    if not company or not board_name:
        return None
    a, b = set(normalize_text(company).split()), set(normalize_text(board_name).split())
    return 0.95 if a & b else 0.35


class _ATSBase:
    name = "ats"
    host = ""
    live = True

    def tokens(self, ctx: InvestigationContext) -> list[str]:
        raise NotImplementedError

    def list_postings(self, ctx: InvestigationContext, token: str) -> tuple[ProviderStatus, str, list[dict[str, Any]], str | None, list[str]]:
        raise NotImplementedError

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        toks = self.tokens(ctx)
        if not toks:
            return finish(self.name, ProviderStatus.SKIPPED, f"No {self.host} board identifier supplied or discovered.", t0)
        title = ctx.claim("vacancy_title")
        evidence: list[Evidence] = []
        details, reqs, statuses = [], [], []
        for token in toks[:3]:
            status, detail, postings, board_name, urls = self.list_postings(ctx, token)
            reqs += urls
            statuses.append(status)
            details.append(f"{token}: {detail}")
            if status != ProviderStatus.SUCCESS:
                continue
            conf = _name_conf(ctx.claim("company_name"), board_name or token)
            if not title:
                details.append(f"{token}: board has {len(postings)} postings; no vacancy title to match.")
                continue
            best, sim = _best_match(title, postings)
            if best and sim >= MATCH_THRESHOLD:
                evidence.append(Evidence(
                    evidence_id=stable_id("ev", self.name, token, best["id"]),
                    dimension=Dimension.VACANCY, stance=Stance.SUPPORTS, source_url=best.get("url"),
                    source_type=SourceType.ATS_BOARD, provider=self.name,
                    upstream_source_id=f"{self.host}:{token}:{best['id']}",
                    supporting_text=f"{self.host} board '{board_name or token}' lists '{best['title']}' ({best.get('location') or 'location n/a'}).",
                    verification_status=VerificationStatus.RETRIEVED, entity_match_confidence=conf,
                    attributes={"matched_title": best["title"], "title_similarity": sim, "location": best.get("location"),
                                "board": token, "board_name": board_name, "postings_on_board": len(postings)},
                ))
            else:
                evidence.append(Evidence(
                    evidence_id=stable_id("ev", self.name, token, "nomatch", title),
                    dimension=Dimension.VACANCY, stance=Stance.NEUTRAL, source_type=SourceType.ATS_BOARD, provider=self.name,
                    upstream_source_id=f"{self.host}:{token}",
                    supporting_text=f"{self.host} board '{board_name or token}' has {len(postings)} published postings; none closely matches '{title}' (best similarity {sim}).",
                    verification_status=VerificationStatus.RETRIEVED, entity_match_confidence=conf,
                    attributes={"not_listed_on_ats": True, "best_similarity": sim, "board": token},
                ))
        if evidence:
            st = ProviderStatus.SUCCESS if any(e.stance == Stance.SUPPORTS for e in evidence) else ProviderStatus.NO_EVIDENCE
            return finish(self.name, st, "; ".join(details), t0, evidence, reqs)
        priority = (ProviderStatus.ACCESS_RESTRICTED, ProviderStatus.ERROR, ProviderStatus.UNAVAILABLE, ProviderStatus.NO_EVIDENCE)
        st = next((p for p in priority if p in statuses), ProviderStatus.NO_EVIDENCE)
        return finish(self.name, st, "; ".join(details), t0, requests=reqs)


class GreenhouseProvider(_ATSBase):
    name = "greenhouse_board"
    host = "greenhouse"

    def tokens(self, ctx: InvestigationContext) -> list[str]:
        t = [ctx.request.greenhouse_board.strip().lower()] if ctx.request.greenhouse_board else []
        return t + sorted(ctx.discovered.get("greenhouse", set()) - set(t))

    def list_postings(self, ctx, token):  # type: ignore[no-untyped-def]
        base = f"https://boards-api.greenhouse.io/v1/boards/{token}"
        board = ctx.fetch(base, respect_robots=False, expect_json=True)  # documented public API
        board_name = sanitize_untrusted(str(board.json.get("name")), 120)[0] if board.status == ProviderStatus.SUCCESS and isinstance(board.json, dict) else None
        res = ctx.fetch(base + "/jobs", respect_robots=False, expect_json=True)
        if res.status != ProviderStatus.SUCCESS:
            return res.status, res.detail, [], board_name, [base, base + "/jobs"]
        jobs = res.json.get("jobs", []) if isinstance(res.json, dict) else []
        postings = [{"id": str(j.get("id")), "title": sanitize_untrusted(str(j.get("title", "")), 200)[0], "location": (j.get("location") or {}).get("name"),
                     "url": j.get("absolute_url")} for j in jobs if isinstance(j, dict)]
        return ProviderStatus.SUCCESS, f"{len(postings)} postings", postings, board_name, [base, base + "/jobs"]


class LeverProvider(_ATSBase):
    name = "lever_postings"
    host = "lever"

    def tokens(self, ctx: InvestigationContext) -> list[str]:
        t = [ctx.request.lever_company.strip().lower()] if ctx.request.lever_company else []
        return t + sorted(ctx.discovered.get("lever", set()) - set(t))

    def list_postings(self, ctx, token):  # type: ignore[no-untyped-def]
        url = f"https://api.lever.co/v0/postings/{token}?mode=json"
        res = ctx.fetch(url, respect_robots=False, expect_json=True)
        if res.status != ProviderStatus.SUCCESS:
            return res.status, res.detail, [], None, [url]
        items = res.json if isinstance(res.json, list) else []
        postings = [{"id": str(p.get("id")), "title": sanitize_untrusted(str(p.get("text", "")), 200)[0], "location": (p.get("categories") or {}).get("location"),
                     "url": p.get("hostedUrl")} for p in items if isinstance(p, dict)]
        return ProviderStatus.SUCCESS, f"{len(postings)} postings", postings, None, [url]
