"""Supplement played-game history with genuine trophy-only game identities."""

import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from hyperion.models.psn import PsnEvidence
from hyperion.profile.playstation_metadata import is_known_playstation_game


def _key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.replace("™", "").replace("®", ""))
    return "".join(c for c in normalized.casefold() if c.isalnum())


# Sony sometimes names the played-game entry after a package while its trophy
# sets name the included game. These links suppress an additional weight only
# when that exact package is already present. They do not rename trophy history,
# create ownership, or match a console release to a PC edition.
_REPRESENTED_BY = {
    "Grand Theft Auto V": "Grand Theft Auto V (PlayStation 5)",
    "Dying Light 2: Stay Human": "Dying Light 2",
    "The Witcher 3: Wild Hunt": "The Witcher 3: Wild Hunt — Remastered",
    "Like a Dragon: Infinite Wealth": "Like a Dragon: Infinite Wealth PS4 & PS5",
    "Mortal Kombat 1 Trophies": "Mortal Kombat 1",
    "Mortal Kombat 11 Trophies": "Mortal Kombat 11",
    "Injustice 2 Trophies": "Injustice 2",
    "Guilty Gear Xrd -Revelator- Trophy": "Guilty Gear Xrd -Revelator-",
    "BLAZBLUE CROSS TAG BATTLE Trophy": "BLAZBLUE CROSS TAG BATTLE",
    "Devil May Cry 5": "Devil May Cry 5 Series",
    "Uncharted 4: A Thief's End": "UNCHARTED: Legacy of Thieves Collection",
    "Uncharted: The Lost Legacy": "UNCHARTED: Legacy of Thieves Collection",
    "Uncharted: Drake's Fortune Remastered": "Uncharted: The Nathan Drake Collection",
    "Uncharted 2: Among Thieves Remastered": "Uncharted: The Nathan Drake Collection",
    "Uncharted 3: Drake's Deception Remastered": "Uncharted: The Nathan Drake Collection",
    "Crash Bandicoot": "Crash Bandicoot N. Sane Trilogy",
    "Crash Bandicoot 2: Cortex Strikes Back": "Crash Bandicoot N. Sane Trilogy",
    "Crash Bandicoot: Warped": "Crash Bandicoot N. Sane Trilogy",
}
_ALIASES = {_key(title): _key(package) for title, package in _REPRESENTED_BY.items()}


@dataclass(frozen=True)
class TrophyTitleClassification:
    """Each named trophy set is its own supplemental game or represented by records.

    represented maps a trophy-set source key to the game records standing for it,
    each flagged True when the titles match exactly rather than via a package link.
    """

    supplemental: tuple[PsnEvidence, ...] = ()
    represented: Mapping[str, tuple[tuple[str, bool], ...]] = field(default_factory=dict)


def classify_trophy_titles(
    game_rows: Sequence[PsnEvidence],
    title_rows: Sequence[PsnEvidence],
    *,
    known_game_keys: frozenset[str] = frozenset(),
) -> TrophyTitleClassification:
    """Return unpersisted native history rows, never inferred playtime or sessions.

    A trophy set establishes game history even with zero earned trophies. Its
    update timestamp is not a last-played timestamp. Duplicate trophy sets keep
    their provider keys so the ordinary history projection can deduplicate them.
    """
    observed: dict[str, set[str]] = {}
    members: dict[str, list[tuple[str, frozenset[str]]]] = {}
    for row in game_rows:
        name, category = row.data.get("name"), row.data.get("category")
        if not isinstance(name, str) or not isinstance(category, str):
            continue
        if row.source_key not in known_game_keys and (
            category not in {"ps4_game", "ps5_native_game", "pspc_game"}
            and not (category == "unknown" and is_known_playstation_game(name))
        ):
            continue
        platforms: set[str] = set()
        if category in {"ps4_game", "ps5_native_game", "pspc_game"}:
            platforms.add(
                {"ps4_game": "PS4", "ps5_native_game": "PS5", "pspc_game": "PC"}[category]
            )
        title_id = row.data.get("titleId", row.source_key)
        if isinstance(title_id, str):
            if title_id.startswith("CUSA"):
                platforms.add("PS4")
            elif title_id.startswith("PPSA"):
                platforms.add("PS5")
        observed.setdefault(_key(name), set()).update(platforms)
        members.setdefault(_key(name), []).append((row.source_key, frozenset(platforms)))

    def standing_for(name_key: str, wanted: set[str], exact: bool) -> tuple[tuple[str, bool], ...]:
        return tuple(
            (source_key, exact)
            for source_key, platforms in members.get(name_key, ())
            if platforms & wanted
        )

    result = []
    represented: dict[str, tuple[tuple[str, bool], ...]] = {}
    for row in title_rows:
        name = row.data.get("trophyTitleName")
        if not isinstance(name, str) or not name.strip():
            continue
        key = _key(name)
        platform = row.data.get("trophyTitlePlatform")
        platforms = set(platform.upper().split(",")) if isinstance(platform, str) else set()
        platforms = {part.strip() for part in platforms}
        if platforms & observed.get(key, set()):
            represented[row.source_key] = standing_for(key, platforms, True)
            continue
        package = _ALIASES.get(key, "")
        if platforms & observed.get(package, set()):
            represented[row.source_key] = standing_for(package, platforms, False)
            continue
        # Identical display titles across releases need platform evidence.
        if (
            key == _key("DEATH STRANDING DIRECTOR'S CUT")
            and platform == "PS5"
            and "PS5" in observed.get(_key("DEATH STRANDING"), set())
        ):
            represented[row.source_key] = standing_for(_key("DEATH STRANDING"), {"PS5"}, False)
            continue
        if (
            key == _key("SUPER STREET FIGHTER IV")
            and platform == "PS4"
            and "PS4" in observed.get(_key("Ultra Street Fighter IV"), set())
        ):
            represented[row.source_key] = standing_for(
                _key("Ultra Street Fighter IV"), {"PS4"}, False
            )
            continue
        result.append(
            PsnEvidence(
                kind="game",
                source_key="trophy-title:" + row.source_key,
                observed_at=row.observed_at,
                data={
                    "name": name.strip(),
                    "category": "psn_trophy_game",
                    "trophyTitlePlatform": platform,
                    "playtime_seconds": None,
                    "lastPlayedDateTime": None,
                },
            )
        )
    return TrophyTitleClassification(tuple(result), represented)


def supplemental_game_rows(
    game_rows: Sequence[PsnEvidence],
    title_rows: Sequence[PsnEvidence],
    *,
    known_game_keys: frozenset[str] = frozenset(),
) -> tuple[PsnEvidence, ...]:
    """Trophy-only game rows; see classify_trophy_titles."""
    return classify_trophy_titles(
        game_rows, title_rows, known_game_keys=known_game_keys
    ).supplemental
