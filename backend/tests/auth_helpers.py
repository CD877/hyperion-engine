"""Real generation checks with isolated SQL and in-memory Redis."""

from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.auth.models import User


@pytest.fixture
async def account_generations(db_factory: async_sessionmaker[AsyncSession]) -> dict[int, UUID]:
    async with db_factory() as db, db.begin():
        users = [User(steam_id=101), User(steam_id=202)]
        db.add_all(users)
        await db.flush()
        return {user.steam_id: user.auth_generation for user in users}


@pytest.fixture
async def account_sessions(db_factory, account_generations, monkeypatch):
    from hyperion import db
    from hyperion.auth import routes, session

    monkeypatch.setattr(db, "get_sessionmaker", lambda: db_factory)
    monkeypatch.setattr(routes, "get_sessionmaker", lambda: db_factory)
    monkeypatch.setattr(session, "get_sessionmaker", lambda: db_factory, raising=False)
    return account_generations


async def issue_session(steam_id: int):
    """Explicit test setup: persist an account then issue a real generation-bound session."""
    from hyperion.auth import session
    from hyperion.auth.routes import _upsert_user

    async with session.get_sessionmaker()() as db, db.begin():
        generation = await _upsert_user(db, steam_id)
    return await session.create_session(steam_id, auth_generation=generation)
