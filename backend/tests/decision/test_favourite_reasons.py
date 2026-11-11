"""A declared favourite is cited as one the owner named, never as played (spec §7.6)."""

from __future__ import annotations

from dataclasses import replace

from hyperion.catalog.feature_contracts import make_encoder_input
from hyperion.evaluation.runner import audit_run
from hyperion.favourites.anchor import favourite_anchor
from hyperion.favourites.contracts import DeclaredFavourite
from hyperion.recommender.contracts import PilotFlags
from hyperion.recommender.pipeline import rank_candidates
from hyperion.recommender.run_adapter import build_generated_run
from tests.recommender.test_pipeline_parity import (
    ENCODER,
    NOW,
    V1,
    affinity,
    cand,
    data,
    feature,
    req,
)


def fav(app, name, tags=("Souls-like",), keys=("top_five",)):
    declared = DeclaredFavourite(app, keys, NOW, name)
    # The encoder input is keyed by name, so a renamed feature must be re-encoded or its
    # vector reads as unverified.
    encoded = make_encoder_input(name, tags)
    named = replace(
        feature(app, tags, V1),
        name=name,
        canonical_input_hash=encoded.input_hash,
        embedding_input_hash=encoded.input_hash,
        encoder_input=encoded,
    )
    return declared, named


def pick(favourites, candidate, *, sources=(), membership=None, weights=None):
    inputs = replace(
        data(sources, membership=membership, weights=weights),
        favourites=tuple(d for d, _ in favourites),
    )
    anchors = tuple(
        a
        for _, f in favourites
        if (a := favourite_anchor(f, tag_idf={}, expected_encoder_version=ENCODER)) is not None
    )
    projection = replace(affinity(inputs, sources), favourite_anchors=anchors)
    traces = rank_candidates((candidate,), inputs, req(), PilotFlags(), affinity=projection)
    run = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="same", candidates=(candidate,)
    )
    return run, inputs, run.items[0]


def facts(item, kind="declared_favourite"):
    return [f for f in item.explanation["facts"] if f["kind"] == kind]


def test_one_favourite_reason_text():
    run, _, item = pick([fav(50, "Elden Ring")], cand(60, ("Souls-like",), V1))
    assert (
        item.shown_reason == "Shares Souls-like with Elden Ring, one of the favourites you named."
    )
    (fact,) = facts(item)
    assert fact["app_ids"] == (50,) and fact["source"] == "user_report"
    assert fact["strength"] == "limited" and item.explanation["strength"] == "limited"


def test_two_favourites_sharing_a_property_are_supported():
    pair = [fav(50, "Elden Ring"), fav(51, "Dark Souls")]
    _, _, item = pick(pair, cand(60, ("Souls-like",), V1))
    assert item.shown_reason == (
        "Shares Souls-like with Elden Ring and Dark Souls, favourites you named."
    )
    assert [f["app_ids"] for f in facts(item)] == [(50,), (51,)]
    assert item.explanation["strength"] == "supported"


def test_similarity_without_a_shared_property_is_limited():
    _, _, item = pick([fav(50, "Elden Ring")], cand(60, ("Unrelated",), V1))
    assert item.shown_reason == (
        "Catalog similarity to Elden Ring, one of the favourites you named; evidence is limited."
    )
    assert item.explanation["strength"] == "limited"


def test_supported_observed_claim_outranks_favourite():
    sources = tuple(feature(app, ("JRPG",), V1) for app in (10, 11, 12))
    _, _, item = pick(
        [fav(50, "Final Fantasy", ("JRPG",))],
        cand(20, ("JRPG",), V1),
        sources=sources,
        membership=frozenset({10, 11, 12}),
    )
    assert facts(item, "played_tag_overlap") and not facts(item)
    assert item.explanation["strength"] == "supported"


def test_explicit_interest_outranks_favourite():
    _, _, item = pick(
        [fav(50, "Final Fantasy", ("JRPG",))],
        cand(20, ("JRPG",), V1, facets=("jrpg",)),
        weights={"jrpg": 2},
    )
    assert item.explanation["facts"][0]["kind"] == "explicit_interest"
    assert not facts(item)


def test_prompt_is_never_quoted_and_nothing_says_played():
    _, _, item = pick(
        [fav(50, "Elden Ring", keys=("top_five", "comfort", "story"))],
        cand(60, ("Souls-like",), V1),
    )
    text = item.shown_reason.lower()
    for word in ("comfort", "story", "played", "loved", "top five", "top_five"):
        assert word not in text
    assert facts(item)[0]["detail"]["prompt_keys"] == ["top_five", "comfort", "story"] or facts(
        item
    )[0]["detail"]["prompt_keys"] == ("top_five", "comfort", "story")


def test_audit_accepts_the_favourite_fact_and_rejects_a_false_one():
    candidate = cand(60, ("Souls-like",), V1)
    run, inputs, item = pick([fav(50, "Elden Ring")], candidate)
    index = {candidate.feature_hash: feature(60, ("Souls-like",), V1)}
    clean = audit_run(run, inputs, req(), index, {})
    assert clean["unsupported_claims"] == clean["lineage_violations"] == 0
    # A favourite the owner never declared is an unsupported claim.
    undeclared = replace(inputs, favourites=())
    dirty = audit_run(run, undeclared, req(), index, {})
    assert dirty["unsupported_claims"] > 0
