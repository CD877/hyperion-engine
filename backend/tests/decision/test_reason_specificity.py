"""A reason names the most specific property shared with at least two titles.

Ordering never changes: `tag_idf` only chooses which shared tag or facet the
played_tag_overlap claim cites, and the claim still needs two titles to be supported.
"""

from __future__ import annotations

from hyperion.recommender.run_adapter import build_generated_run
from tests.recommender.test_pipeline_parity import cand, data, feature, rank, req

IDF = {"Action": 0.3, "2D Fighter": 2.5, "JRPG": 2.0}


def _pick(sources, candidate, *, tag_idf):
    inputs = data(sources)
    traces = rank([candidate], inputs, req(), sources)
    run = build_generated_run(
        traces,
        inputs,
        req(),
        notes=(),
        sampling_seed="same",
        candidates=(candidate,),
        tag_idf=tag_idf,
    )
    item = run.items[0]
    fact = next(f for f in item.explanation["facts"] if f["kind"] == "played_tag_overlap")
    return item, fact


def test_specific_tag_shared_by_two_titles_beats_the_ubiquitous_one():
    sources = (
        feature(1, ("Action", "2D Fighter")),
        feature(2, ("Action", "2D Fighter")),
        feature(3, ("Action",)),
    )
    candidate = cand(10, ("Action", "2D Fighter"))
    item, fact = _pick(sources, candidate, tag_idf=IDF)
    assert fact["detail"]["facet"] == "2d fighter"
    # The audited claim is casefolded; the label keeps the catalog's own casing.
    assert fact["detail"]["facet_label"] == "2D Fighter"
    assert "facet_id" not in fact["detail"]
    assert fact["app_ids"] == (1, 2)
    assert item.explanation["strength"] == "supported"
    assert "2D Fighter" in item.shown_reason
    # Without an IDF the most-shared property is kept, exactly as before.
    item, fact = _pick(sources, candidate, tag_idf=None)
    assert fact["detail"]["facet"] == "action"
    assert fact["app_ids"] == (1, 2, 3)


def test_specific_tag_shared_by_one_title_cannot_replace_a_supported_claim():
    sources = (
        feature(1, ("Action", "2D Fighter")),
        feature(2, ("Action",)),
        feature(3, ("Action",)),
    )
    item, fact = _pick(sources, cand(10, ("Action", "2D Fighter")), tag_idf=IDF)
    assert fact["detail"]["facet"] == "action"
    assert fact["app_ids"] == (1, 2, 3)
    assert item.explanation["strength"] == "supported"


def test_a_shared_facet_ranks_above_any_shared_tag():
    sources = (feature(1, ("JRPG",)), feature(2, ("JRPG",)))
    _, fact = _pick(sources, cand(10, ("JRPG",), facets=("jrpg",)), tag_idf=IDF)
    assert fact["detail"]["facet_kind"] == "facet"
    assert fact["detail"]["facet"] == "jrpg"
    assert fact["detail"]["facet_id"] == "jrpg" and fact["detail"]["facet_label"] == "jrpg"
    assert fact["app_ids"] == (1, 2)


def test_descriptor_tags_lead_only_when_nothing_else_is_supported():
    idf = {**IDF, "Beautiful": 2.9}
    sources = (
        feature(1, ("Action", "Beautiful", "2D Fighter")),
        feature(2, ("Action", "Beautiful", "2D Fighter")),
        feature(3, ("Action",)),
    )
    _, fact = _pick(sources, cand(10, ("Action", "Beautiful", "2D Fighter")), tag_idf=idf)
    assert fact["detail"]["facet"] == "2d fighter"
    # A reception tag never outranks a supported play property, however distinctive.
    _, fact = _pick(sources, cand(10, ("Action", "Beautiful")), tag_idf=idf)
    assert fact["detail"]["facet"] == "action"
    assert fact["app_ids"] == (1, 2, 3)
    # It is still a true shared fact when it is the only supported one.
    only = (feature(1, ("Beautiful",)), feature(2, ("Beautiful",)))
    _, fact = _pick(only, cand(10, ("Beautiful",)), tag_idf=idf)
    assert fact["detail"]["facet"] == "beautiful"
    assert fact["app_ids"] == (1, 2)


def test_reason_choice_never_changes_order_or_scores():
    sources = (
        feature(1, ("Action", "2D Fighter")),
        feature(2, ("Action", "2D Fighter")),
        feature(3, ("Action",)),
    )
    candidates = (cand(10, ("Action", "2D Fighter")), cand(11, ("Action",)))
    inputs = data(sources)
    traces = rank(candidates, inputs, req(), sources)
    plain = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="same", candidates=candidates
    )
    specific = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="same", candidates=candidates, tag_idf=IDF
    )
    assert [i.app_id for i in plain.items] == [i.app_id for i in specific.items]
    assert [i.score for i in plain.items] == [i.score for i in specific.items]
    assert plain.candidate_snapshot == specific.candidate_snapshot
