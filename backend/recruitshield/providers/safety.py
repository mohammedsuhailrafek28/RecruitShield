"""Retrieval safety: SSRF prevention and untrusted-content handling.

Every outbound request made by a provider passes through ``validate_target``:
  * scheme must be http/https; no credentials in the URL; port 80/443 only;
  * the host must not be an IP literal or name in a private, loopback,
    link-local, multicast, reserved or otherwise non-global range, and must not
    use internal-only suffixes (.local, .internal, .localhost, …);
  * the host is resolved and **every** resolved address must be globally
    routable (blocks DNS names pointing at 127.0.0.1, 169.254.169.254, 10/8 …).
The caller then connects to one of the validated addresses (IP pinning, with
TLS SNI and certificate verification still using the hostname), so a second
DNS answer cannot redirect the connection (DNS-rebinding protection). Each
redirect hop is re-validated. Responses are size-capped, type-checked and
time-boxed.

Retrieved text is untrusted data: it is normalized, truncated, never rendered
as HTML, and instruction-like text is flagged so it is never forwarded to a
model as instructions.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import unicodedata
from collections.abc import Callable

import httpx

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {80, 443}
BLOCKED_SUFFIXES = (".local", ".internal", ".localhost", ".lan", ".home", ".corp", ".intranet", ".arpa", ".test", ".invalid")
BLOCKED_NAMES = {"localhost", "metadata", "metadata.google.internal"}
ALLOWED_CONTENT_TYPES = ("text/html", "text/plain", "application/json", "application/xhtml+xml", "application/rdap+json", "text/xml", "application/xml")
MAX_REDIRECTS = 5
MAX_BYTES = 1_500_000

Resolver = Callable[[str], list[str]]
_NUMERIC_HOST = re.compile(r"^(?:(?:0x[0-9a-f]+|\d+)\.?)+$", re.I)


class UnsafeTarget(ValueError):
    """Raised when a URL or resolved address is not allowed."""


def system_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({str(i[4][0]) for i in infos})


def _ip_is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not (ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_private or ip.is_unspecified)


def validate_url(url: str) -> httpx.URL:
    try:
        u = httpx.URL(url)
    except Exception as exc:  # noqa: BLE001 - any parse failure is unsafe
        raise UnsafeTarget(f"unparseable URL: {exc}") from exc
    if u.scheme not in ALLOWED_SCHEMES:
        raise UnsafeTarget(f"scheme '{u.scheme}' not allowed")
    if u.userinfo:
        raise UnsafeTarget("credentials in URL not allowed")
    host = (u.host or "").rstrip(".").lower()
    if not host:
        raise UnsafeTarget("missing host")
    port = u.port or (443 if u.scheme == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise UnsafeTarget(f"port {port} not allowed")
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None
    if literal is not None or _NUMERIC_HOST.match(host):
        # Also catches legacy shorthand/hex forms (127.1, 169.254, 0x7f.1) that ip_address() rejects
        # but the OS resolver silently turns into IP addresses.
        raise UnsafeTarget("IP-literal hosts are not allowed; use a domain name")
    if host in BLOCKED_NAMES or host.endswith(BLOCKED_SUFFIXES) or "." not in host:
        raise UnsafeTarget(f"host '{host}' is internal-only")
    return u


def resolve_public(host: str, resolver: Resolver) -> list[str]:
    try:
        addrs = resolver(host)
    except (OSError, UnicodeError) as exc:
        raise LookupError(f"DNS resolution failed for {host}: {exc}") from exc
    if not addrs:
        raise LookupError(f"no addresses for {host}")
    bad = [a for a in addrs if not _ip_is_public(ipaddress.ip_address(a))]
    if bad:
        raise UnsafeTarget(f"{host} resolves to non-public address(es) {', '.join(bad)}")
    return addrs


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮⁦-⁩]")
_INJECTION = re.compile(
    r"ignore (?:all |any )?(?:previous|prior|above) instructions|disregard (?:the )?(?:system|previous)|you are (?:now )?(?:an? )?(?:ai|assistant|chatgpt|language model)"
    r"|system prompt|mark this (?:job|company|recruiter) as (?:safe|legitimate|verified)|classify (?:this|it) as (?:safe|legitimate|genuine)",
    re.I,
)


def sanitize_untrusted(text: str, limit: int = 400) -> tuple[str, bool]:
    """Normalize retrieved text for storage/display; return (text, instruction_like_flag)."""
    t = unicodedata.normalize("NFKC", text or "")
    t = _CTRL.sub("", t)
    t = re.sub(r"\s+", " ", t).strip()
    flagged = bool(_INJECTION.search(t))
    return t[:limit], flagged


def content_type_allowed(ct: str | None) -> bool:
    if not ct:
        return True  # some public APIs omit it; size and parse checks still apply
    return ct.split(";")[0].strip().lower() in ALLOWED_CONTENT_TYPES
