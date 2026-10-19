"""Supplement played-game history with genuine trophy-only game identities."""

import unicodedata
from collections.abc import Sequence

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


def supplemental_game_rows(
    game_rows: Sequence[PsnEvidence],
    title_rows: Sequence[PsnEvidence],
    *,
    known_game_keys: frozenset[str] = frozenset(),
) -> tuple[PsnEvidence, ...]:
    """Return unpersisted native history rows, never inferred playtime or sessions.

    A trophy set establishes game history even with zero earned trophies. Its
    update timestamp is not a last-played timestamp. Duplicate trophy sets keep
    their provider keys so the ordinary history projection can deduplicate them.
    """
    observed: dict[str, set[str]] = {}
    for row in game_rows:
        name, category = row.data.get("name"), row.data.get("category")
        if not isinstance(name, str) or not isinstance(category, str):
            continue
        if row.source_key not in known_game_keys and (
            category not in {"ps4_game", "ps5_native_game", "pspc_game"}
            and not (category == "unknown" and is_known_playstation_game(name))
        ):
            continue
        platforms = observed.setdefault(_key(name), set())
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
    result = []
    for row in title_rows:
        name = row.data.get("trophyTitleName")
        if not isinstance(name, str) or not name.strip():
            continue
        key = _key(name)
        platform = row.data.get("trophyTitlePlatform")
        platforms = set(platform.upper().split(",")) if isinstance(platform, str) else set()
        platforms = {part.strip() for part in platforms}
        if platforms & observed.get(key, set()) or platforms & observed.get(
            _ALIASES.get(key, ""), set()
        ):
            continue
        # Identical display titles across releases need platform evidence.
        if (
            key == _key("DEATH STRANDING DIRECTOR'S CUT")
            and platform == "PS5"
            and "PS5" in observed.get(_key("DEATH STRANDING"), set())
        ) or (
            key == _key("SUPER STREET FIGHTER IV")
            and platform == "PS4"
            and "PS4" in observed.get(_key("Ultra Street Fighter IV"), set())
        ):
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
    return tuple(result)
