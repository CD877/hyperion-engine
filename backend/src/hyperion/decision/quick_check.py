"""Quick-check questions: which games to ask about, never what to rank.

A game is a question candidate (`barely_started`) when its merged playtime is small and it
has been idle a long while. That is an observation used only to choose what to ask: the
project rules out reading inactivity or low hours as dislike (`recommender/policy.py`), so
nothing here reaches ranking. Only the user's own answer, saved through `user_game_states`,
changes anything. The facts that do not depend on the current request ride the profile
snapshot (the `game_trajectory` refs); the state-row, current-picks and completion filters
run when the report is read, because a snapshot can be older than the latest answer or run.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.evidence import EvidenceRef
from hyperion.models.catalog_game import CatalogGame
from hyperion.preferences.contracts import UserGameState
from hyperion.preferences.service import list_game_states
from hyperion.private_api_contract import QuickCheckOut
from hyperion.profile import service as profiles
from hyperion.profile.completion import load_completions
from hyperion.profile.connected import load_connected_projection

MAX_HOURS = 2.0
MIN_IDLE_DAYS = 90
MAX_SHARE_OF_MAIN = 0.5  # of the HLTB main length, when known
QUESTIONS_PER_VISIT = 3

# No catalog type column exists, so a beta client, demo, server or tool is recognised by
# name and by Steam's own software tags. Best effort: "Not really a game" catches the rest.
_NOT_A_GAME_WORDS = (
    "beta",
    "demo",
    "playtest",
    "dedicated server",
    "server",
    "sdk",
    "benchmark",
    "editor",
    "dlc",
)
_NOT_A_GAME_TAGS = frozenset(
    {
        "software",
        "utilities",
        "game development",
        "design & illustration",
        "animation & modeling",
        "audio production",
        "video production",
        "photo editing",
        "web publishing",
        "demo",
    }
)


@dataclass(frozen=True)
class Flagged:
    app_id: int
    name: str
    hours: float
    last_played: datetime


def _utc(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        at = datetime.fromisoformat(value)
    except ValueError:
        return None
    return at.astimezone(UTC) if at.utcoffset() is not None else None


def barely_started(detail: Mapping[str, object], as_of: datetime) -> Flagged | None:
    """The request-independent rules over one `game_trajectory` ref's detail."""
    app_id, hours, name = detail.get("app_id"), detail.get("hours_total"), detail.get("name")
    last_played = _utc(detail.get("last_played_at"))
    if (
        not isinstance(app_id, int)
        or isinstance(app_id, bool)
        or not isinstance(hours, (int, float))
        or isinstance(hours, bool)
        or not isinstance(name, str)
        or last_played is None
    ):
        return None
    # Unknown or zero hours never flag: zero is `unplayed`, a different state.
    if not 0 < hours <= MAX_HOURS or (as_of - last_played).days < MIN_IDLE_DAYS:
        return None
    share = detail.get("hours_per_main")  # None when HLTB main length is unknown
    if (
        isinstance(share, (int, float))
        and not isinstance(share, bool)
        and share >= MAX_SHARE_OF_MAIN
    ):
        return None
    return Flagged(app_id, name, float(hours), last_played)


def flagged_from_evidence(evidence: Iterable[EvidenceRef], as_of: datetime) -> list[Flagged]:
    found = (barely_started(ref.detail, as_of) for ref in evidence if ref.kind == "game_trajectory")
    return sorted((f for f in found if f is not None), key=lambda f: f.app_id)


def looks_like_not_a_game(name: str, tags: Mapping[str, object]) -> bool:
    lowered = name.casefold()
    words = {w.strip(".,:;!?()[]\"'") for w in lowered.replace("-", " ").split()}
    padded = f" {' '.join(words)} "
    return any(f" {w} " in padded for w in _NOT_A_GAME_WORDS) or any(
        tag.casefold() in _NOT_A_GAME_TAGS for tag in tags
    )


def ask_order(steam_id: int, app_ids: Collection[int]) -> list[int]:
    """Stable per-account order, hashed so what is asked is not steered toward likely dislikes."""

    def digest(app_id: int) -> str:
        return hashlib.sha256(f"quick-check:{steam_id}:{app_id}".encode()).hexdigest()

    return sorted(app_ids, key=digest)


