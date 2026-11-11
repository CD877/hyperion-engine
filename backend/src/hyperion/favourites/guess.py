"""The guess pool (spec §7.5): games the history points at, in a fixed order.

Pure: no SQL and no clock, so a reload shows the same guesses. The caller supplies the
trajectory refs, the reported states, the non-withdrawn catalog rows and the ids to leave
out (the declared top five and passed games). Nothing under ``recommender/`` is involved.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Literal

from hyperion.decision.quick_check import looks_like_not_a_game
from hyperion.evidence import EvidenceRef
from hyperion.preferences.contracts import UserGameState
from hyperion.recommender.editions import edition_base_key

GuessBasis = Literal["enjoyed", "reported_completed", "completion_record", "hours"]


@dataclass(frozen=True)
class Guess:
    app_id: int
    name: str
    hours_total: float | None
    # Every observed fact that applies, in display order.
    basis: tuple[GuessBasis, ...]


def _hours(detail: Mapping[str, object]) -> float | None:
    value = detail.get("hours_total")
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if value > 0 else None


def hours_order(guess: Guess) -> tuple[int, float, int]:
    # Hours descending with unknown last, then app id.
    known = guess.hours_total is not None
    return (0 if known else 1, -(guess.hours_total or 0.0), guess.app_id)


def _candidates(
    refs: Iterable[EvidenceRef],
    states: Mapping[int, UserGameState],
    eligible: Mapping[int, tuple[str, Mapping[str, object]]],
    exclude: AbstractSet[int],
) -> list[Guess]:
    found: list[Guess] = []
    for ref in refs:
        detail = ref.detail
        app_id = detail.get("app_id")
        if isinstance(app_id, bool) or not isinstance(app_id, int):
            continue
        if app_id in exclude or app_id not in eligible:
            continue
        state = states.get(app_id)
        if state is not None and (state.excluded or state.enjoyment == "not_for_me"):
            continue
        if detail.get("uncertain_join") is True:
            continue
        name, tags = eligible[app_id]
        if looks_like_not_a_game(name, tags):
            continue
        hours = _hours(detail)
        basis: list[GuessBasis] = []
        if state is not None and state.enjoyment == "enjoyed":
            basis.append("enjoyed")
        if state is not None and state.status == "completed":
            basis.append("reported_completed")
        elif detail.get("has_completion_record") is True:
            basis.append("completion_record")
        if hours is not None:
            basis.append("hours")
        if basis:
            found.append(Guess(app_id, name, hours, tuple(basis)))
    return found


def _one_per_edition(candidates: Iterable[Guess]) -> list[Guess]:
    best: dict[str, Guess] = {}
    for guess in candidates:
        key = edition_base_key(guess.name)
        kept = best.get(key)
        if kept is None or hours_order(guess) < hours_order(kept):
            best[key] = guess
    return list(best.values())


def guess_pool(
    trajectory_refs: Iterable[EvidenceRef],
    states: Mapping[int, UserGameState],
    *,
    eligible: Mapping[int, tuple[str, Mapping[str, object]]],
    exclude: AbstractSet[int],
) -> tuple[Guess, ...]:
    """The whole ordered pool; the caller takes as many as there are open slots.

    ``eligible`` maps every non-withdrawn catalog id to its name and tags.
    """
    pool = sorted(
        _one_per_edition(_candidates(trajectory_refs, states, eligible, exclude)), key=hours_order
    )
    enjoyed = [g for g in pool if "enjoyed" in g.basis]
    played = [g for g in pool if "hours" in g.basis]
    finished = [g for g in pool if {"reported_completed", "completion_record"} & set(g.basis)]

    taken: dict[int, Guess] = {}

    def pull(lane: list[Guess]) -> bool:
        for guess in lane:
            if guess.app_id not in taken:
                taken[guess.app_id] = guess
                return True
        return False

    # E once, then H and C in turn; an enjoyed game never falls out of the pool.
    pull(enjoyed)
    while pull(played) | pull(finished):
        pass
    for guess in enjoyed:
        taken.setdefault(guess.app_id, guess)
    return tuple(taken.values())
