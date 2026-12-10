# ADR-0008 — Retrieval safety (SSRF and untrusted content)

Status: accepted (Phase 2)

All provider HTTP goes through `InvestigationContext._safe_get` (`providers/safety.py`):
- http/https only, no URL credentials, ports 80/443 only;
- IP literals (incl. legacy shorthand/hex forms such as `127.1`, `169.254`, `0x7f.1`), single-label hosts and
  internal suffixes (`.local`, `.internal`, `.localhost`, `.corp`, `.lan`, `.test`, …) are rejected;
- the host is resolved and every address must be globally routable (no loopback, private, link-local incl.
  169.254.169.254, CGNAT, multicast, reserved, IPv4-mapped IPv6);
- the connection is pinned to a validated address, with TLS SNI and certificate verification on the hostname,
  so a second DNS answer cannot redirect it (DNS rebinding). When an HTTP proxy is configured pinning is not
  possible; validation still runs and the residual risk is documented;
- redirects are followed manually (≤ 5) and each hop is re-validated;
- responses are limited to 1.5 MB (header and streamed), an allow-list of text/JSON content types, 8 s read /
  5 s connect and 15 s total per request;
- retrieved text is NFKC-normalized, stripped of control and bidi characters, truncated, rendered only as text in
  the UI, and instruction-like text is flagged (`untrusted_instruction_like_text`). Model prompts wrap evidence
  in an `<evidence>` block marked as untrusted data.

A user-supplied domain is not assumed official: the website only supports *company existence* when the page
names the company (entity match ≥ 0.65); otherwise the evidence is neutral and labelled
`unverified_user_supplied`. A vacancy not found on a careers page stays neutral (unresolved), never contradicted.
