"""A played title is never evidence for itself.

In library scope a candidate is usually also a retained source. Its own anchor
membership and its own tags used to count toward its support and appear among its
cited titles ("Mortal Kombat X, like Ultra Street Fighter IV and Mortal Kombat X").
"""

from __future__ import annotations

from hyperion.recommender.run_adapter import build_generated_run
from tests.recommender.test_pipeline_parity import V1, cand, data, feature, rank, req


def _pick(sources, candidate, membership):
    inputs = data(sources, membership=membership)
    traces = rank([candidate], inputs, req(), sources)
    run = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="same", candidates=(candidate,)
    )
    return run.items[0], traces[0]


def test_a_played_library_title_does_not_cite_itself():
    sources = (feature(10, ("JRPG",), V1), feature(11, ("JRPG",), V1))
    item, trace = _pick(sources, cand(10, ("JRPG",), V1), frozenset({10, 11}))
    affinity = next(e for e in trace.evidence_refs if e.kind == "observed_affinity")
    assert 10 not in affinity.app_ids and affinity.app_ids == (11,)
    assert affinity.detail["vector_supporting_app_count"] == 1
    assert affinity.detail["overlap_supporting_app_count"] == 1
    fact = next(f for f in item.explanation["facts"] if f["kind"] == "played_tag_overlap")
    assert fact["app_ids"] == (11,)
    # One other title shares the facet, so the claim is limited, not supported.
    assert item.explanation["strength"] == "limited"
    assert "Steam app 10" not in item.shown_reason


def test_support_counts_only_other_titles():
    sources = tuple(feature(app, ("JRPG",), V1) for app in (10, 11, 12))
    item, _ = _pick(sources, cand(10, ("JRPG",), V1), frozenset({10, 11, 12}))
    fact = next(f for f in item.explanation["facts"] if f["kind"] == "played_tag_overlap")
    assert fact["app_ids"] == (11, 12)
    assert item.explanation["strength"] == "supported"
    assert item.explanation["observed_title_count"] == 2


def test_an_unowned_candidate_is_unaffected():
    sources = (feature(10, ("JRPG",), V1), feature(11, ("JRPG",), V1))
    item, _ = _pick(sources, cand(20, ("JRPG",), V1), frozenset({10, 11}))
    fact = next(f for f in item.explanation["facts"] if f["kind"] == "played_tag_overlap")
    assert fact["app_ids"] == (10, 11)
    assert item.explanation["strength"] == "supported"
