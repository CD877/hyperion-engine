"""The hall-of-fame shelves (spec §7.8): which prompts to ask next and which games to offer.

Pure: no SQL and no clock, so a reload shows the same prompts and chips. The caller supplies
what the person has answered and skipped, their declared top five, the guess pool and any
duel nominations. A shelf answer is testimony, and nothing here reads the recommender.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from hyperion.favourites.contracts import SHELF_KEYS
from hyperion.favourites.guess import Guess, GuessBasis, hours_order

DOSE_SIZE = 3
SUGGESTION_LIMIT = 3

_FINISHED: frozenset[str] = frozenset({"reported_completed", "completion_record"})


@dataclass(frozen=True)
class ShelfSuggestion:
    app_id: int
    name: str
    # Every observed fact that applies, in display order; empty for a game with no history.
    basis: tuple[GuessBasis, ...]
    nominated: bool
    hours_total: float | None = None


def shelf_dose(
    answered: AbstractSet[str], skipped: AbstractSet[str], *, size: int = DOSE_SIZE
) -> tuple[str, ...]:
    """The first ``size`` shelves neither answered nor skipped, in table order."""
    return tuple(key for key in SHELF_KEYS if key not in answered and key not in skipped)[:size]


def _is_finished(suggestion: ShelfSuggestion) -> bool:
    return bool(_FINISHED & set(suggestion.basis))


def _is_played(suggestion: ShelfSuggestion) -> bool:
    return "hours" in suggestion.basis


# A shelf that asks for one kind of game takes that kind first (spec §7.8).
_PREFERRED: Mapping[str, Callable[[ShelfSuggestion], bool]] = {
    "proudest": _is_finished,
    "took_over": _is_played,
}


def _hours_key(suggestion: ShelfSuggestion) -> tuple[int, float, int]:
    return hours_order(
        Guess(suggestion.app_id, suggestion.name, suggestion.hours_total, suggestion.basis)
    )


def shelf_suggestions(
    key: str,
    *,
    nominations: Sequence[int],
    declared_top_five: Sequence[int],
    on_shelves: AbstractSet[int],
    pool: Sequence[Guess],
    limit: int = SUGGESTION_LIMIT,
    names: Mapping[int, str] | None = None,
) -> tuple[ShelfSuggestion, ...]:
    """Up to ``limit`` chips for one shelf.

    Order: duel nominations, then top-five favourites not already on a shelf, then the guess
    pool. ``proudest`` and ``took_over`` pull their kind of game to the front of that last
    pair. A game appears once, and an id with no name to show is left out. ``names`` names
    the games the pool does not carry (declared favourites).
    """
    if key not in SHELF_KEYS:
        raise ValueError(f"not a shelf key: {key!r}")
    in_pool = {guess.app_id: guess for guess in pool}
    labels = names or {}

    def chip(app_id: int, nominated: bool) -> ShelfSuggestion | None:
        guess = in_pool.get(app_id)
        if guess is not None:
            return ShelfSuggestion(app_id, guess.name, guess.basis, nominated, guess.hours_total)
        name = labels.get(app_id)
        if name is None:
            return None
        return ShelfSuggestion(app_id, name, (), nominated)

    seen: set[int] = set()
    first: list[ShelfSuggestion] = []
    for app_id in nominations:
        if app_id not in seen and (found := chip(app_id, True)) is not None:
            seen.add(app_id)
            first.append(found)
    rest: list[ShelfSuggestion] = []
    for app_id in (*declared_top_five, *(guess.app_id for guess in pool)):
        if app_id in seen or app_id in on_shelves:
            continue
        if (found := chip(app_id, False)) is not None:
            seen.add(app_id)
            rest.append(found)
    preferred = _PREFERRED.get(key)
    if preferred is not None:
        wanted = sorted((s for s in rest if preferred(s)), key=_hours_key)
        rest = wanted + [s for s in rest if not preferred(s)]
    return tuple((first + rest)[:limit])