def choose(
    steam_id: int,
    flagged: Iterable[Flagged],
    *,
    answered: Collection[int],
    picked: Collection[int],
    uncertain: Collection[int],
    completed: Collection[int],
    catalog: Mapping[int, tuple[str, Mapping[str, object]]],
    limit: int = QUESTIONS_PER_VISIT,
) -> list[Flagged]:
    """Apply the request-time rules, then take up to `limit` in the stable hashed order."""
    pool = {
        f.app_id: f
        for f in flagged
        if f.app_id not in answered  # any state row, so every answer is permanent
        and f.app_id not in picked  # never "Play next: X" beside "is X for you?"
        and f.app_id not in uncertain  # an uncertain join may be another game
        and f.app_id not in completed  # a cited completion record exists
        and f.app_id in catalog  # a state needs the catalog identity
        and not looks_like_not_a_game(*catalog[f.app_id])
    }
    # The catalog name is the verified one; a trajectory without catalog features carries the id.
    return [replace(pool[a], name=catalog[a][0]) for a in ask_order(steam_id, pool)[:limit]]


async def load_flagged(
    session: AsyncSession,
    steam_id: int,
    picked: Collection[int],
    now: datetime,
    *,
    expected_auth_generation: UUID,
    limit: int = QUESTIONS_PER_VISIT,
    include_answered: bool = False,
) -> list[Flagged]:
    """Games to ask about now; empty when there is no current profile.

    `include_answered` and a large `limit` give the whole flagged set, answered games
    included, for the tally.
    """
    evidence = await profiles.get_current_profile_evidence(
        session, steam_id, now, expected_auth_generation=expected_auth_generation
    )
    if evidence is None:
        return []
    flagged = flagged_from_evidence(evidence, now)
    answered = await list_game_states(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    seen = {} if include_answered else answered
    ahead = [f for f in flagged if f.app_id not in seen and f.app_id not in picked]
    if not ahead:
        return []
    projection = await load_connected_projection(session, steam_id, expected_auth_generation)
    completions = await load_completions(session, steam_id, expected_auth_generation, projection)
    catalog = {
        app_id: (name, tags)
        for app_id, name, tags in (
            await session.execute(
                select(CatalogGame.app_id, CatalogGame.name, CatalogGame.tags).where(
                    CatalogGame.app_id.in_([f.app_id for f in ahead])
                )
            )
        ).all()
    }
    return choose(
        steam_id,
        ahead,
        answered=seen.keys(),
        picked=picked,
        uncertain=projection.history.uncertain_app_ids,
        completed={app for app, signals in completions.items() if signals},
        catalog=catalog,
        limit=limit,
    )


async def load_quick_check(
    session: AsyncSession,
    steam_id: int,
    picked: frozenset[int],
    now: datetime,
    *,
    expected_auth_generation: UUID,
) -> list[QuickCheckOut]:
    """The report's live `quick_check` field."""
    asked = await load_flagged(
        session, steam_id, picked, now, expected_auth_generation=expected_auth_generation
    )
    return [QuickCheckOut(app_id=f.app_id, name=f.name, hours=round(f.hours, 2)) for f in asked]


# --- tally -------------------------------------------------------------------------------

# How a stored state reads back as a Quick check answer. The first match wins; the order puts
# the answers that hide a game before the notes, which only mark a decision to stop asking.
ANSWER_LABELS = (
    "not_for_me",
    "not_really_a_game",
    "finished",
    "played_elsewhere",
    "still_want_to_play",
    "skipped",
)
# Answers saying the question was wrong about the game, not that the player disliked it.
FALSE_POSITIVE_ANSWERS = ("played_elsewhere", "finished", "not_really_a_game")
_NOTE_ANSWERS = {
    "quick check: want to play": "still_want_to_play",
    "quick check: skipped": "skipped",
}


def classify_answer(state: UserGameState) -> str:
    """The Quick check answer a stored state corresponds to, or "other" for any other state."""
    if state.enjoyment == "not_for_me":
        return "not_for_me"
    if state.excluded:
        return "not_really_a_game"
    if state.status == "completed":
        return "finished"
    if state.status == "played_elsewhere":
        return "played_elsewhere"
    return _NOTE_ANSWERS.get((state.note or "").casefold(), "other")


def tally(flagged_apps: Collection[int], states: Mapping[int, UserGameState]) -> dict[str, object]:
    """Descriptive counts only: nothing here is a gate or feeds a rule."""
    answered = {a: classify_answer(states[a]) for a in flagged_apps if a in states}
    mix = Counter(answered.values())
    false_positives = sum(mix[label] for label in FALSE_POSITIVE_ANSWERS)
    return {
        "flagged": len(flagged_apps),
        "answered": len(answered),
        "unanswered": len(flagged_apps) - len(answered),
        "response_rate": len(answered) / len(flagged_apps) if flagged_apps else None,
        "answers": {label: mix[label] for label in (*ANSWER_LABELS, "other")},
        "false_positives": {label: mix[label] for label in FALSE_POSITIVE_ANSWERS},
        "false_positive_share": false_positives / len(answered) if answered else None,
    }
