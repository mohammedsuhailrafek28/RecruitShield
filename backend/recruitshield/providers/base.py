"""Provider framework.

A provider turns an investigation request into evidence. Every run resolves to
exactly one ProviderStatus so the UI and the fusion logic can distinguish
"looked and found nothing" from "could not look".
"""

from __future__ import annotations

import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from ..core.schemas import Claim, Evidence, InvestigationRequest, ProviderRun, ProviderStatus

USER_AGENT = "RecruitShield-Research/0.1 (academic prototype; respects robots.txt)"
TIMEOUT = httpx.Timeout(8.0, connect=5.0)
MAX_BYTES = 1_500_000

_CHALLENGE = re.compile(r"captcha|cf-challenge|challenge-platform|are you a robot|access denied|enable javascript and cookies", re.I)


@dataclass
class FetchResult:
    status: ProviderStatus
    url: str
    http_status: int | None = None
    text: str = ""
    final_url: str | None = None
    detail: str = ""
    json: object | None = None


@dataclass
class InvestigationContext:
    request: InvestigationRequest
    claims: list[Claim]
    client: httpx.Client
    discovered: dict[str, set[str]] = field(default_factory=dict)  # e.g. {"greenhouse": {"acme"}}
    _robots: dict[str, urllib.robotparser.RobotFileParser | None] = field(default_factory=dict)
    requests_log: list[str] = field(default_factory=list)

    def claim(self, kind: str) -> str | None:
        return next((c.value for c in self.claims if c.kind == kind), None)

    def robots_allows(self, url: str) -> tuple[bool, str]:
        u = httpx.URL(url)
        origin = f"{u.scheme}://{u.host}"
        if origin not in self._robots:
            parser = urllib.robotparser.RobotFileParser()
            result: urllib.robotparser.RobotFileParser | None = parser
            try:
                self.requests_log.append(origin + "/robots.txt")
                r = self.client.get(origin + "/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
                if r.status_code in (401, 403):
                    result = None  # robots itself restricted -> treat as disallow
                elif r.status_code >= 400:
                    parser.parse([])  # no robots.txt -> allowed
                else:
                    parser.parse(r.text.splitlines())
            except httpx.HTTPError:
                parser.parse([])  # unreachable robots: the page fetch will report its own failure
            self._robots[origin] = result
        rp = self._robots[origin]
        if rp is None:
            return False, "robots.txt access is restricted"
        return rp.can_fetch(USER_AGENT, url), "disallowed by robots.txt"

    def fetch(self, url: str, *, respect_robots: bool = True, expect_json: bool = False) -> FetchResult:
        if respect_robots:
            ok, why = self.robots_allows(url)
            if not ok:
                return FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, detail=why)
        self.requests_log.append(url)
        try:
            r = self.client.get(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json" if expect_json else "text/html,*/*"},
                                timeout=TIMEOUT, follow_redirects=True)
        except httpx.TimeoutException:
            return FetchResult(ProviderStatus.UNAVAILABLE, url, detail="timeout")
        except httpx.ConnectError as exc:
            return FetchResult(ProviderStatus.UNAVAILABLE, url, detail=f"connection failed: {exc}")
        except httpx.HTTPError as exc:
            return FetchResult(ProviderStatus.ERROR, url, detail=f"http error: {exc}")
        code = r.status_code
        if code in (401, 403, 407, 429, 451):
            return FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, code, detail=f"HTTP {code}")
        if code in (404, 410):
            return FetchResult(ProviderStatus.UNAVAILABLE, url, code, detail=f"HTTP {code}")
        if code >= 400:
            return FetchResult(ProviderStatus.ERROR, url, code, detail=f"HTTP {code}")
        body = r.text[:MAX_BYTES]
        if not expect_json and _CHALLENGE.search(body[:20000]) and len(body) < 30000:
            return FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, code, detail="bot challenge / CAPTCHA page; not bypassed")
        data = None
        if expect_json:
            try:
                data = r.json()
            except ValueError:
                return FetchResult(ProviderStatus.ERROR, url, code, detail="invalid JSON")
        return FetchResult(ProviderStatus.SUCCESS, url, code, body, str(r.url), json=data)


@dataclass
class ProviderOutput:
    run: ProviderRun
    evidence: list[Evidence] = field(default_factory=list)


class Provider(Protocol):
    name: str
    live: bool  # requires network access

    def run(self, ctx: InvestigationContext) -> ProviderOutput: ...


def finish(name: str, status: ProviderStatus, detail: str, started: float, evidence: list[Evidence] | None = None,
           requests: list[str] | None = None) -> ProviderOutput:
    ev = evidence or []
    return ProviderOutput(
        ProviderRun(
            provider=name,
            status=status,
            detail=detail,
            duration_ms=int((time.perf_counter() - started) * 1000),
            evidence_ids=[e.evidence_id for e in ev],
            requests=requests or [],
        ),
        ev,
    )


_TAG = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>", re.S | re.I)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_META_DESC = re.compile(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)', re.I)


def html_title(html: str) -> str:
    m = _TITLE.search(html)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else ""


def html_description(html: str) -> str:
    m = _META_DESC.search(html)
    return m.group(1).strip()[:300] if m else ""


def html_text(html: str) -> str:
    return re.sub(r"\s+", " ", _TAG.sub(" ", html)).strip()
