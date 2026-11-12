"""Declared favourites: declare, remove, pass, list, search and guess (spec §7.3-§7.5).

Every write takes the account lock first, so the top-five count and a shelf replace run
inside it. ``state_revision`` moves only when a ``user_favourites`` row is inserted or
deleted; passes never move it. The consequence copy is built in ``consequence.py``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from hyperion.catalog import encoder
from hyperion.catalog.store import catalog_feature_from_game
from hyperion.data_versions import AccountChanged, bump_state_revision, lock_account
from hyperion.evidence import EvidenceRef
from hyperion.favourites.anchor import FavouriteProperty
from hyperion.favourites.consequence import (
    NOT_SHAPING,
    Consequence,
    build_consequence,
    shaping,
)
from hyperion.favourites.contracts import (
    DUEL_CHOICES,
    PROMPT_KEYS,
    SHELF_KEYS,
    TOP_FIVE,
    TOP_FIVE_LIMIT,
    DeclaredFavourite,
)
from hyperion.favourites.duels import (
    DuelAnswer,
    Nomination,
    favourite_order,
    pair_order,
    shortlist,
)
from hyperion.favourites.duels import nominations as find_nominations
from hyperion.favourites.guess import Guess, GuessBasis, guess_pool
from hyperion.favourites.shelves import shelf_dose, shelf_suggestions
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.favourite import (
    UserFavouriteDuelRow,
    UserFavouritePassRow,
    UserFavouriteRow,
    UserFavouriteShelfSkipRow,
)
from hyperion.preferences.contracts import UserGameState
from hyperion.preferences.service import (
    AccountContextChanged,
    UnknownCatalogGame,
    list_game_states,
)
from hyperion.profile.service import get_latest_profile_evidence
from hyperion.recommender.editions import edition_base_key
from hyperion.recommender.tag_idf import get_tag_idf

SEARCH_MIN_LENGTH = 2
SEARCH_LIMIT = 10


class FavouriteNotForMe(Exception):
    """The game is marked Not for me; it cannot also be a favourite."""


class TopFiveFull(Exception):
    """The top five already holds five other games."""


@dataclass(frozen=True)
class FavouriteWrite:
    changed: bool
    consequence: Consequence | None


@dataclass(frozen=True)
class FavouriteEntry:
    app_id: int
    name: str
    cover_url: str
    prompt_keys: tuple[str, ...]
    # False when a favourite is kept but does not shape suggestions; ``reason`` says why.
    shapes: bool
    reason: str | None
    # The one property it shapes suggestions through; None when it shapes none.
    property: FavouriteProperty | None


@dataclass(frozen=True)
class GuessEntry:
    app_id: int
    name: str
    cover_url: str
    hours_total: float | None
    basis: tuple[GuessBasis, ...]


@dataclass(frozen=True)
class GuessResult:
    guesses: tuple[GuessEntry, ...]
    # False when there is no profile snapshot or the history pool is empty (a synced library of
    # zero games), so the person sees the empty-history copy. The pool is counted before
    # declared and passed games leave it, so answering every guess keeps it True.
    has_history: bool


@dataclass(frozen=True)
class SearchHit:
    app_id: int
    name: str
    cover_url: str


@dataclass(frozen=True)
class ShelfAnswer:
    prompt_key: str
    app_id: int
    name: str


@dataclass(frozen=True)
class ShelfSuggestionEntry:
    app_id: int
    name: str
    cover_url: str
    hours_total: float | None
    basis: tuple[GuessBasis, ...]
    nominated: bool


@dataclass(frozen=True)
class ShelfDose:
    prompt_key: str
    suggestions: tuple[ShelfSuggestionEntry, ...]


@dataclass(frozen=True)
class ShelvesResult:
    answered: tuple[ShelfAnswer, ...]
    # Shelf keys the person hid and has not answered since, in table order.
    skipped: tuple[str, ...]
    # The next prompts to ask (at most three); empty once every shelf is answered or skipped.
    dose: tuple[ShelfDose, ...]


@dataclass(frozen=True)
class DuelPair:
    low: int
    high: int
    low_name: str
    high_name: str


@dataclass(frozen=True)
class DuelOver:
    app_id: int
    name: str


@dataclass(frozen=True)
class DuelNomination:
    app_id: int
    name: str
    # The games it was chosen over, ascending by app id; at least two.
    over: tuple[DuelOver, ...]


@dataclass(frozen=True)
class DuelsResult:
    # Up to twelve pairs to ask about, in a stable per-account order.
    pairs: tuple[DuelPair, ...]
    nominations: tuple[DuelNomination, ...]


async def _fence(
    session: AsyncSession, steam_id: int, generation: UUID, *, read: bool = False
) -> None:
    try:
        await lock_account(session, steam_id, generation, read=read)
    except AccountChanged:
        raise AccountContextChanged() from None


def _check_prompt(prompt_key: str) -> None:
    if prompt_key not in PROMPT_KEYS:
        raise ValueError(f"unknown prompt key {prompt_key!r}")


def _check_shelf(prompt_key: str) -> None:
    """The top five is never skipped: only the ten shelves are."""
    if prompt_key not in SHELF_KEYS:
        raise ValueError(f"not a shelf key {prompt_key!r}")


async def resolve_favourite_game(session: AsyncSession, app_id: int) -> CatalogGame | None:
    """The one eligibility rule: a catalog row that is not withdrawn, native rows included."""
    game: CatalogGame | None = await session.scalar(
        select(CatalogGame).where(
            CatalogGame.app_id == app_id, CatalogGame.metadata_status != "withdrawn"
        )
    )
    return game


async def _owned_rows(
    session: AsyncSession, steam_id: int, generation: UUID
) -> list[UserFavouriteRow]:
    return list(
        await session.scalars(
            select(UserFavouriteRow).where(
                UserFavouriteRow.steam_id == steam_id,
                UserFavouriteRow.auth_generation == generation,
            )
        )
    )


async def load_declared(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> tuple[DeclaredFavourite, ...]:
    """Declared games the catalog still serves, oldest declaration first."""
    await _fence(session, steam_id, expected_auth_generation, read=True)
    rows = (
        await session.execute(
            select(
                UserFavouriteRow.app_id,
                UserFavouriteRow.prompt_key,
                UserFavouriteRow.declared_at,
                CatalogGame.name,
            )
            .join(CatalogGame, CatalogGame.app_id == UserFavouriteRow.app_id)
            .where(
                UserFavouriteRow.steam_id == steam_id,
                UserFavouriteRow.auth_generation == expected_auth_generation,
                CatalogGame.metadata_status != "withdrawn",
            )
        )
    ).all()
    keys: dict[int, set[str]] = {}
    first: dict[int, datetime] = {}
    names: dict[int, str] = {}
    for row in rows:
        names[row.app_id] = row.name
        keys.setdefault(row.app_id, set()).add(row.prompt_key)
        if row.app_id not in first or row.declared_at < first[row.app_id]:
            first[row.app_id] = row.declared_at
    ordered = sorted(keys, key=lambda app_id: (first[app_id], app_id))
    return tuple(
        DeclaredFavourite(
            app_id=app_id,
            prompt_keys=tuple(key for key in PROMPT_KEYS if key in keys[app_id]),
            declared_at=first[app_id],
            name=names[app_id],
        )
        for app_id in ordered
    )


async def declare(
    session: AsyncSession,
    steam_id: int,
    prompt_key: str,
    app_id: int,
    *,
    expected_auth_generation: UUID,
) -> FavouriteWrite:
    _check_prompt(prompt_key)
    await _fence(session, steam_id, expected_auth_generation)
    game = await resolve_favourite_game(session, app_id)
    if game is None:
        raise UnknownCatalogGame()
    states = await list_game_states(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    state = states.get(app_id)
    if state is not None and state.enjoyment == "not_for_me":
        raise FavouriteNotForMe()
    rows = await _owned_rows(session, steam_id, expected_auth_generation)
    already = any(row.app_id == app_id for row in rows)
    if any(row.prompt_key == prompt_key and row.app_id == app_id for row in rows):
        return FavouriteWrite(
            False,
            await build_consequence(
                session,
                steam_id,
                app_id,
                expected_auth_generation=expected_auth_generation,
                already=True,
            ),
        )
    if prompt_key == TOP_FIVE:
        if sum(1 for row in rows if row.prompt_key == TOP_FIVE) >= TOP_FIVE_LIMIT:
            raise TopFiveFull()
    else:
        await session.execute(
            delete(UserFavouriteRow).where(
                UserFavouriteRow.steam_id == steam_id,
                UserFavouriteRow.auth_generation == expected_auth_generation,
                UserFavouriteRow.prompt_key == prompt_key,
            )
        )
        # Answering a skipped shelf un-skips it in the same transaction.
        await session.execute(
            delete(UserFavouriteShelfSkipRow).where(
                UserFavouriteShelfSkipRow.steam_id == steam_id,
                UserFavouriteShelfSkipRow.auth_generation == expected_auth_generation,
                UserFavouriteShelfSkipRow.prompt_key == prompt_key,
            )
        )
    session.add(
        UserFavouriteRow(
            steam_id=steam_id,
            auth_generation=expected_auth_generation,
            prompt_key=prompt_key,
            app_id=app_id,
        )
    )
    await session.flush()
    await bump_state_revision(session, steam_id, expected_auth_generation=expected_auth_generation)
    return FavouriteWrite(
        True,
        await build_consequence(
            session,
            steam_id,
            app_id,
            expected_auth_generation=expected_auth_generation,
            already=already,
        ),
    )


async def remove(
    session: AsyncSession,
    steam_id: int,
    prompt_key: str,
    app_id: int,
    *,
    expected_auth_generation: UUID,
) -> FavouriteWrite:
    _check_prompt(prompt_key)
    await _fence(session, steam_id, expected_auth_generation)
    gone = await session.execute(
        delete(UserFavouriteRow)
        .where(
            UserFavouriteRow.steam_id == steam_id,
            UserFavouriteRow.auth_generation == expected_auth_generation,
            UserFavouriteRow.prompt_key == prompt_key,
            UserFavouriteRow.app_id == app_id,
        )
        .returning(UserFavouriteRow.app_id)
    )
    changed = gone.first() is not None
    if changed:
        await bump_state_revision(
            session, steam_id, expected_auth_generation=expected_auth_generation
        )
    # A game kept on another shelf still shapes suggestions; only the last row ends it.
    elsewhere = await session.scalar(
        select(func.count())
        .select_from(UserFavouriteRow)
        .where(
            UserFavouriteRow.steam_id == steam_id,
            UserFavouriteRow.auth_generation == expected_auth_generation,
            UserFavouriteRow.app_id == app_id,
        )
    )
    if not elsewhere:
        return FavouriteWrite(changed, NOT_SHAPING)
    return FavouriteWrite(
        changed,
        await build_consequence(
            session,
            steam_id,
            app_id,
            expected_auth_generation=expected_auth_generation,
            still_elsewhere=True,
        ),
    )


async def set_pass(
    session: AsyncSession, steam_id: int, app_id: int, *, expected_auth_generation: UUID
) -> FavouriteWrite:
    await _fence(session, steam_id, expected_auth_generation)
    if await resolve_favourite_game(session, app_id) is None:
        raise UnknownCatalogGame()
    stored = await session.execute(
        insert(UserFavouritePassRow)
        .values(steam_id=steam_id, auth_generation=expected_auth_generation, app_id=app_id)
        .on_conflict_do_nothing()
        .returning(UserFavouritePassRow.app_id)
    )
    return FavouriteWrite(stored.first() is not None, None)


async def clear_pass(
    session: AsyncSession, steam_id: int, app_id: int, *, expected_auth_generation: UUID
) -> FavouriteWrite:
    await _fence(session, steam_id, expected_auth_generation)
    gone = await session.execute(
        delete(UserFavouritePassRow)
        .where(
            UserFavouritePassRow.steam_id == steam_id,
            UserFavouritePassRow.auth_generation == expected_auth_generation,
            UserFavouritePassRow.app_id == app_id,
        )
        .returning(UserFavouritePassRow.app_id)
    )
    return FavouriteWrite(gone.first() is not None, None)


async def set_shelf_skip(
    session: AsyncSession, steam_id: int, prompt_key: str, *, expected_auth_generation: UUID
) -> FavouriteWrite:
    """Hide a shelf. An answered shelf has nothing to hide, so it stays unchanged."""
    _check_shelf(prompt_key)
    await _fence(session, steam_id, expected_auth_generation)
    answered = await session.scalar(
        select(func.count())
        .select_from(UserFavouriteRow)
        .join(CatalogGame, CatalogGame.app_id == UserFavouriteRow.app_id)
        .where(
            UserFavouriteRow.steam_id == steam_id,
            UserFavouriteRow.auth_generation == expected_auth_generation,
            UserFavouriteRow.prompt_key == prompt_key,
            CatalogGame.metadata_status != "withdrawn",
        )
    )
    if answered:
        return FavouriteWrite(False, None)
    stored = await session.execute(
        insert(UserFavouriteShelfSkipRow)
        .values(steam_id=steam_id, auth_generation=expected_auth_generation, prompt_key=prompt_key)
        .on_conflict_do_nothing()
        .returning(UserFavouriteShelfSkipRow.prompt_key)
    )
    return FavouriteWrite(stored.first() is not None, None)


async def clear_shelf_skip(
    session: AsyncSession, steam_id: int, prompt_key: str, *, expected_auth_generation: UUID
) -> FavouriteWrite:
    _check_shelf(prompt_key)
    await _fence(session, steam_id, expected_auth_generation)
    gone = await session.execute(
        delete(UserFavouriteShelfSkipRow)
        .where(
            UserFavouriteShelfSkipRow.steam_id == steam_id,
            UserFavouriteShelfSkipRow.auth_generation == expected_auth_generation,
            UserFavouriteShelfSkipRow.prompt_key == prompt_key,
        )
        .returning(UserFavouriteShelfSkipRow.prompt_key)
    )
    return FavouriteWrite(gone.first() is not None, None)


async def list_favourites(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> tuple[FavouriteEntry, ...]:
    declared = await load_declared(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    if not declared:
        return ()
    states = await list_game_states(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    games = {
        row.app_id: row
        for row in await session.scalars(
            select(CatalogGame).where(CatalogGame.app_id.in_([d.app_id for d in declared]))
        )
    }
    tag_idf = await get_tag_idf(session)
    expected = encoder.verified_encoder_version()
    answers, _ = await _duel_answers(session, steam_id, expected_auth_generation)
    by_app = {favourite.app_id: favourite for favourite in declared}
    entries: list[FavouriteEntry] = []
    for app_id in favourite_order(declared, answers):
        favourite = by_app[app_id]
        state = states.get(favourite.app_id)
        game = games[favourite.app_id]
        prop, reason = shaping(
            catalog_feature_from_game(game),
            not_for_me=state is not None and state.enjoyment == "not_for_me",
            tag_idf=tag_idf,
            expected_encoder_version=expected,
        )
        entries.append(
            FavouriteEntry(
                app_id=favourite.app_id,
                name=game.name,
                cover_url=game.cover_url,
                prompt_keys=favourite.prompt_keys,
                shapes=prop is not None,
                reason=reason,
                property=prop,
            )
        )
    return tuple(entries)


async def guesses(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> GuessResult:
    """Up to ``5 - declared top five`` games the history points at (spec §7.5)."""
    declared = await load_declared(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    evidence = await get_latest_profile_evidence(
        session, steam_id, datetime.now(UTC), expected_auth_generation=expected_auth_generation
    )
    if evidence is None:
        return GuessResult((), False)
    inputs = await _history_inputs(
        session, steam_id, evidence, expected_auth_generation=expected_auth_generation
    )
    # "History" is the pool before declared and passed games leave it: a synced library of
    # zero games builds a snapshot with an empty pool, while someone who has answered every
    # guess still has a history.
    has_history = bool(_pool_from(inputs, exclude=frozenset()))
    top_five = {d.app_id for d in declared if TOP_FIVE in d.prompt_keys}
    open_slots = TOP_FIVE_LIMIT - len(top_five)
    if open_slots <= 0:
        return GuessResult((), has_history)
    passed = await _passed(session, steam_id, expected_auth_generation)
    pool = _pool_from(inputs, exclude=top_five | passed)
    return GuessResult(
        tuple(
            GuessEntry(g.app_id, g.name, inputs.covers[g.app_id], g.hours_total, g.basis)
            for g in pool[:open_slots]
        ),
        has_history,
    )


async def _passed(session: AsyncSession, steam_id: int, generation: UUID) -> set[int]:
    return set(
        await session.scalars(
            select(UserFavouritePassRow.app_id).where(
                UserFavouritePassRow.steam_id == steam_id,
                UserFavouritePassRow.auth_generation == generation,
            )
        )
    )


@dataclass(frozen=True)
class _HistoryInputs:
    """What the guess pool is drawn from, read once so it can be filtered more than one way."""

    refs: tuple[EvidenceRef, ...]
    states: Mapping[int, UserGameState]
    eligible: Mapping[int, tuple[str, Mapping[str, object]]]
    covers: dict[int, str]


def _pool_from(inputs: _HistoryInputs, *, exclude: AbstractSet[int]) -> tuple[Guess, ...]:
    return guess_pool(inputs.refs, inputs.states, eligible=inputs.eligible, exclude=exclude)


async def _history_pool(
    session: AsyncSession,
    steam_id: int,
    evidence: Sequence[EvidenceRef],
    *,
    exclude: set[int],
    expected_auth_generation: UUID,
) -> tuple[tuple[Guess, ...], dict[int, str]]:
    """The ordered guess pool over the person's own history, and the cover of each game in it."""
    inputs = await _history_inputs(
        session, steam_id, evidence, expected_auth_generation=expected_auth_generation
    )
    return _pool_from(inputs, exclude=exclude), inputs.covers


