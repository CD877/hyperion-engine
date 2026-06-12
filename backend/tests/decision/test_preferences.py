"""Unit tests for per-user facet preferences."""

from __future__ import annotations

from hyperion.decision.preferences import (
    DENNIE_PREFERENCES,
    DENNIE_STEAM_ID,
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
    prefs = FacetPreferences(
        facet_weights={"jrpg": 1.2, "action_rpg": 1.2}
    )
    # 0.5 * 1.2 * 1.2 = 0.72
    assert abs(prefs.adjust_score(0.5, ["jrpg", "action_rpg"]) - 0.72) < 1e-9


def test_score_is_floored_at_zero():
    """Defensive: negative inputs (shouldn't happen, but) don't go below 0."""
    prefs = FacetPreferences(facet_weights={"x": 1.0})
    assert prefs.adjust_score(-0.5, ["x"]) == 0.0


def test_is_downweighted_detects_lt_one_weight():
    prefs = FacetPreferences(
        facet_weights={"netherrealm_cinematic_fighter": 0.4, "jrpg": 1.2}
    )
    assert prefs.is_downweighted(["netherrealm_cinematic_fighter"])
    # JRPG alone is a BOOST, not a downweight.
    assert not prefs.is_downweighted(["jrpg"])
    # No facets -> no downweight.
    assert not prefs.is_downweighted([])


# ---------------------------------------------------------------------------
# Dennie's specific prefs — pinned because they're a product call
# ---------------------------------------------------------------------------


def test_dennie_netherrealm_is_downweighted():
    """Spec'd local override: NetherRealm fighters score dampened."""
    weight = DENNIE_PREFERENCES.facet_weights["netherrealm_cinematic_fighter"]
    assert weight < 1.0
    # Pin the specific value so a re-tune is a deliberate diff.
    assert weight == 0.4


def test_dennie_traditional_2d_anime_tag_fighter_boosted():
    """Spec'd local override: substyles user demonstrably plays get boosted."""
    for f in ("traditional_2d_fighter", "anime_fighter", "tag_fighter"):
        weight = DENNIE_PREFERENCES.facet_weights[f]
        assert weight > 1.0, f"{f} should be boosted for Dennie"


def test_dennie_rpg_facets_have_positive_weights():
    """RPG / JRPG / action-RPG must have a path into the report — at minimum
    a small boost so they can compete with the user's Civ-dominated taste."""
    for f in ("jrpg", "action_rpg"):
        weight = DENNIE_PREFERENCES.facet_weights[f]
        assert weight > 1.0, f"{f} must be boosted to surface RPG variety"


def test_dennie_no_other_fighter_substyles_are_downweighted():
    """Sanity: the only fighting downweight is NetherRealm. The other
    fighter substyles (traditional/tag/anime/arena) are not negative,
    so users can still receive picks across the family."""
    fighter_facets = (
        "traditional_2d_fighter",
        "anime_fighter",
        "tag_fighter",
        "platform_fighter",
        "3d_fighter",
        "arena_fighter",
    )
    for f in fighter_facets:
        weight = DENNIE_PREFERENCES.facet_weights.get(f, 1.0)
        assert weight >= 1.0, f"{f} unexpectedly downweighted (only NetherRealm should be)"


def test_adjust_score_dennie_mk_vs_capcom_collection():
    """The product-level case: identical raw score, different facets.

    Capcom Fighting Collection (traditional_2d_fighter, tag_fighter) should
    end up scoring HIGHER than MK1 (netherrealm_cinematic_fighter) after
    preferences, even though they have the same starting score.
    """
    mk_adjusted = DENNIE_PREFERENCES.adjust_score(
        0.9, ["netherrealm_cinematic_fighter"]
    )
    capcom_adjusted = DENNIE_PREFERENCES.adjust_score(
        0.9, ["traditional_2d_fighter", "tag_fighter"]
    )
    assert capcom_adjusted > mk_adjusted
    # Pin: 0.9 * 0.4 = 0.36, 0.9 * 1.3 * 1.3 = 1.521 → so ~4x gap
    assert mk_adjusted < 0.5 < capcom_adjusted


def test_adjust_score_dennie_rpg_beats_unloved_fighter():
    """An RPG candidate should overtake an MK candidate of equal raw score
    after preferences — i.e. the RPG affinity path is real."""
    rpg = DENNIE_PREFERENCES.adjust_score(0.7, ["jrpg"])
    mk = DENNIE_PREFERENCES.adjust_score(0.7, ["netherrealm_cinematic_fighter"])
    assert rpg > mk


# ---------------------------------------------------------------------------
# Registry lookup
# ---------------------------------------------------------------------------


def test_get_preferences_returns_dennie_for_his_steam_id():
    prefs = get_preferences(DENNIE_STEAM_ID)
    assert prefs is DENNIE_PREFERENCES


def test_get_preferences_returns_neutral_for_unknown_user():
    """Stage B will replace this with a per-user lookup; for now unknown
    users get an empty prefs map (identity multipliers)."""
    prefs = get_preferences(0)
    assert prefs.facet_weights == {}
    # Identity behaviour:
    assert prefs.adjust_score(0.7, ["jrpg", "netherrealm_cinematic_fighter"]) == 0.7
