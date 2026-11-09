"""Exact-key resolution of a console title against IGDB candidates.

Pure functions, no I/O. IGDB's search ranking is only a candidate list: a candidate is
accepted when it is a whole game (not DLC, an expansion, a mod, an episode...) and the
projection's own key function maps its name, or one of its alternative names, to exactly the
provider title's key. Exactly one such game is a match; two or more are ``ambiguous`` and
nothing breaks the tie, not even a Steam uid, because choosing between two IGDB games would
be a guess about which game was played. No fuzzy or similarity matching.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from hyperion.catalog.igdb import IGDBGameRecord
from hyperion.profile.connected import title_key
from hyperion.profile.xbox_history import xbox_title_key

# IGDB game_type (formerly category): 0 main_game, 4 standalone_expansion (Miles Morales, The
# Lost Legacy: a game of its own that needs no base game), 8 remake, 9 remaster,
# 10 expanded_game, 11 port. DLC, expansions, bundles, mods, episodes, seasons, forks, packs and
# updates are never the game a person played. Changing this set changes what IGDB answers, so
# it needs `playstation-catalog --refresh` and `console-metadata --refresh`
# (docs/runbooks/playstation-igdb-catalog.md).
ACCEPTED_GAME_TYPES = frozenset({0, 4, 8, 9, 10, 11})

# IGDB platform ids. Xbox: 6 PC (Windows), 11 Xbox, 12 Xbox 360, 49 Xbox One, 169 Series X|S.
XBOX_FAMILY_PLATFORMS = (6, 11, 12, 49, 169)
# PlayStation: 7 PS1, 8 PS2, 9 PS3, 38 PSP, 46 Vita, 48 PS4, 167 PS5.
PLAYSTATION_FAMILY_PLATFORMS = (7, 8, 9, 38, 46, 48, 167)

XBOX_PLATFORM_IDS = {
    "Xbox360": 12,
    "XboxOne": 49,
    "Durango": 49,
    "Scarlett": 169,
    "WindowsOneCore": 6,
}
PSN_PLATFORM_IDS = {
    "ps4_game": 48,
    "ps5_native_game": 167,
    "PS3": 9,
    "PSVITA": 46,
    "PSP": 38,
    "PS4": 48,
    "PS5": 167,
}

_FAMILIES: dict[str, tuple[dict[str, int], tuple[int, ...]]] = {
    "xbox": (XBOX_PLATFORM_IDS, XBOX_FAMILY_PLATFORMS),
    "playstation": (PSN_PLATFORM_IDS, PLAYSTATION_FAMILY_PLATFORMS),
}


def key_for(platform_family: str) -> Callable[[str], str]:
    """The projection's own key function for the family: the same one the table is keyed by."""
    return xbox_title_key if platform_family == "xbox" else title_key


def platform_ids_for(platform_family: str, values: Iterable[str]) -> tuple[int, ...]:
    """IGDB platform ids for the provider platform values seen on a title: the union of the
    mapped values. When any value is unmapped (PC, mobile, missing, an unknown category), or
    none maps, the whole family set is used instead. A search is never unfiltered: the family
    set is the loosest filter allowed."""
    table, family = _FAMILIES[platform_family]
    folded = {name.casefold(): platform for name, platform in table.items()}
    ids: set[int] = set()
    for value in values:
        platform = folded.get(value.casefold())
        if platform is None:
            return family
        ids.add(platform)
    return tuple(sorted(ids)) if ids else family


@dataclass(frozen=True)
class Resolution:
    resolution: str  # matched | aliased | ambiguous | no_match
    match_basis: str | None  # igdb_name | igdb_alternative_name | reviewed_alias
    record: IGDBGameRecord | None
    candidate_ids: tuple[int, ...]  # every IGDB id that passed both rules (for ambiguous)


def choose_record(
    provider_key: str, candidates: Sequence[IGDBGameRecord], key_fn: Callable[[str], str]
) -> Resolution:
    """Accept a candidate only on an exact key match of a whole game; see the module doc.
    The caller turns a hit obtained through a reviewed alias into ``aliased``."""
    qualifying: dict[int, tuple[IGDBGameRecord, str]] = {}
    if provider_key:
        for candidate in candidates:
            if candidate.game_type not in ACCEPTED_GAME_TYPES or candidate.game_id in qualifying:
                continue
            if key_fn(candidate.name) == provider_key:
                qualifying[candidate.game_id] = (candidate, "igdb_name")
            elif any(key_fn(alt) == provider_key for alt in candidate.alternative_names):
                qualifying[candidate.game_id] = (candidate, "igdb_alternative_name")
    ids = tuple(qualifying)
    if len(ids) == 1:
        record, basis = qualifying[ids[0]]
        return Resolution("matched", basis, record, ids)
    if len(ids) > 1:
        return Resolution("ambiguous", None, None, ids)
    return Resolution("no_match", None, None, ())
