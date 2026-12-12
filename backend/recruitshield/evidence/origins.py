"""M01 — source-dependence-aware evidence grouping.

Evidence items that share an upstream origin are merged into one *origin group*
before any counting happens. Merging reasons:

  * same declared/derived upstream_source_id (e.g. ATS job id, syndication feed)
  * same canonical URL
  * exact duplicate supporting text (normalized hash)
  * near-duplicate supporting text (5-shingle Jaccard or containment above threshold)
  * explicit dependency edges (``depends_on``)
  * same controller of live-retrieved sources: the company's website, its careers pages, its own DNS records and its own
    ATS board (board token = the domain's brand label) are all published by the same organisation, so they count once.
    RDAP registry data is kept separate (registry-maintained). Only RETRIEVED evidence is grouped this way; user-reported
    items keep their existing handling.

Search results are *discovery* mechanisms: they are never allowed to form an
origin of their own and never contribute support weight.
"""

from __future__ import annotations

import re
from collections import defaultdict
from urllib.parse import urlsplit

from ..core.schemas import Evidence, OriginGroup, SourceType, VerificationStatus
from ..core.text import canonical_url, containment, content_hash, jaccard, registrable_domain, shingles, stable_id
from .authority import authority_for

NEAR_DUP_JACCARD = 0.6
NEAR_DUP_CONTAINMENT = 0.85
MIN_TOKENS_FOR_TEXT_MATCH = 12  # short boilerplate ("Apply now") must not merge origins


class _UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {i: i for i in items}
        self.reasons: dict[str, set[str]] = defaultdict(set)

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str, reason: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            self.reasons[ra].add(reason)
            return
        if rb < ra:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.reasons[ra] |= self.reasons.pop(rb, set()) | {reason}


def duplicate_pairs(items: list[Evidence]) -> list[tuple[str, str, str, float]]:
    """Return (id_a, id_b, kind, similarity) for exact and near-duplicate supporting texts."""
    out: list[tuple[str, str, str, float]] = []
    prepared = []
    for e in items:
        sh = shingles(e.supporting_text)
        ntok = len(e.supporting_text.split())
        prepared.append((e, content_hash(e.supporting_text) if ntok >= MIN_TOKENS_FOR_TEXT_MATCH else None, sh, ntok))
    for i in range(len(prepared)):
        ei, hi, si, ni = prepared[i]
        if ni < MIN_TOKENS_FOR_TEXT_MATCH:
            continue
        for j in range(i + 1, len(prepared)):
            ej, hj, sj, nj = prepared[j]
            if nj < MIN_TOKENS_FOR_TEXT_MATCH:
                continue
            if hi is not None and hi == hj:
                out.append((ei.evidence_id, ej.evidence_id, "exact_duplicate_text", 1.0))
                continue
            jac = jaccard(si, sj)
            con = containment(si, sj)
            if jac >= NEAR_DUP_JACCARD or con >= NEAR_DUP_CONTAINMENT:
                out.append((ei.evidence_id, ej.evidence_id, "near_duplicate_text", round(max(jac, con), 3)))
    return out


_GENERIC_LABELS = {"www", "com", "org", "net", "io", "co", "in", "uk", "example", "jobs", "careers", "m", "app"}


def _url_keys(url: str | None) -> tuple[set[str], set[str]]:
    """(host labels, numeric ids in path/query) of a source URL."""
    if not url:
        return set(), set()
    try:
        u = urlsplit(url)
    except ValueError:
        return set(), set()
    labels = {lbl for lbl in (u.hostname or "").lower().split(".") if lbl and lbl not in _GENERIC_LABELS}
    ids = set(re.findall(r"\d{3,}", f"{u.path}?{u.query}"))
    return labels, ids


def upstream_matches_url(upstream: str, url: str | None) -> bool:
    """A declared upstream id such as 'feed:jobportal-a:9103' refers to the listing at
    https://jobportal-a.example/view/9103 when it names that host and that listing number."""
    labels, ids = _url_keys(url)
    if not labels or not ids:
        return False
    toks = set(re.split(r"[:/._\s]+", upstream.lower()))
    return bool(toks & labels) and bool(toks & ids)


_SELF_PUBLISHED = {SourceType.OFFICIAL_WEBSITE, SourceType.OFFICIAL_CAREERS, SourceType.DNS}


def controller_key(e: Evidence) -> str | None:
    """Organisation that controls the content of a live-retrieved source, or None if not attributable."""
    if e.verification_status != VerificationStatus.RETRIEVED:
        return None
    if e.source_type == SourceType.ATS_BOARD:
        board = str(e.attributes.get("board") or "").strip().lower()
        return f"org:{board}" if board else None
    if e.source_type in _SELF_PUBLISHED:
        up = (e.upstream_source_id or "").strip().lower()
        dom = None
        for pre in ("site:", "careers:", "dns:"):
            if up.startswith(pre):
                dom = up[len(pre):]
                break
        dom = dom or registrable_domain(e.source_url or "")
        if dom:
            return f"org:{dom.split('.')[0]}"
    return None


def group_origins(items: list[Evidence], dimension_key: str | None = None) -> list[OriginGroup]:
    """Group evidence (already filtered to one dimension) into independent origins."""
    usable = [e for e in items if e.source_type != SourceType.SEARCH_RESULT]
    if not usable:
        return []
    by_id = {e.evidence_id: e for e in usable}
    uf = _UnionFind(list(by_id))

    by_upstream: dict[str, str] = {}
    by_url: dict[str, str] = {}
    for e in usable:
        if e.upstream_source_id:
            key = e.upstream_source_id.strip().lower()
            if key in by_upstream:
                uf.union(by_upstream[key], e.evidence_id, f"shared upstream source '{e.upstream_source_id}'")
            else:
                by_upstream[key] = e.evidence_id
        cu = canonical_url(e.source_url)
        if cu:
            if cu in by_url:
                uf.union(by_url[cu], e.evidence_id, "same canonical URL")
            else:
                by_url[cu] = e.evidence_id
        for dep in e.depends_on:
            if dep in by_id:
                uf.union(dep, e.evidence_id, "declared dependency")

    # Declared upstream ids that point at another item's own URL (syndicated copy -> original listing).
    for e in usable:
        if not e.upstream_source_id:
            continue
        for o in usable:
            if o.evidence_id != e.evidence_id and upstream_matches_url(e.upstream_source_id, o.source_url):
                uf.union(o.evidence_id, e.evidence_id, f"declared upstream '{e.upstream_source_id}' matches source URL")

    for a, b, kind, sim in duplicate_pairs(usable):
        uf.union(a, b, f"{kind.replace('_', ' ')} (similarity {sim})")

    by_controller: dict[str, str] = {}
    for e in usable:
        ctrl = controller_key(e)
        if ctrl is None:
            continue
        if ctrl in by_controller:
            uf.union(by_controller[ctrl], e.evidence_id, f"same publisher ({ctrl[4:]}): self-published sources count once")
        else:
            by_controller[ctrl] = e.evidence_id

    groups: dict[str, list[str]] = defaultdict(list)
    for eid in by_id:
        groups[uf.find(eid)].append(eid)

    result = []
    for root, members in sorted(groups.items()):
        members.sort()
        auth = max(authority_for(by_id[m], dimension_key) for m in members)
        result.append(
            OriginGroup(
                origin_id=stable_id("org", *members),
                evidence_ids=members,
                reasons=sorted(uf.reasons.get(root, set())) or ["single observation"],
                authority=round(auth, 3),
            )
        )
    return result
