"""Interest anchors cover observed subgenre facets before the most distinctive tags.

Four titles of one subgenre carry a few dozen support points against hundreds for a
ubiquitous tag, so tag support alone never anchors them. Each observed facet with at
least two titles can anchor those titles; facets over the same titles yield one anchor;
mode tags never anchor; the anchor count stays within the saved-run bound.
"""

from __future__ import annotations

from dataclasses import replace

from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.affinity import (
    FACET_ANCHOR_SLOTS,
    INTEREST_ANCHOR_SLOTS,
    project_affinity,
)
from hyperion.profile.embedding import compute_taste_embedding
from tests.recommender.test_channels import V1, V2, feature, source

GENERIC = tuple(f"Generic {i:02d}" for i in range(12))


def _feature(app, tags, facets, vector):
    return replace(feature(app, tags, vector), facets=tuple(facets))


def _project(features, weights=None, **kwargs):
    weights = weights or {}
    sources = tuple(source(f, weight=weights.get(f.app_id, 1.0)) for f in features)
    return project_affinity(
        sources,
        {f.feature_hash: f for f in features},
        game_states={},
        preferences=PreferencesOut(),
        expected_encoder_version="synthetic-reviewed-encoder",
        **kwargs,
    )


def _interest(projection):
    return [(a.facets, a.tags) for a in projection.anchors if a.source == "interest"]


def test_two_titles_of_a_rare_facet_get_an_anchor_that_tag_support_never_gives():
    civ = [_feature(1, (*GENERIC, "4X"), ("4x", "grand_strategy"), V2) for _ in range(1)]
    civ.append(_feature(2, (*GENERIC, "4X"), ("4x", "grand_strategy"), V2))
    action = [_feature(10 + i, (*GENERIC, "Action"), (), V1) for i in range(6)]
    projection = _project(civ + action)
    interest = _interest(projection)
    # The facet anchor exists, over exactly the two titles, with their centroid.
    facet_anchor = next(a for a in projection.anchors if a.facets == ("4x",))
    assert facet_anchor.source == "interest"
    assert facet_anchor.app_ids == (1, 2) and facet_anchor.vector_app_ids == (1, 2)
    assert facet_anchor.embedding == tuple(compute_taste_embedding([(V2, 1.0), (V2, 1.0)]))
    assert facet_anchor.tags == ()
    # grand_strategy covers the same two titles, so it adds no second anchor.
    assert all(a.facets != ("grand_strategy",) for a in projection.anchors)
    # "4X" by tag support is far below the generics and is not a tag anchor either.
    assert ("4X",) not in [tags for _, tags in interest]
    assert len(interest) <= INTEREST_ANCHOR_SLOTS
    assert len(projection.anchors) <= 10


def test_facets_are_chosen_by_uncovered_titles_then_weight_then_name():
    features = [
        _feature(1, GENERIC, ("alpha", "beta"), V1),
        _feature(2, GENERIC, ("alpha", "beta"), V1),
        _feature(3, GENERIC, ("alpha", "gamma"), V2),
        _feature(4, GENERIC, ("gamma",), V2),
        _feature(5, GENERIC, ("delta",), V2),
        _feature(6, GENERIC, ("delta",), V2),
        _feature(7, GENERIC, ("solo",), V2),
    ]
    projection = _project(features, weights={5: 5.0, 6: 5.0})
    chosen = [a.facets[0] for a in projection.anchors if a.facets]
    # alpha covers three titles first; gamma then adds title 4; delta adds two; beta
    # adds nothing after alpha; "solo" has one title and never qualifies.
    assert chosen == ["alpha", "delta", "gamma"]
    assert len(chosen) <= FACET_ANCHOR_SLOTS


def test_mode_tags_never_anchor_and_tag_slots_fill_the_remainder():
    features = [
        _feature(1, ("Multiplayer", "Co-op", "Fighting", "Arcade"), ("tag_fighter",), V1),
        _feature(2, ("Multiplayer", "Co-op", "Fighting", "Arcade"), ("tag_fighter",), V1),
        _feature(3, ("Multiplayer", "RPG"), (), V2),
    ]
    projection = _project(features, tag_idf={"Multiplayer": 3.0, "Co-op": 3.0})
    tags = [a.tags[0] for a in projection.anchors if a.source == "interest" and a.tags]
    assert "Multiplayer" not in tags and "Co-op" not in tags
    assert tags[:2] == ["Fighting", "Arcade"] or tags[:2] == ["Arcade", "Fighting"]
    interest = [a for a in projection.anchors if a.source == "interest"]
    assert len(interest) == 1 + len(tags)
    assert len(interest) <= INTEREST_ANCHOR_SLOTS


def test_descriptor_tags_never_take_a_tag_anchor_slot():
    features = [
        _feature(1, ("Great Soundtrack", "Atmospheric", "Fighting"), (), V1),
        _feature(2, ("Great Soundtrack", "Atmospheric", "RPG"), (), V2),
    ]
    tags = {a.tags[0] for a in _project(features).anchors if a.source == "interest"}
    assert tags == {"Fighting", "RPG"}


def test_without_facets_the_tag_anchors_keep_the_support_order():
    features = [_feature(i, (f"Tag {i % 3}", "Action"), (), V1) for i in range(1, 7)]
    projection = _project(features)
    interest = _interest(projection)
    assert all(facets == () for facets, _ in interest)
    assert interest[0][1] == ("Action",)
    assert len(interest) <= INTEREST_ANCHOR_SLOTS
