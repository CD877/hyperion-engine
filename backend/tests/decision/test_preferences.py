"""Unit tests for per-user facet preferences."""

from __future__ import annotations

from hyperion.decision.preferences import (
    FacetPreferences,
    get_preferences,
)

# ---------------------------------------------------------------------------
# FacetPreferences math
# ---------------------------------------------------------------------------


def test_no_facets_means_no_adjustment():
    prefs = FacetPreferences(facet_weights={"jrpg": 1.5})
    assert prefs.adjust_score(0.7, []) == 0.7


def test_unmatched_facet_keeps_weight_one():
    """Facets that aren't in the weights map default to 1.0 (no effect)."""
    prefs = FacetPreferences(facet_weights={"jrpg": 1.5})
    # `crpg` isn't in weights -> identity
    assert prefs.adjust_score(0.7, ["crpg"]) == 0.7


def test_single_boost_multiplies_score():
    prefs = FacetPreferences(facet_weights={"jrpg": 1.5})
    assert abs(prefs.adjust_score(0.6, ["jrpg"]) - 0.9) < 1e-9


def test_single_dampen_multiplies_score():
    prefs = FacetPreferences(facet_weights={"netherrealm_cinematic_fighter": 0.4})
    assert abs(prefs.adjust_score(0.9, ["netherrealm_cinematic_fighter"]) - 0.36) < 1e-9


def test_multiple_facets_multiply_together():
    """A candidate matching multiple facets gets all weights applied."""
    prefs = FacetPreferences(facet_weights={"jrpg": 1.2, "action_rpg": 1.2})
    # 0.5 * 1.2 * 1.2 = 0.72
    assert abs(prefs.adjust_score(0.5, ["jrpg", "action_rpg"]) - 0.72) < 1e-9


def test_score_is_floored_at_zero():
    """Defensive: negative inputs (shouldn't happen, but) don't go below 0."""
    prefs = FacetPreferences(facet_weights={"x": 1.0})
    assert prefs.adjust_score(-0.5, ["x"]) == 0.0


def test_is_downweighted_detects_lt_one_weight():
    prefs = FacetPreferences(facet_weights={"netherrealm_cinematic_fighter": 0.4, "jrpg": 1.2})
    assert prefs.is_downweighted(["netherrealm_cinematic_fighter"])
    # JRPG alone is a BOOST, not a downweight.
    assert not prefs.is_downweighted(["jrpg"])
    # No facets -> no downweight.
    assert not prefs.is_downweighted([])


# ---------------------------------------------------------------------------


def test_legacy_lookup_cannot_reintroduce_seed_after_user_reset():
    # Seed belongs to migration0011. A process registry would override a saved
    # neutral reset once the legacy ranking caller runs again.
    assert get_preferences(76561198000001001).facet_weights == {}
    assert get_preferences(202).adjust_score(0.7, ["jrpg"]) == 0.7
