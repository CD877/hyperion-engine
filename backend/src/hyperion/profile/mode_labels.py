"""Keyword mode labels for achievement and trophy text.

Conservative, precision-first rules over the visible name and description.
A text that matches nothing is unknown (empty tuple), never a guessed label.
Hidden entries without a description carry no label. Labels are a fact about
what the player did once, not a claim about current intent.
"""

from __future__ import annotations

import re

_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "online-competitive",
        re.compile(
            r"\branked\b|\bplayer points\b|\bmatchmaking\b|\bleague\b"
            r"|\b(?:world|online) match(?:es)?\b|\bonline\b.*\b(?:win|victor)"
        ),
    ),
    (
        "online-coop",
        re.compile(r"(?=.*\bonline\b)(?=.*\b(?:co-?op|with a friend|with friends)\b)|\braid\b"),
    ),
    (
        "local-multiplayer",
        re.compile(
            r"(?=.*\boffline\b)(?=.*\b(?:versus|friends?|players?|local)\b)"
            r"|\blocal\b.*\b(?:versus|multiplayer|co-?op)\b"
        ),
    ),
    (
        "story-campaign",
        re.compile(
            r"^story\b|\bstory\s*-|\bchapter\b|\bepisode\b|\bcampaign\b|\barc\b"
            r"|\bprologue\b|\bending\b"
        ),
    ),
    (
        "collectible-completion",
        re.compile(
            r"\b(?:find|collect(?:ed)?|open|found) (?:all|every|\d+)\b"
            r"|\ball (?:the )?(?:trophies|collectibles|items|safes|cards)\b"
        ),
    ),
    (
        "difficulty-challenge",
        re.compile(
            r"\b(?:hard|very hard|hardest|nightmare|expert|legendary) (?:difficulty|mode)\b"
            r"|\bon (?:hard|nightmare|expert|legendary)\b"
            r"|\bwithout (?:dying|taking damage|losing)\b|\bdon'?t lose\b|\bno damage\b"
        ),
    ),
    (
        "grind-mastery",
        re.compile(
            r"\b\d{2,}-hit combo\b"
            r"|\b(?:\d{3,}|\d{1,3},\d{3}) "
            r"(?:kills?|enemies|matches|battles|wins|victories|headshots|hours)\b"
            r"|\bmax(?:imum)? level\b"
        ),
    ),
    ("exploration", re.compile(r"\bexplore\b|\b(?:discover|visit|uncover) (?:all|every|\d+)\b")),
    (
        "speedrun",
        re.compile(
            r"\bunder \d+ (?:seconds|minutes|hours)\b|\bwithin \d+ (?:minutes|hours)\b"
            r"|\bspeed ?run\b"
        ),
    ),
)

MODE_LABELS: tuple[str, ...] = tuple(label for label, _ in _RULES)


def label_mode(name: str | None, detail: str | None, *, hidden: bool = False) -> tuple[str, ...]:
    """Return the mode labels the text supports, in taxonomy order; () when unknown."""
    if hidden and not (detail or "").strip():
        return ()
    text = " ".join(part for part in (name, detail) if part).casefold()
    if not text.strip():
        return ()
    return tuple(label for label, rule in _RULES if rule.search(text))
