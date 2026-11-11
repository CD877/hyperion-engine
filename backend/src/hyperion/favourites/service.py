"""Declared favourites: declare, remove, pass, list, search and guess (spec §7.3-§7.5).

Every write takes the account lock first, so the top-five count and a shelf replace run
inside it. ``state_revision`` moves only when a ``user_favourites`` row is inserted or
deleted; passes never move it. The consequence copy is built in ``consequence.py``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog import encoder
from hyperion.catalog.store import catalog_feature_from_game
from hyperion.data_versions import AccountChanged, bump_state_revision, lock_account
from hyperion.favourites.anchor import FavouriteProperty
from hyperion.favourites.consequence import (
    NOT_SHAPING,
    Consequence,
    build_consequence,
    shaping,
)
from hyperion.favourites.contracts import (
    PROMPT_KEYS,
    TOP_FIVE,
    TOP_FIVE_LIMIT,
    DeclaredFavourite,
)
from hyperion.favourites.guess import Guess, GuessBasis, guess_pool
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.favourite import UserFavouritePassRow, UserFavouriteRow
from hyperion.preferences.service import (
    AccountContextChanged,
    UnknownCatalogGame,
    list_game_states,
)
from hyperion.profile.service import get_latest_profile_evidence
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
    # False when no profile snapshot exists yet, so the person sees the empty-history copy.
    has_history: bool


@dataclass(frozen=True)
class SearchHit:
    app_id: int
    name: str
    cover_url: str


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
    entries: list[FavouriteEntry] = []
    for favourite in declared:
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
    top_five = {d.app_id for d in declared if TOP_FIVE in d.prompt_keys}
    open_slots = TOP_FIVE_LIMIT - len(top_five)
    if open_slots <= 0:
        return GuessResult((), True)
    passed = set(
        await session.scalars(
            select(UserFavouritePassRow.app_id).where(
                UserFavouritePassRow.steam_id == steam_id,
                UserFavouritePassRow.auth_generation == expected_auth_generation,
            )
        )
    )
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
    pool: tuple[Guess, ...] = guess_pool(refs, states, eligible=eligible, exclude=top_five | passed)
    return GuessResult(
        tuple(
            GuessEntry(g.app_id, g.name, catalog[g.app_id].cover_url, g.hours_total, g.basis)
            for g in pool[:open_slots]
        ),
        True,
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
