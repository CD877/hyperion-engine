"""Names shared by storage, routes and ranking. No SQL and no model imports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

TOP_FIVE = "top_five"
TOP_FIVE_LIMIT = 5

# The ten hall-of-fame shelves, in the order the person is asked them.
SHELF_KEYS: tuple[str, ...] = (
    "made_me_a_gamer",
    "first_time_again",
    "comfort",
    "story",
    "world",
    "hidden_gem",
    "took_over",
    "proudest",
    "soundtrack",
    "changed_games",
)
PROMPT_KEYS: tuple[str, ...] = (TOP_FIVE, *SHELF_KEYS)

SOURCE = "user_report"
DUEL_CHOICES: tuple[str, ...] = ("low", "high", "neither")


@dataclass(frozen=True)
class Consequence:
    """What a write changed for suggestions (spec §7.7). ``message`` is the fixed copy."""

    shapes: bool
    # The shaping property: a curated subgenre or a tag label, else None.
    property: str | None
    catalog_count: int | None
    library_count: int | None
    already: bool
    message: str


@dataclass(frozen=True)
class DeclaredFavourite:
    """One declared game. ``declared_at`` is the earliest of its rows; ``prompt_keys``
    follows ``PROMPT_KEYS`` order."""

    app_id: int
    prompt_keys: tuple[str, ...]
    declared_at: datetime
