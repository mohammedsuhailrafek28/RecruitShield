# ADR-0002 — Explicit provider status and access policy

Status: accepted

Every provider call resolves to exactly one of `success`, `no_evidence`, `unavailable`, `access_restricted`,
`not_configured`, `skipped`, `error`. HTTP 401/403/407/429/451, robots.txt disallow and bot-challenge pages map to
`access_restricted` and are never bypassed. 404/410, DNS failures and timeouts map to `unavailable`.

Access policy:
- Official website and careers paths: fetched only on the user-supplied company domain, robots.txt respected.
- Greenhouse Job Board API and Lever Postings API: documented public GET endpoints (no robots check needed; rate limits apply).
- RDAP via `rdap.org` bootstrap; DNS via local resolver (dnspython).
- Web search: only through a permitted API (Brave Search API) with the user's key; results are discovery only.
- LinkedIn and Naukri: no automated access (platform terms; no authorized partner API configured). Users enter
  their own observations as user-reported evidence.
- Live lookups are opt-in per investigation and send only the company domain/name/title, never recruiter messages.
