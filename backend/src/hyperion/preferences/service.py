"""Account-fenced corrections; the caller owns the surrounding transaction.

Lock the authoritative user first, through commit, so erase/recreation cannot
race a successful correction. Conditional SQL still protects revision CAS and
insert-on-conflict protects revision zero, including writers outside this service.
"""

from dataclasses import asdict
from typing import cast
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import Insert, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.dml import Update

from hyperion.auth.models import User
from hyperion.decision.facets import ALL_FACETS
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.models.user_preference import UserPreference
from hyperion.preferences.contracts import (
    AvailableMinutes,
    Enjoyment,
    GameStatus,
    PreferencesOut,
    UserGameState,
)
from hyperion.preferences.schemas import GameStateReplace, PreferencesReplace, UnknownFacet


class RevisionConflict(Exception):
    def __init__(self, current_revision: int):
        self.current_revision = current_revision
        super().__init__("Reload current state and reapply your edit.")


class UnknownCatalogGame(ValueError):
    pass


class AccountContextChanged(Exception):
    pass


async def _account(
    session: AsyncSession, steam_id: int, generation: UUID, *, write: bool = False
) -> None:
    current = await session.scalar(
        select(User.auth_generation)
        .where(User.steam_id == steam_id, User.auth_generation == generation)
        .with_for_update(read=not write)
    )
    if current is None:
        raise AccountContextChanged()
    from hyperion.privacy.journal import check_generation

    await check_generation(generation)


async def _preference_row(
    session: AsyncSession, steam_id: int, generation: UUID
) -> UserPreference | None:
    return cast(
        UserPreference | None,
        await session.scalar(
            select(UserPreference)
            .where(
                UserPreference.steam_id == steam_id, UserPreference.auth_generation == generation
            )
            .execution_options(populate_existing=True)
        ),
    )


def _preferences(row: UserPreference | None) -> PreferencesOut:
    if row is None:
        return PreferencesOut()
    return PreferencesOut(
        row.revision,
        row.declared_input_revision,
        row.facet_weights,
        row.timezone,
        cast(AvailableMinutes | None, row.typical_available_minutes),
    )


