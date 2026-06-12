"""Unit tests for the facet extraction module.

Pure functions, no DB. Each rule has at least one positive + one negative
case so flips show up as exactly-one-failing-test.
"""

from __future__ import annotations

from hyperion.decision.facets import (
    ALL_FACETS,
    extract_facets,
    is_3d_fighter,
    is_4x,
    is_action_rpg,
    is_anime_fighter,
    is_arena_fighter,
    is_city_builder,
    is_crpg,
    is_deckbuilder_strategy,
    is_grand_strategy,
    is_jrpg,
    is_management,
    is_netherrealm_cinematic_fighter,
    is_open_world_rpg,
    is_party_based_rpg,
    is_platform_fighter,
    is_rts,
    is_soulslike,
    is_tactical_rpg,
    is_tag_fighter,
    is_traditional_2d_fighter,
    is_turn_based_tactics,
)

# ---------------------------------------------------------------------------
# Fighting facets — the cases the user explicitly complained about
# ---------------------------------------------------------------------------


def test_netherrealm_matches_mortal_kombat_variants():
    assert is_netherrealm_cinematic_fighter({"Fighting": 100}, "Mortal Kombat 1")
    assert is_netherrealm_cinematic_fighter({"Fighting": 100}, "Mortal Kombat 11")
    assert is_netherrealm_cinematic_fighter({"Fighting": 100}, "Mortal Kombat X")
    assert is_netherrealm_cinematic_fighter({"Fighting": 100}, "Mortal Kombat XL")


def test_netherrealm_matches_injustice():
    assert is_netherrealm_cinematic_fighter({"Fighting": 100}, "Injustice 2")
    assert is_netherrealm_cinematic_fighter(
        {"Fighting": 100}, "Injustice: Gods Among Us Ultimate Edition"
    )


def test_netherrealm_does_not_match_other_fighters():
    """Pin the false-positive surface — no other fighting franchises trip
    the NetherRealm rule."""
    assert not is_netherrealm_cinematic_fighter({"Fighting": 100}, "Street Fighter 6")
    assert not is_netherrealm_cinematic_fighter({"Fighting": 100}, "Tekken 8")
    assert not is_netherrealm_cinematic_fighter({"Fighting": 100}, "Guilty Gear Strive")
    assert not is_netherrealm_cinematic_fighter({"Fighting": 100}, "The King of Fighters XV")


def test_traditional_2d_fighter_via_explicit_tag():
    assert is_traditional_2d_fighter({"Fighting": 100, "2D Fighter": 60}, "Street Fighter 6")


def test_traditional_2d_fighter_via_arcade_classic_marker():
    """Capcom Fighting Collection-style — tagged Fighting + Arcade/Classic."""
    assert is_traditional_2d_fighter(
        {"Fighting": 100, "Arcade": 50, "Classic": 30}, "Capcom Fighting Collection"
    )


def test_traditional_2d_fighter_negative_on_netherrealm():
    """MK is tagged Fighting but does NOT have the 2D Fighter / Arcade markers."""
    assert not is_traditional_2d_fighter(
        {"Fighting": 100, "Gore": 30, "Story Rich": 20}, "Mortal Kombat 1"
    )


def test_anime_fighter():
    """Guilty Gear / BlazBlue / DBFZ — Fighting + Anime tags."""
    assert is_anime_fighter({"Fighting": 100, "2D Fighter": 50, "Anime": 80}, "Guilty Gear Strive")
    assert not is_anime_fighter({"Fighting": 100}, "Mortal Kombat 1")


def test_platform_fighter_by_name():
    assert is_platform_fighter({}, "Brawlhalla")
    assert is_platform_fighter({}, "MultiVersus")
    assert is_platform_fighter({}, "Rivals of Aether")
    assert not is_platform_fighter({}, "Mortal Kombat 1")


def test_tag_fighter_by_name():
    assert is_tag_fighter({}, "Marvel vs Capcom: Infinite")
    assert is_tag_fighter({}, "Skullgirls 2nd Encore")
    assert is_tag_fighter({}, "The King of Fighters XV")
    assert not is_tag_fighter({}, "Mortal Kombat 1")


def test_3d_fighter_by_name():
    assert is_3d_fighter({}, "Tekken 8")
    assert is_3d_fighter({}, "Soulcalibur VI")
    assert is_3d_fighter({}, "Dead or Alive 6")
    assert not is_3d_fighter({}, "Mortal Kombat 1")  # MK is not 3D-fighter family


def test_arena_fighter_by_name():
    assert is_arena_fighter({}, "Naruto Shippuden: Ultimate Ninja Storm 4")
    assert is_arena_fighter({}, "Power Rangers: Battle for the Grid")
    assert not is_arena_fighter({}, "Street Fighter 6")


# ---------------------------------------------------------------------------
# RPG facets — the bucket the user said was missing entirely
# ---------------------------------------------------------------------------


def test_jrpg_via_tag():
    assert is_jrpg({"JRPG": 100, "RPG": 80}, "Persona 5 Royal")
    assert not is_jrpg({"RPG": 80, "Open World": 60}, "The Witcher 3")


def test_action_rpg_via_tag_variants():
    assert is_action_rpg({"Action RPG": 100}, "Diablo IV")
    assert is_action_rpg({"Action-RPG": 100}, "Some Indie ARPG")
    assert is_action_rpg({"ARPG": 100}, "Path of Exile")
    assert not is_action_rpg({"RPG": 80}, "Some RPG")


def test_tactical_rpg_combined_signal():
    """Tactical RPG via dedicated tag OR (Turn-Based Tactics + RPG)."""
    assert is_tactical_rpg({"Tactical RPG": 100}, "Triangle Strategy")
    assert is_tactical_rpg({"Turn-Based Tactics": 100, "RPG": 80}, "Wasteland 3")
    assert not is_tactical_rpg({"RPG": 80}, "Baldur's Gate 3")


