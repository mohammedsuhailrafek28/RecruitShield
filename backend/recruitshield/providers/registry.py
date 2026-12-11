"""RDAP and DNS providers.

RDAP is queried through the public bootstrap redirector https://rdap.org
(which forwards to the authoritative registry RDAP server). DNS uses the local
system resolver via dnspython. Domain age and MX records are weak, contextual
signals: new companies have new domains, and MX records only show that a
domain can receive mail.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from ..core.claims import email_domain
from ..core.schemas import Dimension, Evidence, ProviderStatus, SourceType, Stance, VerificationStatus
from ..core.text import stable_id
from .base import InvestigationContext, ProviderOutput, finish

YOUNG_DOMAIN_DAYS = 180


def _parse_date(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


class RdapProvider:
    name = "rdap"
    live = True

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        domain = ctx.claim("company_domain")
        if not domain:
            return finish(self.name, ProviderStatus.SKIPPED, "No company domain supplied.", t0)
        url = f"https://rdap.org/domain/{domain}"
        res = ctx.fetch(url, respect_robots=False, expect_json=True)
        if res.status != ProviderStatus.SUCCESS or not isinstance(res.json, dict):
            return finish(self.name, res.status if res.status != ProviderStatus.SUCCESS else ProviderStatus.ERROR, res.detail or "unexpected RDAP payload", t0, requests=[url])
        events = {e.get("eventAction"): e.get("eventDate") for e in res.json.get("events", []) if isinstance(e, dict)}
        reg = _parse_date(events.get("registration") or "")
        if reg is None:
            return finish(self.name, ProviderStatus.NO_EVIDENCE, "RDAP record has no registration date.", t0, requests=[url])
        age_days = (datetime.now(timezone.utc) - reg).days
        young = age_days < YOUNG_DOMAIN_DAYS
        ev = Evidence(
            evidence_id=stable_id("ev", self.name, domain),
            dimension=Dimension.COMPANY,
            stance=Stance.NEUTRAL if young else Stance.SUPPORTS,
            source_url=res.final_url or url,
            source_type=SourceType.RDAP,
            provider=self.name,
            upstream_source_id=f"rdap:{domain}",
            supporting_text=f"{domain} registered {reg.date().isoformat()} ({age_days} days ago)."
            + (" Recently registered domains warrant extra verification; new businesses also have new domains." if young else ""),
            verification_status=VerificationStatus.RETRIEVED,
            attributes={"registration_date": reg.isoformat(), "domain_age_days": age_days, "young_domain": young,
                        "registrar_events": events},
        )
        return finish(self.name, ProviderStatus.SUCCESS, f"Registration date {reg.date()}", t0, [ev], [url])


class DnsProvider:
    name = "dns"
    live = True

    def __init__(self, resolver=None) -> None:  # type: ignore[no-untyped-def]
        self._resolver = resolver

    def _mx(self, domain: str) -> tuple[ProviderStatus, list[str], str]:
        try:
            import dns.exception
            import dns.resolver
        except ImportError:
            return ProviderStatus.NOT_CONFIGURED, [], "dnspython not installed"
        resolver = self._resolver or dns.resolver.Resolver()
        try:
            ans = resolver.resolve(domain, "MX", lifetime=5.0)
            return ProviderStatus.SUCCESS, sorted(str(r.exchange).rstrip(".") for r in ans), ""
        except dns.resolver.NXDOMAIN:
            return ProviderStatus.UNAVAILABLE, [], "NXDOMAIN"
        except (dns.resolver.NoAnswer, dns.resolver.NoNameservers):
            return ProviderStatus.NO_EVIDENCE, [], "no MX records"
        except dns.exception.Timeout:
            return ProviderStatus.UNAVAILABLE, [], "DNS timeout"
        except dns.exception.DNSException as exc:
            return ProviderStatus.ERROR, [], str(exc)

    def _resolver_trustworthy(self) -> tuple[bool, str]:
        """An NXDOMAIN only means "this domain does not exist" if the resolver can see the real DNS. Offline machines,
        filtering DNS and captive portals answer NXDOMAIN for everything (seen in the ENDGAME offline check, where it turned
        a legitimate recruiter into a contradiction). Canary: a domain that must exist (default iana.org) has to resolve."""
        import os

        try:
            import dns.exception
            import dns.resolver
        except ImportError:
            return False, "dnspython not installed"
        canary = os.environ.get("RECRUITSHIELD_DNS_CANARY", "iana.org")
        resolver = self._resolver or dns.resolver.Resolver()
        try:
            resolver.resolve(canary, "MX", lifetime=5.0)
            return True, ""
        except dns.resolver.NoAnswer:
            return True, ""  # the name exists; the resolver is answering truthfully
        except (dns.exception.DNSException, OSError) as exc:
            return False, f"resolver cannot see public DNS (canary {canary}: {type(exc).__name__})"

    def run(self, ctx: InvestigationContext) -> ProviderOutput:
        t0 = time.perf_counter()
        company = ctx.claim("company_domain")
        remail = ctx.claim("recruiter_email")
        rdom = email_domain(remail) if remail else None
        targets = [d for d in dict.fromkeys([company, rdom]) if d]
        if not targets:
            return finish(self.name, ProviderStatus.SKIPPED, "No domains to resolve.", t0)
        evidence, details, statuses = [], [], []
        trusted: tuple[bool, str] | None = None
        for d in targets:
            st, mx, why = self._mx(d)
            if why == "NXDOMAIN":
                trusted = trusted or self._resolver_trustworthy()
                if not trusted[0]:  # cannot distinguish "does not exist" from "cannot look it up": no evidence either way
                    st, why = ProviderStatus.UNAVAILABLE, trusted[1]
            statuses.append(st)
            details.append(f"{d}: {st.value}{' ' + why if why else ''}")
            if st == ProviderStatus.SUCCESS:
                is_company = d == company
                same = rdom is not None and rdom == company
                dim = Dimension.COMPANY if is_company else Dimension.RECRUITER
                text = f"{d} publishes MX records ({', '.join(mx[:3])})."
                if same and is_company:
                    text += " Recruiter address uses this domain; note that sender addresses can be spoofed."
                evidence.append(Evidence(
                    evidence_id=stable_id("ev", self.name, d),
                    dimension=dim, stance=Stance.SUPPORTS if is_company else Stance.NEUTRAL,
                    source_type=SourceType.DNS, provider=self.name, upstream_source_id=f"dns:{d}",
                    supporting_text=text, verification_status=VerificationStatus.RETRIEVED,
                    attributes={"mx": mx, "domain": d},
                ))
                if same and is_company:
                    evidence.append(Evidence(
                        evidence_id=stable_id("ev", self.name, d, "recruiter"),
                        dimension=Dimension.RECRUITER, stance=Stance.SUPPORTS, source_type=SourceType.DNS,
                        provider=self.name, upstream_source_id=f"dns:{d}",
                        supporting_text=f"Recruiter email domain matches the company domain {d}, which accepts mail.",
                        verification_status=VerificationStatus.RETRIEVED, attributes={"domain": d},
                    ))
            elif st == ProviderStatus.UNAVAILABLE and d == rdom and why == "NXDOMAIN":
                evidence.append(Evidence(
                    evidence_id=stable_id("ev", self.name, d, "nx"),
                    dimension=Dimension.RECRUITER, stance=Stance.CONTRADICTS, source_type=SourceType.DNS,
                    provider=self.name, upstream_source_id=f"dns:{d}",
                    supporting_text=f"Recruiter email domain {d} does not exist in DNS.",
                    verification_status=VerificationStatus.RETRIEVED, attributes={"domain": d, "contradiction_kind": "nonexistent_email_domain"},
                ))
        overall = ProviderStatus.SUCCESS if evidence else next(
            (s for s in (ProviderStatus.ERROR, ProviderStatus.UNAVAILABLE, ProviderStatus.NOT_CONFIGURED, ProviderStatus.NO_EVIDENCE) if s in statuses),
            ProviderStatus.NO_EVIDENCE)
        return finish(self.name, overall, "; ".join(details), t0, evidence)
