"""G05 — evidence schema and source-dependency detection."""

from helpers import LISTING, ev

from recruitshield.core.schemas import Dimension, Evidence, SourceType, Stance, VerificationStatus
from recruitshield.evidence.origins import duplicate_pairs, group_origins

V, SUP, JB = Dimension.VACANCY, Stance.SUPPORTS, SourceType.JOB_BOARD


def test_evidence_schema_has_required_provenance_fields():
    fields = set(Evidence.model_fields)
    required = {"evidence_id", "claim_id", "source_url", "source_type", "upstream_source_id", "retrieval_timestamp",
                "supporting_text", "verification_status", "depends_on", "entity_match_confidence"}
    assert required <= fields
    e = ev("e1", V, SUP, JB, LISTING)
    assert e.retrieval_timestamp and e.entity_match_confidence is None


def test_syndicated_copies_collapse_to_one_origin():
    copies = [
        ev("a", V, SUP, JB, LISTING, url="https://board-one.example/job/1"),
        ev("b", V, SUP, JB, LISTING + " Apply now!", url="https://board-two.example/listing?id=77"),
        ev("c", V, SUP, JB, "Posted 2 days ago. " + LISTING, url="https://board-three.example/x"),
        ev("d", V, SUP, JB, LISTING.replace("Chennai", "Chennai, TN"), url="https://board-four.example/y"),
        ev("e", V, SUP, JB, LISTING, url="https://board-five.example/z?utm_source=feed"),
    ]
    groups = group_origins(copies, V.value)
    assert len(groups) == 1
    assert sorted(groups[0].evidence_ids) == ["a", "b", "c", "d", "e"]
    assert any("duplicate" in r for r in groups[0].reasons)


def test_shared_upstream_id_and_canonical_url_merge():
    items = [
        ev("a", V, SUP, JB, "short one", url="https://x.example/j/1", upstream="ats:feed:123"),
        ev("b", V, SUP, JB, "different short", url="https://y.example/j/9", upstream="ATS:feed:123"),
        ev("c", V, SUP, JB, "third", url="https://www.x.example/j/1/?utm_campaign=q"),
    ]
    groups = group_origins(items, V.value)
    assert len(groups) == 1


def test_independent_texts_remain_separate_and_short_boilerplate_does_not_merge():
    other = "Contoso Freight seeks a warehouse supervisor for night shifts in Pune with forklift certification and five years of logistics experience."
    items = [ev("a", V, SUP, JB, LISTING), ev("b", V, SUP, JB, other), ev("c", V, SUP, JB, "Apply now"), ev("d", V, SUP, JB, "Apply now")]
    assert len(group_origins(items, V.value)) == 4
    assert duplicate_pairs(items) == []


def test_search_results_are_never_origins():
    items = [ev("s1", V, SUP, SourceType.SEARCH_RESULT, LISTING), ev("s2", V, SUP, SourceType.SEARCH_RESULT, "other")]
    assert group_origins(items, V.value) == []


def test_declared_dependency_merges_and_authority_is_claim_specific():
    a = ev("a", V, SUP, SourceType.ATS_BOARD, "x")
    b = ev("b", V, SUP, JB, "y")
    b.depends_on = ["a"]
    g = group_origins([a, b], V.value)
    assert len(g) == 1 and g[0].authority == 0.9  # max of members for vacancy
    # The same ATS evidence has little authority for recruiter authorization
    a2 = ev("a2", Dimension.AUTHORIZATION, SUP, SourceType.ATS_BOARD, "x")
    assert group_origins([a2], Dimension.AUTHORIZATION.value)[0].authority == 0.2


def test_user_reported_is_discounted_and_self_assertion_has_no_authority():
    u = ev("u", V, SUP, SourceType.OFFICIAL_CAREERS, "x", vs=VerificationStatus.USER_REPORTED)
    m = ev("m", V, SUP, SourceType.RECRUITER_MESSAGE, "x", vs=VerificationStatus.SELF_ASSERTED)
    assert group_origins([u], V.value)[0].authority == round(0.95 * 0.6, 3)
    assert group_origins([m], V.value)[0].authority == 0.0


def test_declared_upstream_links_copies_to_original_listing():
    """Regression for RECRUIT-BENCH v1 COPY-P04 (fixed after the freeze; fixture here is separate dev data)."""
    original = ev("o", V, SUP, JB, "Tamarind Freight is hiring a dispatcher in Salem for night routes.", url="https://loadboard-z.example/post/58231")
    copies = [ev(f"c{i}", V, SUP, JB, f"Mirror {i}: dispatcher at Tamarind Freight", url=f"https://mirror{i}.example/x/{i}", upstream="feed:loadboard-z:58231") for i in range(3)]
    groups = group_origins([original] + copies, V.value)
    assert len(groups) == 1 and any("matches source URL" in r for r in groups[0].reasons)


def test_upstream_id_does_not_merge_unrelated_listing():
    a = ev("a", V, SUP, JB, "x", url="https://loadboard-z.example/post/58231")
    b = ev("b", V, SUP, JB, "y", url="https://loadboard-z.example/post/99999")
    c = ev("c", V, SUP, JB, "z", url="https://mirror.example/1", upstream="feed:loadboard-z:58231")
    groups = group_origins([a, b, c], V.value)
    assert len(groups) == 2
    assert {"a", "c"} in [set(g.evidence_ids) for g in groups]
