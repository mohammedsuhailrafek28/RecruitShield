"""Contradiction detection across claims and evidence."""

from __future__ import annotations

from ..core.schemas import Claim, Contradiction, DimensionAssessment, Evidence, Stance
from ..core.text import normalize_text

# A "location" field often mixes geography ("Austin, TX") with the workplace arrangement ("In-Office", "Remote", "Hybrid").
# They are different facts: "Austin, TX" and "In-Office" do not contradict each other. Geography is compared only with
# geography; arrangement only with arrangement, and only an explicit remote-versus-onsite clash counts.
_ARRANGEMENT_PHRASES: list[tuple[str, str]] = [
    ("work from home", "remote"), ("fully remote", "remote"), ("remote first", "remote"), ("remote", "remote"), ("wfh", "remote"),
    ("anywhere", "remote"), ("distributed", "remote"),
    ("work from office", "onsite"), ("in office", "onsite"), ("office based", "onsite"), ("on site", "onsite"), ("onsite", "onsite"),
    ("in person", "onsite"), ("wfo", "onsite"),
    ("hybrid", "hybrid"), ("flexible", "hybrid"),
]
_GEO_STOP = {"the", "a", "an", "and", "of", "for", "in", "at", "team", "senior", "junior", "office", "offices", "location", "locations",
             "based", "or", "multiple", "various", "any", "hq", "headquarters", "city", "area", "metro", "greater"}
# country/region-only words: a country alone is not comparable with a city ("USA" vs "Austin, TX" is not a contradiction)
_BROAD = {"usa", "us", "united", "states", "america", "uk", "kingdom", "india", "canada", "germany", "europe", "emea", "apac", "amer",
          "americas", "north", "south", "east", "west", "global", "worldwide", "international"}
_ALIASES = {"bangalore": "bengaluru", "bombay": "mumbai", "madras": "chennai", "gurgaon": "gurugram", "nyc": "new york",
            "sf": "san francisco", "texas": "tx", "california": "ca", "washington": "wa"}


def split_location(s: str) -> tuple[set[str], set[str]]:
    """Return (geography tokens, arrangement labels) for a free-text location string."""
    text = f" {normalize_text(s)} "
    arrangement: set[str] = set()
    for phrase, label in _ARRANGEMENT_PHRASES:
        if f" {phrase} " in text:
            arrangement.add(label)
            text = text.replace(f" {phrase} ", " ")
    geo: set[str] = set()
    for t in text.split():
        t = _ALIASES.get(t, t)
        geo.update(x for x in t.split() if x not in _GEO_STOP and len(x) > 1)
    return geo, arrangement


def location_conflict(claimed: str, source: str) -> str | None:
    """'location_mismatch', 'work_arrangement_mismatch' or None. Conservative: only clear, comparable disagreements."""
    cg, ca = split_location(claimed)
    sg, sa = split_location(source)
    c_specific, s_specific = cg - _BROAD, sg - _BROAD
    if c_specific and s_specific and not (cg & sg):
        return "location_mismatch"
    if {"remote", "onsite"} <= (ca | sa) and ca and sa and ca.isdisjoint(sa) and "hybrid" not in (ca | sa):
        return "work_arrangement_mismatch"
    return None


def detect(claims: list[Claim], evidence: list[Evidence], identity: list[DimensionAssessment]) -> list[Contradiction]:
    out: list[Contradiction] = []

    for d in identity:
        if d.status == "conflicting":
            sup = [e.evidence_id for e in evidence if e.dimension == d.dimension and e.stance == Stance.SUPPORTS]
            con = [e.evidence_id for e in evidence if e.dimension == d.dimension and e.stance == Stance.CONTRADICTS]
            out.append(
                Contradiction(
                    kind="stance_conflict",
                    description=f"Independent sources disagree about {d.dimension.value.replace('_', ' ')}.",
                    evidence_ids=sup + con,
                    dimension=d.dimension,
                )
            )

    claimed_title = next((c.value for c in claims if c.kind == "vacancy_title"), None)
    claimed_loc = next((c.value for c in claims if c.kind == "vacancy_location"), None)
    for e in evidence:
        attrs = e.attributes
        if attrs.get("posting_state") == "closed":
            out.append(
                Contradiction(
                    kind="vacancy_closed_at_source",
                    description=f"Source reports the posting as closed: {e.source_url or e.provider}.",
                    evidence_ids=[e.evidence_id],
                    dimension=e.dimension,
                )
            )
        if claimed_loc and attrs.get("location") and e.stance == Stance.SUPPORTS:
            kind = location_conflict(claimed_loc, str(attrs["location"]))
            if kind:
                what = "location" if kind == "location_mismatch" else "work arrangement"
                out.append(
                    Contradiction(
                        kind=kind,
                        description=f"Claimed {what} '{claimed_loc}' differs from the source's '{attrs['location']}'.",
                        evidence_ids=[e.evidence_id],
                        dimension=e.dimension,
                    )
                )
        if claimed_title and attrs.get("matched_title") and attrs.get("title_similarity", 1.0) < 0.5:
            out.append(
                Contradiction(
                    kind="title_mismatch",
                    description=f"Closest official posting '{attrs['matched_title']}' only partially matches claimed title '{claimed_title}'.",
                    evidence_ids=[e.evidence_id],
                    dimension=e.dimension,
                )
            )
        if attrs.get("contradiction_kind"):
            out.append(
                Contradiction(
                    kind=str(attrs["contradiction_kind"]),
                    description=e.supporting_text,
                    evidence_ids=[e.evidence_id],
                    dimension=e.dimension,
                )
            )
    # deduplicate by (kind, evidence)
    seen: set[tuple[str, tuple[str, ...]]] = set()
    uniq = []
    for c in out:
        key = (c.kind, tuple(sorted(c.evidence_ids)))
        if key not in seen:
            seen.add(key)
            uniq.append(c)
    return uniq