def test_crpg():
    assert is_crpg({"CRPG": 100}, "Baldur's Gate 3")
    assert is_crpg({"Isometric": 100, "RPG": 80}, "Pillars of Eternity")
    assert not is_crpg({"RPG": 80}, "Mass Effect")


def test_soulslike_via_tag_and_name():
    assert is_soulslike({"Souls-like": 100}, "Some Game")
    assert is_soulslike({"Soulslike": 100}, "Lies of P")
    assert is_soulslike({}, "Dark Souls III")
    assert is_soulslike({}, "Elden Ring")
    assert not is_soulslike({"RPG": 80}, "The Witcher 3")


def test_open_world_rpg():
    assert is_open_world_rpg({"RPG": 100, "Open World": 80}, "The Witcher 3")
    # Open World alone (e.g. survival game) isn't an open-world RPG.
    assert not is_open_world_rpg({"Open World": 80, "Survival": 50}, "Valheim")
    # RPG alone (linear like FF7) isn't open-world.
    assert not is_open_world_rpg({"RPG": 100, "JRPG": 80}, "Final Fantasy 7")


def test_party_based_rpg():
    assert is_party_based_rpg({"Party-Based RPG": 100}, "Pillars of Eternity")
    assert not is_party_based_rpg({"RPG": 80}, "The Witcher 3")


# ---------------------------------------------------------------------------
# Strategy facets
# ---------------------------------------------------------------------------


def test_4x():
    assert is_4x({"4X": 100, "Strategy": 80}, "Civilization VI")
    assert not is_4x({"Strategy": 80}, "StarCraft II")


def test_grand_strategy():
    assert is_grand_strategy({"Grand Strategy": 100}, "Crusader Kings 3")
    assert not is_grand_strategy({"Strategy": 80}, "StarCraft II")


def test_turn_based_tactics():
    assert is_turn_based_tactics({"Turn-Based Tactics": 100}, "XCOM 2")
    assert not is_turn_based_tactics({"RTS": 80}, "StarCraft II")


def test_management_excludes_city_builder():
    """Pure management games — Football Manager, Game Dev Tycoon. City-builder
    is separately faceted so the preference layer can distinguish."""
    assert is_management({"Management": 100}, "Game Dev Tycoon")
    assert not is_management({"Management": 100, "City Builder": 80}, "Cities: Skylines")


def test_city_builder():
    assert is_city_builder({"City Builder": 100}, "Cities: Skylines")
    assert not is_city_builder({"Management": 80}, "Game Dev Tycoon")


def test_rts():
    assert is_rts({"RTS": 100}, "StarCraft II")
    assert is_rts({"Real Time Strategy": 100}, "Age of Empires IV")
    assert not is_rts({"Turn-Based Strategy": 100}, "Civilization VI")


def test_deckbuilder_strategy():
    assert is_deckbuilder_strategy({"Deckbuilding": 100, "Strategy": 80}, "Slay the Spire")
    assert not is_deckbuilder_strategy({"Deckbuilding": 100}, "Some Roguelike Card Game")


# ---------------------------------------------------------------------------
# extract_facets — public dispatch
# ---------------------------------------------------------------------------


def test_extract_facets_returns_all_matches_in_canonical_order():
    """Witcher 3 should match RPG + Open World RPG facets in declared order."""
    out = extract_facets({"RPG": 100, "Open World": 80, "Action RPG": 90}, "The Witcher 3")
    # action_rpg appears before open_world_rpg in _FACET_RULES order.
    assert out == ["action_rpg", "open_world_rpg"]


def test_extract_facets_returns_empty_for_unrelated_genre():
    """A racing game has zero subgenre facets — facets are scoped to the
    three contested genres in Stage A."""
    assert extract_facets({"Racing": 100, "Driving": 80}, "Forza Horizon 5") == []


def test_extract_facets_handles_none_tags():
    """Defensive: catalog rows can have NULL tags (cold-start before backfill)."""
    assert extract_facets(None, "Mortal Kombat 1") == ["netherrealm_cinematic_fighter"]


def test_extract_facets_mortal_kombat_only_netherrealm():
    """MK should NOT trip traditional_2d_fighter / anime_fighter / etc.
    even though it's tagged Fighting."""
    out = extract_facets({"Fighting": 100, "Gore": 50}, "Mortal Kombat 1")
    assert out == ["netherrealm_cinematic_fighter"]


def test_extract_facets_civilization_marks_4x():
    out = extract_facets({"4X": 100, "Strategy": 80, "Turn-Based Strategy": 70}, "Civilization VI")
    assert "4x" in out


def test_all_facets_constant_matches_dispatch():
    """Guard against drift between ALL_FACETS and the actual rule set."""
    out = extract_facets(
        {
            "Fighting": 100,
            "2D Fighter": 100,
            "Anime": 50,
            "RPG": 100,
            "JRPG": 100,
            "Action RPG": 100,
            "Tactical RPG": 100,
            "CRPG": 100,
            "Souls-like": 100,
            "Open World": 50,
            "Party-Based RPG": 100,
            "Turn-Based Tactics": 100,
            "4X": 100,
            "Grand Strategy": 100,
            "Management": 100,
            "City Builder": 100,
            "RTS": 100,
            "Deckbuilding": 100,
            "Strategy": 100,
            "Arcade": 50,
        },
        "Tekken 8",
    )
    # Sanity: every emitted facet is in ALL_FACETS.
    assert set(out).issubset(set(ALL_FACETS))
    # Sanity: ALL_FACETS exposes 21 facets per the module's design.
    assert len(ALL_FACETS) == 21
