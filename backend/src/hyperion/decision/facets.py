"""Subgenre facet extraction from Steam tags + game names.

Pure functions. Each `is_<facet>` is a deterministic rule over the
candidate's tag dict and display name. `extract_facets` runs all rules
and returns the matching facets in stable order.

Why this exists: real-user feedback showed the recommender overfit on
broad tags. "Fighting" lumps Street Fighter / KoF (traditional 2D), Tekken
(3D), Mortal Kombat / Injustice (NetherRealm cinematic), Skullgirls (tag),
Brawlhalla (platform), and Power Rangers: Battle for the Grid (arena)
into one bucket — and the user has strong subgenre preferences within
that. The facet layer lets the preference system downweight unloved
substyles and surface preferred ones without changing the underlying
embedding/tag scoring.

Stage A scope: Fighting + RPG + Strategy facets (the three the user
explicitly flagged). Other broad genres still extract empty facet lists;
add them when subgenre overfitting becomes a complaint there too.

No LLM, no embedding lookup — just tag/name matching. Cheap to call per
candidate, dirt-cheap to unit-test.
"""

from __future__ import annotations

import re
from collections.abc import Callable

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _has_tag(tags: dict[str, int], *needles: str) -> bool:
    """True if any of `needles` matches a tag (case-insensitive)."""
    lowered = {t.lower() for t in tags}
    return any(n.lower() in lowered for n in needles)


def _name_matches(name: str, pattern: str) -> bool:
    return bool(re.search(pattern, name, flags=re.IGNORECASE))


# ---------------------------------------------------------------------------
# Fighting facets
# ---------------------------------------------------------------------------


# NetherRealm Studios' two franchises. Their fighters are characterised by
# cinematic story modes, gore, and grounded one-on-one combat. Distinct from
# anime fighters, traditional 2D fighters, platform fighters. Steam tags
# don't reliably distinguish them, so the cleanest signal is the franchise
# name itself.
_NETHERREALM_NAMES = re.compile(
    r"\b(mortal\s+kombat|mk\s*\d|mkx|injustice)\b",
    flags=re.IGNORECASE,
)


def is_netherrealm_cinematic_fighter(tags: dict[str, int], name: str) -> bool:
    """NetherRealm signature: name match (MK / Injustice) is the cleanest
    deterministic rule — tags conflate with other 3D/cinematic fighters."""
    return bool(_NETHERREALM_NAMES.search(name))


def is_traditional_2d_fighter(tags: dict[str, int], name: str) -> bool:
    """Street Fighter / King of Fighters / Guilty Gear-style.

    Heuristic: tagged "2D Fighter" outright, OR tagged "Fighting" alongside
    arcade/classic/retro markers (those signal Capcom Fighting Collection,
    SNK 40th Anniversary, etc.).
    """
    if _has_tag(tags, "2D Fighter"):
        return True
    return _has_tag(tags, "Fighting") and _has_tag(tags, "Arcade", "Classic", "Retro")


def is_anime_fighter(tags: dict[str, int], name: str) -> bool:
    """Guilty Gear / BlazBlue / Dragon Ball FighterZ-style. Anime tag on a
    fighter — these typically have hyperkinetic combat + air-dashing."""
    if not _has_tag(tags, "Fighting", "2D Fighter"):
        return False
    return _has_tag(tags, "Anime")


def is_platform_fighter(tags: dict[str, int], name: str) -> bool:
    """Smash Bros / Brawlhalla / MultiVersus / Rivals of Aether."""
    if _has_tag(tags, "Platform Fighter"):
        return True
    return _name_matches(
        name,
        r"\b(brawlhalla|multiversus|rivals of aether|nickelodeon all\-?star)",
    )


def is_tag_fighter(tags: dict[str, int], name: str) -> bool:
    """MvC / Capcom Fighting Collection / KoF tag-team / Skullgirls."""
    if _has_tag(tags, "Tag Fighter"):
        return True
    return _name_matches(
        name,
        r"\b(marvel\s+vs|capcom\s+vs|skullgirls|king of fighters)",
    )


def is_3d_fighter(tags: dict[str, int], name: str) -> bool:
    """Tekken / Soulcalibur / Virtua Fighter / Dead or Alive."""
    if _has_tag(tags, "3D Fighter"):
        return True
    return _name_matches(
        name,
        r"\b(tekken|soulcalibur|virtua fighter|dead or alive)",
    )


def is_arena_fighter(tags: dict[str, int], name: str) -> bool:
    """Naruto / Jump Force / Power Rangers — open-arena 3D fighter style."""
    if _has_tag(tags, "Arena Fighter"):
        return True
    return _name_matches(
        name,
        r"\b(naruto.*ultimate ninja storm|jump force|power rangers.*battle)",
    )


