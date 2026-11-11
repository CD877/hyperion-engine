"""Transactional account/version helpers. Callers own commit boundaries."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.models import User
from hyperion.models.data_version import CatalogVersion, UserDataVersion


class AccountChanged(Exception):
    """Captured account lifetime no longer exists."""


async def lock_account(
    session: AsyncSession, steam_id: int, expected_auth_generation: UUID, *, read: bool = False
) -> User:
    user = await session.scalar(
        select(User)
        .where(User.steam_id == steam_id)
        .with_for_update(read=read)
        .execution_options(populate_existing=True)
    )
    if user is None or user.auth_generation != expected_auth_generation:
        raise AccountChanged("account_changed")
    from hyperion.privacy.journal import check_generation

    await check_generation(expected_auth_generation)
    return user


async def get_data_versions(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> UserDataVersion:
    await lock_account(session, steam_id, expected_auth_generation)
    await session.execute(
        insert(UserDataVersion)
        .values(steam_id=steam_id, auth_generation=expected_auth_generation)
        .on_conflict_do_nothing(index_elements=["steam_id"])
    )
    row = await session.get(UserDataVersion, steam_id, populate_existing=True)
    assert row is not None
    return row


async def bump_ingestion_revision(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> int:
    row = await get_data_versions(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    row.ingestion_revision += 1
    await session.flush()
    return row.ingestion_revision


async def bump_state_revision(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> int:
    """One increment for one real change to the account's declared state."""
    row = await get_data_versions(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    row.state_revision += 1
    await session.flush()
    return row.state_revision


async def get_catalog_version(session: AsyncSession, *, lock: bool = False) -> str:
    query = select(CatalogVersion.generation).where(CatalogVersion.id == 1)
    if lock:
        await session.execute(
            insert(CatalogVersion)
            .values(id=1, generation=1)
            .on_conflict_do_nothing(index_elements=["id"])
        )
        query = query.with_for_update()
    value = await session.scalar(query)
    return str(value or 1)


async def bump_catalog_version(session: AsyncSession) -> str:
    session.info["catalog_changed"] = True
    await session.execute(
        insert(CatalogVersion)
        .values(id=1, generation=1)
        .on_conflict_do_nothing(index_elements=["id"])
    )
    row = await session.scalar(
        select(CatalogVersion)
        .where(CatalogVersion.id == 1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert row is not None
    row.generation += 1
    await session.flush()
    return str(row.generation)


async def record_app_activity(
    session: AsyncSession, steam_id: int, now: datetime, *, expected_auth_generation: UUID
) -> None:
    user = await lock_account(session, steam_id, expected_auth_generation)
    if user.last_active_at is None or user.last_active_at < now:
        user.last_active_at = now