async def _history_inputs(
    session: AsyncSession,
    steam_id: int,
    evidence: Sequence[EvidenceRef],
    *,
    expected_auth_generation: UUID,
) -> _HistoryInputs:
    states = await list_game_states(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    refs = [ref for ref in evidence if ref.kind == "game_trajectory"]
    wanted = {
        app_id
        for ref in refs
        if isinstance(app_id := ref.detail.get("app_id"), int) and not isinstance(app_id, bool)
    }
    catalog = {
        row.app_id: row
        for row in await session.execute(
            select(
                CatalogGame.app_id, CatalogGame.name, CatalogGame.tags, CatalogGame.cover_url
            ).where(CatalogGame.app_id.in_(wanted), CatalogGame.metadata_status != "withdrawn")
        )
    }
    eligible: Mapping[int, tuple[str, Mapping[str, object]]] = {
        app_id: (row.name, row.tags) for app_id, row in catalog.items()
    }
    return _HistoryInputs(
        tuple(refs), states, eligible, {app_id: row.cover_url for app_id, row in catalog.items()}
    )


async def shelves(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> ShelvesResult:
    """What the hall of fame shows: answered shelves, skipped keys and the next three prompts.

    A game the person passed on stays out of the chips, as it stays out of the top-five
    guesses; a top-five game stays in so its own history shows beside it.
    """
    declared = await load_declared(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    answered = tuple(
        ShelfAnswer(key, d.app_id, d.name or "")
        for key in SHELF_KEYS
        for d in declared
        if key in d.prompt_keys
    )
    answered_keys = {a.prompt_key for a in answered}
    hidden = set(
        await session.scalars(
            select(UserFavouriteShelfSkipRow.prompt_key).where(
                UserFavouriteShelfSkipRow.steam_id == steam_id,
                UserFavouriteShelfSkipRow.auth_generation == expected_auth_generation,
            )
        )
    )
    skipped = tuple(key for key in SHELF_KEYS if key in hidden and key not in answered_keys)
    keys = shelf_dose(answered_keys, set(skipped))
    if not keys:
        return ShelvesResult(answered, skipped, ())
    top_five = [d.app_id for d in declared if TOP_FIVE in d.prompt_keys]
    evidence = await get_latest_profile_evidence(
        session, steam_id, datetime.now(UTC), expected_auth_generation=expected_auth_generation
    )
    pool: tuple[Guess, ...] = ()
    covers: dict[int, str] = {}
    if evidence is not None:
        pool, covers = await _history_pool(
            session,
            steam_id,
            evidence,
            exclude=await _passed(session, steam_id, expected_auth_generation),
            expected_auth_generation=expected_auth_generation,
        )
    missing = [app_id for app_id in top_five if app_id not in covers]
    if missing:
        covers.update(
            {
                row.app_id: row.cover_url
                for row in await session.execute(
                    select(CatalogGame.app_id, CatalogGame.cover_url).where(
                        CatalogGame.app_id.in_(missing)
                    )
                )
            }
        )
    names = {d.app_id: d.name for d in declared if d.name}
    answers, known = await _duel_answers(session, steam_id, expected_auth_generation)
    blocked = await _blocked(session, steam_id, expected_auth_generation)
    nominated = [
        n.app_id
        for n in find_nominations(answers, {d.app_id for d in declared}, blocked)
        if n.app_id in known
    ]
    for app_id in nominated:
        names.setdefault(app_id, known[app_id][0])
        covers.setdefault(app_id, known[app_id][1])
    on_shelves = {a.app_id for a in answered}
    dose = tuple(
        ShelfDose(
            key,
            tuple(
                ShelfSuggestionEntry(
                    s.app_id, s.name, covers.get(s.app_id, ""), s.hours_total, s.basis, s.nominated
                )
                for s in shelf_suggestions(
                    key,
                    nominations=nominated,
                    declared_top_five=top_five,
                    on_shelves=on_shelves,
                    pool=pool,
                    names=names,
                )
            ),
        )
        for key in keys
    )
    return ShelvesResult(answered, skipped, dose)


async def _duel_answers(
    session: AsyncSession, steam_id: int, generation: UUID
) -> tuple[tuple[DuelAnswer, ...], dict[int, tuple[str, str]]]:
    """The person's answers whose two games the catalog still serves, and each game's
    ``(name, cover_url)``. An answer touching a withdrawn game counts for nothing."""
    low_game = aliased(CatalogGame)
    high_game = aliased(CatalogGame)
    rows = (
        await session.execute(
            select(
                UserFavouriteDuelRow.low_app_id,
                UserFavouriteDuelRow.high_app_id,
                UserFavouriteDuelRow.choice,
                low_game.name.label("low_name"),
                low_game.cover_url.label("low_cover"),
                high_game.name.label("high_name"),
                high_game.cover_url.label("high_cover"),
            )
            .join(low_game, low_game.app_id == UserFavouriteDuelRow.low_app_id)
            .join(high_game, high_game.app_id == UserFavouriteDuelRow.high_app_id)
            .where(
                UserFavouriteDuelRow.steam_id == steam_id,
                UserFavouriteDuelRow.auth_generation == generation,
                low_game.metadata_status != "withdrawn",
                high_game.metadata_status != "withdrawn",
            )
            .order_by(UserFavouriteDuelRow.low_app_id, UserFavouriteDuelRow.high_app_id)
        )
    ).all()
    known: dict[int, tuple[str, str]] = {}
    for row in rows:
        known[row.low_app_id] = (row.low_name, row.low_cover)
        known[row.high_app_id] = (row.high_name, row.high_cover)
    return (
        tuple(DuelAnswer(row.low_app_id, row.high_app_id, row.choice) for row in rows),
        known,
    )


async def _blocked(session: AsyncSession, steam_id: int, generation: UUID) -> set[int]:
    """Games a duel never offers or nominates: passed and marked Not for me."""
    states = await list_game_states(session, steam_id, expected_auth_generation=generation)
    return await _passed(session, steam_id, generation) | {
        app_id for app_id, state in states.items() if state.enjoyment == "not_for_me"
    }


async def answer_duel(
    session: AsyncSession,
    steam_id: int,
    low_app_id: int,
    high_app_id: int,
    choice: str,
    *,
    expected_auth_generation: UUID,
) -> FavouriteWrite:
    """Store which of two games meant more, or ``neither``; a later answer replaces it.

    Testimony only: it never moves ``state_revision`` and nothing the recommender reads.
    ``changed`` is False when the stored choice is already this one.
    """
    if choice not in DUEL_CHOICES:
        raise ValueError(f"not a duel choice: {choice!r}")
    if low_app_id >= high_app_id:
        raise ValueError("a duel is stored with the lower app id first")
    await _fence(session, steam_id, expected_auth_generation)
    for app_id in (low_app_id, high_app_id):
        if await resolve_favourite_game(session, app_id) is None:
            raise UnknownCatalogGame()
    statement = insert(UserFavouriteDuelRow).values(
        steam_id=steam_id,
        auth_generation=expected_auth_generation,
        low_app_id=low_app_id,
        high_app_id=high_app_id,
        choice=choice,
        answered_at=func.now(),
    )
    stored = await session.execute(
        statement.on_conflict_do_update(
            index_elements=["steam_id", "low_app_id", "high_app_id"],
            set_={"choice": statement.excluded.choice, "answered_at": func.now()},
            where=UserFavouriteDuelRow.choice != statement.excluded.choice,
        ).returning(UserFavouriteDuelRow.low_app_id)
    )
    return FavouriteWrite(stored.first() is not None, None)


def _nomination_entry(
    nomination: Nomination, known: Mapping[int, tuple[str, str]]
) -> DuelNomination:
    return DuelNomination(
        nomination.app_id,
        known[nomination.app_id][0],
        tuple(DuelOver(app_id, known[app_id][0]) for app_id in nomination.over),
    )


async def list_duels(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> DuelsResult:
    """The pairs to ask about and the games to nominate for a shelf (spec §7.9).

    The shortlist is the declared favourites plus a few of the person's own history games;
    the pairs are every unanswered pair among them that is not blocked or two editions of one
    game. Nothing here is written.
    """
    declared = await load_declared(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    blocked = await _blocked(session, steam_id, expected_auth_generation)
    answers, known = await _duel_answers(session, steam_id, expected_auth_generation)
    evidence = await get_latest_profile_evidence(
        session, steam_id, datetime.now(UTC), expected_auth_generation=expected_auth_generation
    )
    pool: tuple[Guess, ...] = ()
    if evidence is not None:
        pool, _ = await _history_pool(
            session,
            steam_id,
            evidence,
            exclude=blocked,
            expected_auth_generation=expected_auth_generation,
        )
    askable = [favourite for favourite in declared if favourite.app_id not in blocked]
    names = {favourite.app_id: favourite.name for favourite in askable if favourite.name}
    names.update({guess.app_id: guess.name for guess in pool})
    pairs = pair_order(
        steam_id,
        shortlist(askable, pool),
        answered={(answer.low_app_id, answer.high_app_id) for answer in answers},
        blocked=blocked,
        edition_keys={app_id: edition_base_key(name) for app_id, name in names.items()},
    )
    return DuelsResult(
        tuple(DuelPair(low, high, names[low], names[high]) for low, high in pairs),
        tuple(
            _nomination_entry(nomination, known)
            for nomination in find_nominations(
                answers, {favourite.app_id for favourite in declared}, blocked
            )
        ),
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def search(session: AsyncSession, q: str) -> tuple[SearchHit, ...]:
    """Case-insensitive name match over non-withdrawn rows; exact name first, then shorter."""
    needle = q.strip()
    if len(needle) < SEARCH_MIN_LENGTH:
        raise ValueError("search needs at least two characters")
    rows = await session.execute(
        select(CatalogGame.app_id, CatalogGame.name, CatalogGame.cover_url)
        .where(
            CatalogGame.metadata_status != "withdrawn",
            CatalogGame.name.ilike(f"%{_escape_like(needle)}%", escape="\\"),
        )
        .order_by(
            case((func.lower(CatalogGame.name) == needle.lower(), 0), else_=1),
            func.length(CatalogGame.name),
            CatalogGame.app_id,
        )
        .limit(SEARCH_LIMIT)
    )
    return tuple(SearchHit(row.app_id, row.name, row.cover_url) for row in rows)
