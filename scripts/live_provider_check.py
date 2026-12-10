"""Live validation of permitted providers against public company domains and public ATS boards.

Run on a machine with normal internet access:
    python scripts/live_provider_check.py
Writes reports/live/live_provider_results.json. Only public, documented endpoints are contacted;
robots.txt is honoured; LinkedIn/Naukri are never contacted. Results describe what was retrievable at
run time and say nothing about whether any company's postings are fraudulent.
"""

from __future__ import annotations

import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

from recruitshield.assessment.pipeline import run_investigation  # noqa: E402
from recruitshield.core.schemas import InvestigationRequest  # noqa: E402
from recruitshield.providers.ats import GreenhouseProvider, LeverProvider  # noqa: E402
from recruitshield.providers.external import RestrictedPlatformProvider  # noqa: E402
from recruitshield.providers.official import CareersPageProvider, OfficialWebsiteProvider  # noqa: E402
from recruitshield.providers.registry import DnsProvider, RdapProvider  # noqa: E402

# Candidate public companies (name, domain, greenhouse board token, lever site). Tokens are guesses that the
# run itself verifies; a wrong guess shows up as 'unavailable', never as evidence.
CANDIDATES = [
    ("GitLab", "gitlab.com", "gitlab", None),
    ("Airbnb", "airbnb.com", "airbnb", None),
    ("Stripe", "stripe.com", "stripe", None),
    ("Discord", "discord.com", "discord", None),
    ("Palantir", "palantir.com", None, "palantir"),
    ("Razorpay", "razorpay.com", None, "razorpay"),
]
SECURITY_PROBES = ["127.0.0.1", "localhost", "169.254.169.254", "internal.corp"]


def first_posting(client: httpx.Client, gh: str | None, lv: str | None) -> str | None:
    try:
        if gh:
            r = client.get(f"https://boards-api.greenhouse.io/v1/boards/{gh}/jobs", timeout=10)
            if r.status_code == 200 and r.json().get("jobs"):
                return str(r.json()["jobs"][0]["title"])
        if lv:
            r = client.get(f"https://api.lever.co/v0/postings/{lv}?mode=json", timeout=10)
            if r.status_code == 200 and r.json():
                return str(r.json()[0]["text"])
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        return None
    return None


def run_case(name: str, domain: str, gh: str | None, lv: str | None, title: str | None) -> dict:
    providers = [OfficialWebsiteProvider(), CareersPageProvider(), GreenhouseProvider(), LeverProvider(), RdapProvider(), DnsProvider(),
                 RestrictedPlatformProvider("linkedin", "LinkedIn"), RestrictedPlatformProvider("naukri", "Naukri")]
    req = InvestigationRequest(company_name=name, company_domain=domain, vacancy_title=title, greenhouse_board=gh, lever_company=lv,
                               live_providers=True, job_text=f"{name} is hiring a {title}." if title else "")
    t0 = time.perf_counter()
    inv = run_investigation(req, providers=providers)
    return {
        "company": name, "domain": domain, "vacancy_title": title, "seconds": round(time.perf_counter() - t0, 1),
        "providers": [{"provider": p.provider, "status": p.status.value, "detail": p.detail[:300], "requests": p.requests} for p in inv.provider_runs],
        "identity": {d.dimension.value: d.status for d in inv.identity},
        "evidence": [{"type": e.source_type.value, "dimension": e.dimension.value if e.dimension else None, "stance": e.stance.value,
                      "text": e.supporting_text[:160], "url": e.source_url, "entity_match": e.entity_match_confidence,
                      "officialness": e.attributes.get("domain_officialness")} for e in inv.evidence],
        "risk": inv.risk.category if inv.risk else None,
    }


def main() -> int:
    out = {"ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "platform": platform.platform(), "python": sys.version.split()[0],
           "note": "Live retrievability check of public sources. Not a fraud assessment of these companies.", "companies": [], "missing_vacancy": [], "security_probes": []}
    with httpx.Client(follow_redirects=False) as client:
        for name, domain, gh, lv in CANDIDATES:
            title = first_posting(client, gh, lv)
            print(f"[{name}] real posting title: {title!r}")
            out["companies"].append(run_case(name, domain, gh, lv, title))
            out["missing_vacancy"].append(run_case(name, domain, gh, lv, "Underwater Basket Weaving Lead (RecruitShield test title)"))
    for host in SECURITY_PROBES:
        inv = run_investigation(InvestigationRequest(company_name="Probe", company_domain=host, live_providers=True),
                                providers=[OfficialWebsiteProvider(), CareersPageProvider(), RdapProvider()])
        out["security_probes"].append({"domain": host, "providers": [{"provider": p.provider, "status": p.status.value, "detail": p.detail[:200]} for p in inv.provider_runs]})
    dest = REPO / "reports" / "live"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "live_provider_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {dest / 'live_provider_results.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
