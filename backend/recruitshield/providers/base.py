"""Provider framework.

A provider turns an investigation request into evidence. Every run resolves to
exactly one ProviderStatus so the UI and the fusion logic can distinguish
"looked and found nothing" from "could not look".
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from ..core.schemas import Claim, Evidence, InvestigationRequest, ProviderRun, ProviderStatus
from .safety import MAX_BYTES, MAX_REDIRECTS, Resolver, UnsafeTarget, content_type_allowed, resolve_public, system_resolver, validate_url

USER_AGENT = "RecruitShield-Research/0.1 (academic prototype; respects robots.txt)"
TIMEOUT = httpx.Timeout(8.0, connect=5.0)
TOTAL_DEADLINE_S = 15.0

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


def _proxy_configured() -> bool:
    return any(os.environ.get(k) for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"))


@dataclass
class InvestigationContext:
    request: InvestigationRequest
    claims: list[Claim]
    client: httpx.Client
    discovered: dict[str, set[str]] = field(default_factory=dict)  # e.g. {"greenhouse": {"acme"}}
    resolver: Resolver = system_resolver
    pin_connections: bool | None = None  # None -> pin unless an HTTP proxy is configured
    _robots: dict[str, urllib.robotparser.RobotFileParser | None] = field(default_factory=dict)
    requests_log: list[str] = field(default_factory=list)
    blocked_log: list[str] = field(default_factory=list)

    def claim(self, kind: str) -> str | None:
        return next((c.value for c in self.claims if c.kind == kind), None)

    # ---- low-level safe GET (validation, pinning, redirects, size cap) ----
    def _safe_get(self, url: str, accept: str) -> tuple[httpx.Response | None, bytes, str, FetchResult | None]:
        pin = (not _proxy_configured()) if self.pin_connections is None else self.pin_connections
        deadline = time.monotonic() + TOTAL_DEADLINE_S
        current = url
        for _hop in range(MAX_REDIRECTS + 1):
            try:
                u = validate_url(current)
                addrs = resolve_public(u.host, self.resolver)
            except UnsafeTarget as exc:
                self.blocked_log.append(f"{current}: {exc}")
                return None, b"", current, FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, detail=f"blocked by retrieval safety policy: {exc}")
            except LookupError as exc:
                return None, b"", current, FetchResult(ProviderStatus.UNAVAILABLE, url, detail=str(exc))
            headers = {"User-Agent": USER_AGENT, "Accept": accept, "Accept-Encoding": "identity"}
            target = u
            extensions: dict[str, object] = {}
            if pin:
                target = u.copy_with(host=addrs[0])
                headers["Host"] = u.netloc.decode("ascii")
                if u.scheme == "https":
                    extensions["sni_hostname"] = u.host
            remaining = max(0.5, deadline - time.monotonic())
            req = self.client.build_request("GET", target, headers=headers, timeout=httpx.Timeout(min(8.0, remaining), connect=min(5.0, remaining)),
                                            extensions=extensions)
            self.requests_log.append(str(u))
            resp = self.client.send(req, stream=True, follow_redirects=False)
            try:
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                    nxt = str(u.join(resp.headers["location"]))
                    current = nxt
                    continue
                cl = resp.headers.get("content-length")
                if cl and cl.isdigit() and int(cl) > MAX_BYTES:
                    return resp, b"", str(u), FetchResult(ProviderStatus.ERROR, url, resp.status_code, detail=f"response too large ({cl} bytes)")
                if resp.status_code < 400 and not content_type_allowed(resp.headers.get("content-type")):
                    return resp, b"", str(u), FetchResult(ProviderStatus.ERROR, url, resp.status_code, detail=f"content type {resp.headers.get('content-type')} not allowed")
                body = bytearray()
                for chunk in resp.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        return resp, b"", str(u), FetchResult(ProviderStatus.ERROR, url, resp.status_code, detail=f"response exceeded {MAX_BYTES} bytes; truncated read aborted")
                    if time.monotonic() > deadline:
                        return resp, b"", str(u), FetchResult(ProviderStatus.UNAVAILABLE, url, resp.status_code, detail="total time limit exceeded")
                return resp, bytes(body), str(u), None
            finally:
                resp.close()
        return None, b"", current, FetchResult(ProviderStatus.ERROR, url, detail=f"more than {MAX_REDIRECTS} redirects")

    def robots_allows(self, url: str) -> tuple[bool, str]:
        u = httpx.URL(url)
        origin = f"{u.scheme}://{u.host}"
        if origin not in self._robots:
            parser = urllib.robotparser.RobotFileParser()
            result: urllib.robotparser.RobotFileParser | None = parser
            try:
                resp, body, _, err = self._safe_get(origin + "/robots.txt", "text/plain,*/*")
                if err is not None and err.status == ProviderStatus.ACCESS_RESTRICTED and resp is None:
                    result = None  # target itself blocked by safety policy
                elif resp is not None and resp.status_code in (401, 403):
                    result = None  # robots itself restricted -> treat as disallow
                elif resp is None or resp.status_code >= 400 or err is not None:
                    parser.parse([])  # no robots.txt -> allowed
                else:
                    parser.parse(body.decode("utf-8", "replace").splitlines())
            except httpx.HTTPError:
                parser.parse([])  # unreachable robots: the page fetch will report its own failure
            self._robots[origin] = result
        rp = self._robots[origin]
        if rp is None:
            return False, "robots.txt access is restricted or target blocked"
        return rp.can_fetch(USER_AGENT, url), "disallowed by robots.txt"

    def fetch(self, url: str, *, respect_robots: bool = True, expect_json: bool = False) -> FetchResult:
        try:
            validate_url(url)
        except UnsafeTarget as exc:
            self.blocked_log.append(f"{url}: {exc}")
            return FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, detail=f"blocked by retrieval safety policy: {exc}")
        if respect_robots:
            ok, why = self.robots_allows(url)
            if not ok:
                return FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, detail=why)
        try:
            resp, raw, final_url, err = self._safe_get(url, "application/json" if expect_json else "text/html,*/*")
        except httpx.TimeoutException:
            return FetchResult(ProviderStatus.UNAVAILABLE, url, detail="timeout")
        except httpx.ConnectError as exc:
            return FetchResult(ProviderStatus.UNAVAILABLE, url, detail=f"connection failed: {exc}")
        except httpx.HTTPError as exc:
            return FetchResult(ProviderStatus.ERROR, url, detail=f"http error: {exc}")
        if err is not None:
            return err
        assert resp is not None
        code = resp.status_code
        if code in (401, 403, 407, 429, 451):
            return FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, code, detail=f"HTTP {code}")
        if code in (404, 410):
            return FetchResult(ProviderStatus.UNAVAILABLE, url, code, detail=f"HTTP {code}")
        if code >= 400:
            return FetchResult(ProviderStatus.ERROR, url, code, detail=f"HTTP {code}")
        body = raw.decode(resp.encoding or "utf-8", "replace")
        if not expect_json and _CHALLENGE.search(body[:20000]) and len(body) < 30000:
            return FetchResult(ProviderStatus.ACCESS_RESTRICTED, url, code, detail="bot challenge / CAPTCHA page; not bypassed")
        data = None
        if expect_json:
            try:
                data = json.loads(body)
            except ValueError:
                return FetchResult(ProviderStatus.ERROR, url, code, detail="invalid JSON")
        return FetchResult(ProviderStatus.SUCCESS, url, code, body, final_url, json=data)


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