async def get_preferences(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> PreferencesOut:
    await _account(session, steam_id, expected_auth_generation)
    return _preferences(await _preference_row(session, steam_id, expected_auth_generation))


async def replace_preferences(
    session: AsyncSession,
    steam_id: int,
    expected_revision: int,
    facet_weights: dict[str, float],
    *,
    timezone: str | None = None,
    typical_available_minutes: AvailableMinutes | None = None,
    expected_auth_generation: UUID,
) -> PreferencesOut:
    if set(facet_weights) - set(ALL_FACETS):
        raise UnknownFacet("Unknown facet")
    body = PreferencesReplace(
        expected_revision=expected_revision,
        facet_weights=facet_weights,
        timezone=timezone,
        typical_available_minutes=typical_available_minutes,
    )
    await _account(session, steam_id, expected_auth_generation, write=True)
    current = _preferences(await _preference_row(session, steam_id, expected_auth_generation))
    if current.revision != expected_revision:
        raise RevisionConflict(current.revision)
    values: dict[str, object] = dict(
        facet_weights=body.facet_weights,
        timezone=body.timezone,
        typical_available_minutes=body.typical_available_minutes,
    )
    declarations_changed = (current.timezone, current.typical_available_minutes) != (
        body.timezone,
        body.typical_available_minutes,
    )
    if dict(current.facet_weights) == body.facet_weights and not declarations_changed:
        return current
    values.update(
        revision=current.revision + 1,
        declared_input_revision=current.declared_input_revision + int(declarations_changed),
        updated_at=func.now(),
    )
    stmt: Insert | Update
    if expected_revision == 0:
        stmt = (
            insert(UserPreference)
            .values(steam_id=steam_id, auth_generation=expected_auth_generation, **values)
            .on_conflict_do_nothing(index_elements=[UserPreference.steam_id])
        )
    else:
        stmt = (
            update(UserPreference)
            .where(
                UserPreference.steam_id == steam_id,
                UserPreference.auth_generation == expected_auth_generation,
                UserPreference.revision == expected_revision,
            )
            .values(**values)
        )
    row = await session.scalar(
        stmt.returning(UserPreference).execution_options(populate_existing=True)
    )
    if row is None:
        raise RevisionConflict(
            _preferences(
                await _preference_row(session, steam_id, expected_auth_generation)
            ).revision
        )
    return _preferences(row)


async def _catalog(session: AsyncSession, app_id: int) -> None:
    if (
        not -(2**31 - 1) <= app_id <= 2**31 - 1
        or app_id == 0
        or await session.scalar(select(CatalogGame.app_id).where(CatalogGame.app_id == app_id))
        is None
    ):
        raise UnknownCatalogGame(app_id)


async def _state_row(
    session: AsyncSession, steam_id: int, app_id: int, generation: UUID
) -> UserGameStateRow | None:
    return cast(
        UserGameStateRow | None,
        await session.scalar(
            select(UserGameStateRow)
            .where(
                UserGameStateRow.steam_id == steam_id,
                UserGameStateRow.app_id == app_id,
                UserGameStateRow.auth_generation == generation,
            )
            .execution_options(populate_existing=True)
        ),
    )


def _state(app_id: int, row: UserGameStateRow | None) -> UserGameState:
    if row is None:
        return UserGameState(app_id)
    return UserGameState(
        app_id,
        row.revision,
        cast(GameStatus, row.status),
        row.excluded,
        cast(Enjoyment | None, row.enjoyment),
        row.platform,
        row.note,
    )


async def get_game_state(
    session: AsyncSession, steam_id: int, app_id: int, *, expected_auth_generation: UUID
) -> UserGameState:
    await _account(session, steam_id, expected_auth_generation)
    await _catalog(session, app_id)
    return _state(app_id, await _state_row(session, steam_id, app_id, expected_auth_generation))


async def list_game_states(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> dict[int, UserGameState]:
    await _account(session, steam_id, expected_auth_generation)
    rows = await session.scalars(
        select(UserGameStateRow)
        .where(
            UserGameStateRow.steam_id == steam_id,
            UserGameStateRow.auth_generation == expected_auth_generation,
        )
        .order_by(UserGameStateRow.app_id)
    )
    return {row.app_id: _state(row.app_id, row) for row in rows}


async def replace_game_state(
    session: AsyncSession,
    steam_id: int,
    app_id: int,
    expected_revision: int,
    state: UserGameState,
    *,
    expected_auth_generation: UUID,
) -> UserGameState:
    raw = asdict(state)
    if raw.pop("source") != "user_report" or raw.pop("app_id") != app_id:
        raise ValueError("State must be this game's user report")
    raw.pop("revision")
    body = GameStateReplace(expected_revision=expected_revision, **raw)
    await _account(session, steam_id, expected_auth_generation, write=True)
    await _catalog(session, app_id)
    current = _state(app_id, await _state_row(session, steam_id, app_id, expected_auth_generation))
    if current.revision != expected_revision:
        raise RevisionConflict(current.revision)
    values = body.model_dump(exclude={"expected_revision"})
    if all(getattr(current, key) == value for key, value in values.items()):
        return current
    values.update(revision=current.revision + 1, updated_at=func.now())
    stmt: Insert | Update
    if expected_revision == 0:
        stmt = (
            insert(UserGameStateRow)
            .values(
                steam_id=steam_id, auth_generation=expected_auth_generation, app_id=app_id, **values
            )
            .on_conflict_do_nothing(
                index_elements=[UserGameStateRow.steam_id, UserGameStateRow.app_id]
            )
        )
    else:
        stmt = (
            update(UserGameStateRow)
            .where(
                UserGameStateRow.steam_id == steam_id,
                UserGameStateRow.auth_generation == expected_auth_generation,
                UserGameStateRow.app_id == app_id,
                UserGameStateRow.revision == expected_revision,
            )
            .values(**values)
        )
    row = await session.scalar(
        stmt.returning(UserGameStateRow).execution_options(populate_existing=True)
    )
    if row is None:
        raise RevisionConflict(
            _state(
                app_id, await _state_row(session, steam_id, app_id, expected_auth_generation)
            ).revision
        )
    # One increment for a changed state, atomic with that state in caller's transaction.
    versions = insert(UserDataVersion).values(
        steam_id=steam_id, auth_generation=expected_auth_generation, state_revision=1
    )
    await session.execute(
        versions.on_conflict_do_update(
            index_elements=[UserDataVersion.steam_id],
            set_={"state_revision": UserDataVersion.state_revision + 1},
            where=UserDataVersion.auth_generation == expected_auth_generation,
        )
    )
    return _state(app_id, row)


async def set_exclusion(
    session: AsyncSession,
    steam_id: int,
    app_id: int,
    *,
    excluded: bool,
    expected_auth_generation: UUID,
    platform: str | None = None,
    note: str | None = None,
) -> UserGameState:
    """Serialize legacy edits too; removal preserves all non-exclusion testimony."""
    from dataclasses import replace

    await _account(session, steam_id, expected_auth_generation, write=True)
    if excluded:
        await _catalog(session, app_id)
    elif app_id == 0 or not -(2**31 - 1) <= app_id <= 2**31 - 1:
        return UserGameState(app_id)
    row = await _state_row(session, steam_id, app_id, expected_auth_generation)
    current = _state(app_id, row)
    if not excluded and (row is None or not row.excluded):
        return current
    state = (
        replace(current, excluded=True, platform=platform, note=note)
        if excluded
        else replace(current, excluded=False)
    )
    return await replace_game_state(
        session,
        steam_id,
        app_id,
        current.revision,
        state,
        expected_auth_generation=expected_auth_generation,
    )