# ---------------------------------------------------------------------------
# RPG facets
# ---------------------------------------------------------------------------


def is_jrpg(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "JRPG")


def is_action_rpg(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "Action RPG", "Action-RPG", "ARPG")


def is_tactical_rpg(tags: dict[str, int], name: str) -> bool:
    if _has_tag(tags, "Tactical RPG"):
        return True
    return _has_tag(tags, "Turn-Based Tactics") and _has_tag(tags, "RPG")


def is_crpg(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "CRPG", "Isometric")


_SOULSLIKE_NAMES = (
    r"\b(dark souls|demon's souls|elden ring|bloodborne|sekiro|"
    r"lies of p|nioh|lords of the fallen)"
)


def is_soulslike(tags: dict[str, int], name: str) -> bool:
    if _has_tag(tags, "Souls-like", "Soulslike", "Souls"):
        return True
    return _name_matches(name, _SOULSLIKE_NAMES)


def is_open_world_rpg(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "RPG") and _has_tag(tags, "Open World")


def is_party_based_rpg(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "Party-Based RPG")


# ---------------------------------------------------------------------------
# Strategy facets
# ---------------------------------------------------------------------------


def is_4x(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "4X")


def is_grand_strategy(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "Grand Strategy")


def is_turn_based_tactics(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "Turn-Based Tactics")


def is_management(tags: dict[str, int], name: str) -> bool:
    """Pure management games (Football Manager, Game Dev Tycoon). City-builder
    is a separate facet — split so the preference layer can distinguish."""
    return _has_tag(tags, "Management") and not _has_tag(tags, "City Builder")


def is_city_builder(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "City Builder")


def is_rts(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "RTS", "Real Time Strategy", "Real-Time Strategy")


def is_deckbuilder_strategy(tags: dict[str, int], name: str) -> bool:
    return _has_tag(tags, "Deckbuilding", "Deckbuilder") and _has_tag(tags, "Strategy")


# ---------------------------------------------------------------------------
# Dispatch table + public entry point
# ---------------------------------------------------------------------------


_FacetRule = Callable[[dict[str, int], str], bool]

# Ordered so extract_facets returns stable lists. Grouped by genre family
# for readability; tests pin both presence AND order where relevant.
_FACET_RULES: dict[str, _FacetRule] = {
    # Fighting
    "netherrealm_cinematic_fighter": is_netherrealm_cinematic_fighter,
    "traditional_2d_fighter": is_traditional_2d_fighter,
    "anime_fighter": is_anime_fighter,
    "platform_fighter": is_platform_fighter,
    "tag_fighter": is_tag_fighter,
    "3d_fighter": is_3d_fighter,
    "arena_fighter": is_arena_fighter,
    # RPG
    "jrpg": is_jrpg,
    "action_rpg": is_action_rpg,
    "tactical_rpg": is_tactical_rpg,
    "crpg": is_crpg,
    "soulslike": is_soulslike,
    "open_world_rpg": is_open_world_rpg,
    "party_based_rpg": is_party_based_rpg,
    # Strategy
    "4x": is_4x,
    "grand_strategy": is_grand_strategy,
    "turn_based_tactics": is_turn_based_tactics,
    "management": is_management,
    "city_builder": is_city_builder,
    "rts": is_rts,
    "deckbuilder_strategy": is_deckbuilder_strategy,
}

# Exposed for tests / preference module so they can iterate the canonical set.
ALL_FACETS: tuple[str, ...] = tuple(_FACET_RULES.keys())


def extract_facets(tags: dict[str, int] | None, name: str) -> list[str]:
    """Return the list of facets that match the candidate.

    Order is consistent with `_FACET_RULES` insertion order so tests can
    pin expected output. A game can match multiple facets (e.g. an action
    RPG that's also open-world). Mode tags (Singleplayer / Multiplayer)
    are NOT facets — they describe HOW you play, not WHAT.
    """
    safe_tags: dict[str, int] = tags if isinstance(tags, dict) else {}
    return [name_ for name_, rule in _FACET_RULES.items() if rule(safe_tags, name)]


__all__ = [
    "ALL_FACETS",
    "extract_facets",
    # Individual rules exported so preference layer + tests can reference by name
    "is_netherrealm_cinematic_fighter",
    "is_traditional_2d_fighter",
    "is_anime_fighter",
    "is_platform_fighter",
    "is_tag_fighter",
    "is_3d_fighter",
    "is_arena_fighter",
    "is_jrpg",
    "is_action_rpg",
    "is_tactical_rpg",
    "is_crpg",
    "is_soulslike",
    "is_open_world_rpg",
    "is_party_based_rpg",
    "is_4x",
    "is_grand_strategy",
    "is_turn_based_tactics",
    "is_management",
    "is_city_builder",
    "is_rts",
    "is_deckbuilder_strategy",
]
