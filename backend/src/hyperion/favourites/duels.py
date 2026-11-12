"""This or that (spec §7.9): the shortlist, the pair order, the list order and the nominations.

Pure: no SQL and no clock, so a reload shows the same pairs in the same order. A duel answer
is testimony about memory ("which meant more to you?"), never an observation. All it may do is
reorder the person's own favourites list and nominate a game for a shelf; nothing here reads
the recommender, and nothing the recommender reads is built from it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations

from hyperion.favourites.contracts import DeclaredFavourite
from hyperion.favourites.guess import Guess

SHORTLIST_CAP = 8
UNDECLARED_CAP = 5
PAIR_LIMIT = 12
NOMINATION_MIN_WINS = 2


@dataclass(frozen=True)
class DuelAnswer:
    """One stored answer: the pair is ``low_app_id < high_app_id`` and ``choice`` names the
    winner (``low`` or ``high``) or ``neither``."""

    low_app_id: int
    high_app_id: int
    choice: str


@dataclass(frozen=True)
class Nomination:
    """An undeclared game the person chose over each of ``over`` (ascending, at least two)."""

    app_id: int
    over: tuple[int, ...]


def shortlist(
    declared: Sequence[DeclaredFavourite],
    pool: Sequence[Guess],
    *,
    cap: int = SHORTLIST_CAP,
    undeclared_cap: int = UNDECLARED_CAP,
) -> tuple[int, ...]:
    """The games worth asking about: the declared favourites, then undeclared pool games.

    Declared favourites come first in ``(declared_at, app_id)`` order, so a pair answered
    earlier stays on the shortlist when more are declared. Up to ``undeclared_cap`` games from
    the pool follow in pool order, and the whole list stops at ``cap``. A game appears once.
    """
    chosen: list[int] = []
    seen: set[int] = set()
    for favourite in sorted(declared, key=lambda item: (item.declared_at, item.app_id)):
        if favourite.app_id not in seen:
            seen.add(favourite.app_id)
            chosen.append(favourite.app_id)
    chosen = chosen[:cap]
    extras = 0
    for guess in pool:
        if len(chosen) >= cap or extras >= undeclared_cap:
            break
        if guess.app_id in seen:
            continue
        seen.add(guess.app_id)
        chosen.append(guess.app_id)
        extras += 1
    return tuple(chosen)


def _pair_key(steam_id: int, low: int, high: int) -> str:
    return sha256(f"{steam_id}:{low}:{high}".encode()).hexdigest()


def pair_order(
    steam_id: int,
    games: Sequence[int],
    *,
    answered: AbstractSet[tuple[int, int]],
    blocked: AbstractSet[int],
    edition_keys: Mapping[int, str],
    limit: int = PAIR_LIMIT,
) -> tuple[tuple[int, int], ...]:
    """Up to ``limit`` unordered pairs as ``(low, high)``, in a stable per-account order.

    A pair is left out when it has been answered (any choice), when either game is blocked
    (Not for me, passed or withdrawn), or when both games share an edition key (a game and its
    own deluxe edition are one game). A game with no edition key is never constrained. The
    order is the hex digest of ``"{steam_id}:{low}:{high}"``, so it does not depend on the
    order ``games`` came in, and a pair keeps its place when another is answered.
    """
    pairs: list[tuple[int, int]] = []
    for low, high in combinations(sorted(set(games)), 2):
        if (low, high) in answered or low in blocked or high in blocked:
            continue
        key = edition_keys.get(low)
        if key is not None and key == edition_keys.get(high):
            continue
        pairs.append((low, high))
    pairs.sort(key=lambda pair: _pair_key(steam_id, *pair))
    return tuple(pairs[:limit])


def _winner_and_loser(answer: DuelAnswer) -> tuple[int, int] | None:
    if answer.choice == "low":
        return answer.low_app_id, answer.high_app_id
    if answer.choice == "high":
        return answer.high_app_id, answer.low_app_id
    return None


def favourite_order(
    declared: Sequence[DeclaredFavourite], duels: Sequence[DuelAnswer]
) -> tuple[int, ...]:
    """The declared favourites, most meaningful first.

    More games chosen over comes first, then fewer times passed over, then ``declared_at``,
    then ``app_id``. A game is counted against any opponent, declared or not; ``neither``
    counts for nobody. Nothing returned here is a number a person is shown.
    """
    wins: dict[int, int] = defaultdict(int)
    losses: dict[int, int] = defaultdict(int)
    for answer in duels:
        outcome = _winner_and_loser(answer)
        if outcome is not None:
            wins[outcome[0]] += 1
            losses[outcome[1]] += 1
    ranked = sorted(
        declared,
        key=lambda item: (-wins[item.app_id], losses[item.app_id], item.declared_at, item.app_id),
    )
    return tuple(item.app_id for item in ranked)


def nominations(
    duels: Sequence[DuelAnswer], declared: AbstractSet[int], passed: AbstractSet[int]
) -> tuple[Nomination, ...]:
    """Undeclared games chosen over at least two different games, never a declared or
    passed game. Most games chosen over first, then ``app_id``."""
    beaten: dict[int, set[int]] = defaultdict(set)
    for answer in duels:
        outcome = _winner_and_loser(answer)
        if outcome is not None:
            beaten[outcome[0]].add(outcome[1])
    found = [
        Nomination(app_id, tuple(sorted(over)))
        for app_id, over in beaten.items()
        if len(over) >= NOMINATION_MIN_WINS and app_id not in declared and app_id not in passed
    ]
    return tuple(sorted(found, key=lambda item: (-len(item.over), item.app_id)))
