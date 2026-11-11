"""The favourite anchor and the property it shapes suggestions through (spec §7.6)."""

from __future__ import annotations

from hyperion.catalog.feature_contracts import CatalogFeatureData, make_encoder_input
from hyperion.favourites.anchor import FavouriteProperty, favourite_anchor, favourite_property

ENCODER = "synthetic-reviewed"
VECTOR = (1.0,) + (0.0,) * 383
IDF = {"Souls-like": 2.5, "Dark Fantasy": 2.0, "Open World": 1.5, "RPG": 1.0, "Atmospheric": 3.0}


def feature(app=7, tags=("RPG",), *, facets=(), vector=None, name=None):
    name = name or f"Game {app}"
    encoded = make_encoder_input(name, tags)
    return CatalogFeatureData(
        app,
        name,
        tuple((t, 1) for t in tags),
        facets,
        100,
        0.8,
        None,
        vector,
        encoded.input_hash,
        encoded.input_hash if vector else None,
        ENCODER if vector else None,
        encoded,
    )


def anchor(f, *, encoder=ENCODER):
    return favourite_anchor(f, tag_idf=IDF, expected_encoder_version=encoder)


def test_verified_vector_used():
    result = anchor(feature(7, vector=VECTOR))
    assert result is not None
    assert result.source == "favourite"
    assert result.embedding == VECTOR
    assert result.app_ids == (7,)
    assert result.evidence_ids == ("fav:7",)
    # An unverified vector never escapes: the anchor falls back to attributes.
    unverified = anchor(feature(7, ("Souls-like",), vector=VECTOR), encoder="another-encoder")
    assert unverified is not None and unverified.embedding == ()


def test_facets_copied():
    result = anchor(feature(7, ("JRPG", "Turn-Based"), facets=("jrpg", "turn_based_rpg")))
    assert result is not None
    assert result.facets == ("jrpg", "turn_based_rpg")


def test_top_three_idf_tags_without_mode_or_descriptor():
    tags = ("Atmospheric", "Singleplayer", "RPG", "Souls-like", "Dark Fantasy", "Open World")
    result = anchor(feature(7, tags))
    assert result is not None
    # Catalog casing kept; mode and descriptor tags never shape suggestions.
    assert result.tags == ("Souls-like", "Dark Fantasy", "Open World")


def test_nothing_to_anchor_returns_none():
    assert anchor(feature(7, ("Atmospheric", "Singleplayer"))) is None
    assert anchor(feature(7, ())) is None


def test_property_prefers_facet_then_tag_then_similar():
    both = anchor(feature(7, ("Souls-like", "RPG"), facets=("action_rpg",), vector=VECTOR))
    assert both is not None
    assert favourite_property(both) == FavouriteProperty(
        "facet", "action_rpg", "action rpg", "action_rpg"
    )
    tags_only = anchor(feature(8, ("Souls-like", "RPG")))
    assert tags_only is not None
    assert favourite_property(tags_only) == FavouriteProperty(
        "tag", "souls-like", "Souls-like", None
    )
    vector_only = anchor(feature(9, ("Atmospheric",), vector=VECTOR))
    assert vector_only is not None
    assert favourite_property(vector_only).kind == "similar"
    # Against a candidate the property is one they actually share.
    shared = favourite_property(both, candidate_facets=("strategy",), candidate_tags=("rpg",))
    assert shared.kind == "similar"
    assert favourite_property(
        tags_only, candidate_facets=(), candidate_tags=("RPG", "souls-LIKE")
    ) == FavouriteProperty("tag", "souls-like", "Souls-like", None)
    assert favourite_property(
        both, candidate_facets=("action_rpg",), candidate_tags=()
    ) == FavouriteProperty("facet", "action_rpg", "action rpg", "action_rpg")
