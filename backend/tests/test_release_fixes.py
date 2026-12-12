"""Regression tests for the final-release backend fixes (2026-12-12).

1. Location vs workplace arrangement: the Cloudflare investigation (21dacf737bb74c02) reported a false
   'location_mismatch' between the claimed "Austin, TX" and the Greenhouse posting's "In-Office".
2. Corroboration inflation: live-retrieved sources controlled by the same organisation (its website, careers pages,
   DNS records and its own ATS board) were counted as separate independent origins.
"""

from recruitshield.core.schemas import Claim, Dimension, Evidence, SourceType, Stance, VerificationStatus
from recruitshield.evidence.origins import controller_key, group_origins
from recruitshield.identity.contradictions import detect, location_conflict, split_location

R, U = VerificationStatus.RETRIEVED, VerificationStatus.USER_REPORTED


def _claim(kind: str, value: str) -> Claim:
    return Claim(claim_id=f"c_{kind}", kind=kind, value=value, source=SourceType.USER_SUBMISSION, dimension=Dimension.VACANCY)


def _ats(location: str) -> Evidence:
    return Evidence(evidence_id="ev_ats", dimension=Dimension.VACANCY, stance=Stance.SUPPORTS, source_type=SourceType.ATS_BOARD,
                    provider="greenhouse_board", upstream_source_id="greenhouse:cloudflare:8245197", verification_status=R,
                    source_url="https://boards.greenhouse.io/cloudflare/jobs/8245197",
                    attributes={"matched_title": "Software Engineer Intern (2027)", "title_similarity": 1.0, "location": location, "board": "cloudflare"})


# ---- 1. location vs arrangement ------------------------------------------------------------------------------------

def test_cloudflare_austin_vs_in_office_is_not_a_contradiction() -> None:
    claims = [_claim("vacancy_title", "Software Engineer Intern (2027)"), _claim("vacancy_location", "Austin, TX")]
    assert detect(claims, [_ats("In-Office")], []) == []


def test_arrangement_and_geography_are_parsed_separately() -> None:
    assert split_location("In-Office") == (set(), {"onsite"})
    geo, arr = split_location("Hybrid - Austin, TX")
    assert {"austin", "tx"} <= geo and arr == {"hybrid"}


def test_genuine_geographic_mismatch_is_still_reported() -> None:
    claims = [_claim("vacancy_location", "Austin, TX")]
    kinds = [c.kind for c in detect(claims, [_ats("London, UK")], [])]
    assert kinds == ["location_mismatch"]


def test_explicit_remote_vs_onsite_is_an_arrangement_mismatch_not_a_location_mismatch() -> None:
    kinds = [c.kind for c in detect([_claim("vacancy_location", "Remote")], [_ats("In-Office")], [])]
    assert kinds == ["work_arrangement_mismatch"]


def test_no_false_conflicts_for_equivalent_or_incomparable_locations() -> None:
    for a, b in [("Austin, TX", "In-Office - Austin, TX"), ("Austin, Texas", "Austin, TX"), ("Bangalore", "Bengaluru, India"),
                 ("USA", "Austin, TX"), ("Hybrid", "In-Office"), ("Remote - US", "Austin, TX"), ("In-Office", "Austin, TX")]:
        assert location_conflict(a, b) is None, (a, b)


# ---- 2. same-controller grouping -----------------------------------------------------------------------------------

def _ev(eid: str, st: SourceType, up: str | None, url: str | None, dim: Dimension = Dimension.COMPANY, vs: VerificationStatus = R, **attrs: object) -> Evidence:
    return Evidence(evidence_id=eid, dimension=dim, stance=Stance.SUPPORTS, source_type=st, provider="p", upstream_source_id=up,
                    source_url=url, verification_status=vs, supporting_text=f"text {eid}", attributes=dict(attrs))


def test_cloudflare_company_sources_controlled_by_the_company_count_once_rdap_stays_separate() -> None:
    items = [_ev("site", SourceType.OFFICIAL_WEBSITE, "site:cloudflare.com", "https://www.cloudflare.com/"),
             _ev("careers", SourceType.OFFICIAL_CAREERS, "site:cloudflare.com", "https://www.cloudflare.com/careers/"),
             _ev("dns", SourceType.DNS, "dns:cloudflare.com", None),
             _ev("rdap", SourceType.RDAP, "rdap:cloudflare.com", "https://rdap.verisign.com/com/v1/domain/cloudflare.com")]
    groups = group_origins(items, "company_existence")
    assert sorted(sorted(g.evidence_ids) for g in groups) == [["careers", "dns", "site"], ["rdap"]]
    assert any("same publisher (cloudflare)" in r for g in groups for r in g.reasons)


def test_company_ats_board_and_careers_listing_are_one_publisher_for_the_vacancy() -> None:
    items = [_ev("ats", SourceType.ATS_BOARD, "greenhouse:cloudflare:8245197", "https://boards.greenhouse.io/cloudflare/jobs/8245197",
                 Dimension.VACANCY, board="cloudflare"),
             _ev("listing", SourceType.OFFICIAL_CAREERS, "careers:cloudflare.com", "https://www.cloudflare.com/careers/", Dimension.VACANCY)]
    assert len(group_origins(items, "vacancy_existence")) == 1


def test_different_organisations_and_user_reported_items_are_not_merged() -> None:
    items = [_ev("a", SourceType.OFFICIAL_WEBSITE, "site:cloudflare.com", "https://www.cloudflare.com/"),
             _ev("b", SourceType.OFFICIAL_WEBSITE, "site:cloudflare-careers.example", "https://cloudflare-careers.example/")]
    assert len(group_origins(items, "company_existence")) == 2
    user = [_ev("u1", SourceType.OFFICIAL_WEBSITE, None, "https://harlowe-instruments.example/about", vs=U),
            _ev("u2", SourceType.OFFICIAL_CAREERS, None, "https://harlowe-instruments.example/careers", vs=U)]
    assert controller_key(user[0]) is None
    assert len(group_origins(user, "company_existence")) == 2
