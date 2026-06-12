"""Unit tests for franchise stem extraction + dedup."""

from __future__ import annotations

from dataclasses import dataclass

from hyperion.decision.diversity import (
    dedupe_by_franchise,
    extract_franchise_stem,
)

# ---------------------------------------------------------------------------
# extract_franchise_stem — Civ family (the test case the spec demanded)
# ---------------------------------------------------------------------------


def test_civ_iv_stem():
    assert extract_franchise_stem("Sid Meier's Civilization IV") == "civilization"


def test_civ_vi_stem():
    assert extract_franchise_stem("Sid Meier's Civilization VI") == "civilization"


def test_civ_beyond_earth_stem():
    """Beyond Earth uses a colon subtitle and stems to plain civilization."""
    assert (
        extract_franchise_stem("Sid Meier's Civilization: Beyond Earth")
        == "civilization"
    )


def test_galactic_civilizations_distinct_from_civilization():
    """GalCiv should NOT collapse into the same stem as Civ — they share
    a word but are distinct franchises."""
    galciv = extract_franchise_stem("Galactic Civilizations IV: Supernova")
    civ = extract_franchise_stem("Sid Meier's Civilization VI")
    assert galciv != civ
    assert galciv == "galactic civilizations"


def test_civ_iii_complete_stem():
    """Strips both the sequence indicator AND the 'Complete' edition word."""
    assert (
        extract_franchise_stem("Sid Meier's Civilization III Complete")
        == "civilization"
    )


# ---------------------------------------------------------------------------
# extract_franchise_stem — other franchises
# ---------------------------------------------------------------------------


def test_mortal_kombat_variants_share_stem():
    assert extract_franchise_stem("Mortal Kombat 1") == "mortal kombat"
    assert extract_franchise_stem("Mortal Kombat 11 Ultimate") == "mortal kombat"
    assert extract_franchise_stem("Mortal Kombat X") == "mortal kombat"


def test_injustice_variants_share_stem():
    assert extract_franchise_stem("Injustice 2") == "injustice"
    assert (
        extract_franchise_stem("Injustice: Gods Among Us Ultimate Edition")
        == "injustice"
    )


def test_street_fighter_share_stem():
    assert extract_franchise_stem("Street Fighter 6") == "street fighter"
    assert extract_franchise_stem("Street Fighter IV") == "street fighter"
    assert (
        extract_franchise_stem("Ultra Street Fighter IV") == "ultra street fighter"
    )  # "Ultra" is distinctive prefix — distinct sub-franchise; documented limitation


def test_witcher_share_stem():
    assert extract_franchise_stem("The Witcher 3: Wild Hunt") == "the witcher"
    assert (
        extract_franchise_stem("The Witcher 3: Wild Hunt - Game of the Year Edition")
        == "the witcher"
    )


def test_unrelated_games_get_distinct_stems():
    assert extract_franchise_stem("Hades") == "hades"
    assert extract_franchise_stem("Hollow Knight") == "hollow knight"
    assert extract_franchise_stem("Disco Elysium") == "disco elysium"


# ---------------------------------------------------------------------------
# extract_franchise_stem — edge cases
# ---------------------------------------------------------------------------


def test_empty_name_returns_empty_stem():
    assert extract_franchise_stem("") == ""


def test_punctuation_only_returns_empty_stem():
    assert extract_franchise_stem("---") == ""


def test_publisher_prefix_only_returns_string():
    """Defensive: degenerate titles don't crash. Real Steam catalog never
    has bare publisher attributions, so we don't pin the exact output —
    just that it's a string and doesn't raise."""
    stem = extract_franchise_stem("Sid Meier's")
    assert isinstance(stem, str)


# ---------------------------------------------------------------------------
# dedupe_by_franchise
# ---------------------------------------------------------------------------


@dataclass
class _FakeItem:
    """Minimal stand-in for DecisionItem — just the .name attribute is needed."""
    name: str


def test_dedupe_collapses_civ_family_to_one():
    """The product case: Civ III, IV, Beyond Earth all surface in one
    decision-report section. dedupe should keep only the first (highest-
    ranked) entry."""
    items = [
        _FakeItem(name="Sid Meier's Civilization VI"),  # winner
        _FakeItem(name="Sid Meier's Civilization IV"),
        _FakeItem(name="Sid Meier's Civilization: Beyond Earth"),
        _FakeItem(name="Sid Meier's Civilization III Complete"),
    ]
    result = dedupe_by_franchise(items)
    assert len(result) == 1
    assert result[0].name == "Sid Meier's Civilization VI"


def test_dedupe_keeps_galciv_alongside_civ():
    """Civ + GalCiv have different stems — keep one of each."""
    items = [
        _FakeItem(name="Sid Meier's Civilization VI"),
        _FakeItem(name="Galactic Civilizations IV: Supernova"),
        _FakeItem(name="Sid Meier's Civilization IV"),  # collapsed
        _FakeItem(name="Galactic Civilizations I: Ultimate Edition"),  # collapsed
    ]
    result = dedupe_by_franchise(items)
    assert len(result) == 2
    names = [i.name for i in result]
    assert names[0] == "Sid Meier's Civilization VI"
    assert names[1] == "Galactic Civilizations IV: Supernova"


def test_dedupe_preserves_input_order_for_kept_items():
    """The first occurrence of each stem wins. Order matters because the
    caller is expected to sort by desirability before calling."""
    items = [
        _FakeItem(name="Sid Meier's Civilization IV"),    # winner of "civilization"
        _FakeItem(name="The Witcher 3"),                  # winner of "the witcher"
        _FakeItem(name="Sid Meier's Civilization VI"),    # collapsed
        _FakeItem(name="The Witcher 2: Assassins of Kings"),  # collapsed
    ]
    result = dedupe_by_franchise(items)
    assert [i.name for i in result] == [
        "Sid Meier's Civilization IV",
        "The Witcher 3",
    ]


def test_dedupe_respects_max_per_stem():
    """max_per_stem=2 keeps two items per franchise. Use realistic Steam
    titles — short forms like "Civ" are themselves Roman-numeral characters
    and would be stripped to empty stems (not a real product case)."""
    items = [
        _FakeItem(name="Civilization VI"),
        _FakeItem(name="Civilization V"),
        _FakeItem(name="Civilization IV"),  # dropped at max=2
        _FakeItem(name="Civilization III"),  # dropped at max=2
    ]
    result = dedupe_by_franchise(items, max_per_stem=2)
    assert len(result) == 2
    assert [i.name for i in result] == ["Civilization VI", "Civilization V"]


def test_dedupe_empty_stem_items_pass_through():
    """If two items both stem to "" (defensive case), neither suppresses
    the other — they're treated as distinct."""
    items = [_FakeItem(name="---"), _FakeItem(name="...")]
    result = dedupe_by_franchise(items)
    assert len(result) == 2


def test_dedupe_with_empty_input():
    assert dedupe_by_franchise([]) == []


def test_dedupe_invalid_max_raises():
    import pytest
    with pytest.raises(ValueError):
        dedupe_by_franchise([_FakeItem(name="X")], max_per_stem=0)
