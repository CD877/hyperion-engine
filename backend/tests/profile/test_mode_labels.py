"""Keyword mode labels over real trophy text from the author's PlayStation history."""

import pytest

from hyperion.profile.mode_labels import MODE_LABELS, label_mode


@pytest.mark.parametrize(
    ("name", "detail", "expected"),
    [
        ("Indestructible", "Get a 5-game win streak in Ranked Match.", ("online-competitive",)),
        ("Divine Brawler", "Earn 100,000 Player Points (PP).", ("online-competitive",)),
        ("Casual Combatant", "World Match - Play 10 Casual Matches.", ("online-competitive",)),
        ("Besties", "[Versus] Played against a friend offline.", ("local-multiplayer",)),
        ("My Appetite", "Story - Complete the Android 21 Arc.", ("story-campaign",)),
        ("Starter Set", "Find 5 trading cards", ("collectible-completion",)),
        (
            "Master of Unlocking",
            "Open all of the safes and locks in the game.",
            ("collectible-completion",),
        ),
        ("Amazing!", "Perform a 60-hit combo. (Arcade/online only)", ("grind-mastery",)),
        ("100 Headshots", "Kill 100 Enemies with Headshots", ("grind-mastery",)),
        ("UNDEFEATED", "Don't lose any fight before reaching the end", ("difficulty-challenge",)),
        (
            "Ranked partners",
            "Win ten ranked online matches with a friend",
            ("online-competitive", "online-coop"),
        ),
        ("Spartan Ways", "Remember the Spartan teachings", ()),
        ("Corrupted Monk", 'Defeated the "Corrupted Monk"', ()),
    ],
)
def test_real_trophy_text_labels(name, detail, expected):
    assert label_mode(name, detail) == expected


def test_hidden_without_text_is_unknown():
    assert label_mode("???", "", hidden=True) == ()
    assert label_mode(None, None) == ()


def test_label_order_follows_taxonomy():
    assert label_mode("x", "Win 10 ranked matches with a friend online") == (
        "online-competitive",
        "online-coop",
    )
    assert len(MODE_LABELS) == 9
