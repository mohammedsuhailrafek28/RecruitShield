"""Deterministic text utilities shared by claim extraction and duplicate detection."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

_WS = re.compile(r"\s+")
_NON_WORD = re.compile(r"[^\w\s]")
_TRACKING_PARAMS = re.compile(r"^(utm_|gclid|fbclid|ref|refid|trk|src|source)", re.I)


def stable_id(prefix: str, *parts: object) -> str:
    digest = hashlib.sha256("\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()
    return f"{prefix}_{digest[:12]}"


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = _NON_WORD.sub(" ", text)
    return _WS.sub(" ", text).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def shingles(text: str, k: int = 5) -> set[str]:
    tokens = normalize_text(text).split()
    if not tokens:
        return set()
    if len(tokens) < k:
        return {" ".join(tokens)}
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def containment(a: set[str], b: set[str]) -> float:
    """Fraction of the smaller set contained in the larger (detects excerpted copies)."""
    if not a or not b:
        return 0.0
    small, large = (a, b) if len(a) <= len(b) else (b, a)
    return len(small & large) / len(small)


def canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if not parts.netloc:
        return None
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    query = "&".join(
        q for q in parts.query.split("&") if q and not _TRACKING_PARAMS.match(q.split("=", 1)[0])
    )
    path = parts.path.rstrip("/") or "/"
    return urlunsplit(("https", host, path, query, ""))


def registrable_domain(host_or_url: str | None) -> str | None:
    """Approximate eTLD+1 without a public-suffix download (documented limitation)."""
    if not host_or_url:
        return None
    s = host_or_url.strip().lower()
    if "@" in s and "/" not in s:
        s = s.rsplit("@", 1)[1]
    if "//" in s:
        s = urlsplit(s).netloc
    s = s.split(":")[0].strip(".")
    if s.startswith("www."):
        s = s[4:]
    labels = [p for p in s.split(".") if p]
    if len(labels) < 2 or all(lbl.isdigit() or lbl.startswith("0x") for lbl in labels) or ":" in s:
        return None  # IP literals and single-label hosts are not registrable domains
    two_level = {"co.in", "co.uk", "com.au", "co.jp", "com.sg", "org.in", "net.in", "ac.in", "gov.in", "com.br", "co.za"}
    if len(labels) >= 3 and ".".join(labels[-2:]) in two_level:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])
