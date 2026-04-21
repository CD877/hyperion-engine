"""Integration test fixtures for the ingestion module.

Requires a running Postgres instance. Set TEST_DATABASE_URL to override
the default (postgresql+asyncpg://hyperion:hyperion@localhost:5432/hyperion_test).

Tests in this file are skipped when Postgres is unreachable.
"""

import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from hyperion.db import Base
from hyperion.models import (  # noqa: F401 — register tables
    OwnedGame,
    PlayerSummary,
    PlaytimeSnapshot,
)

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://hyperion:hyperion@localhost:5432/hyperion_test",
)


@pytest.fixture(scope="session")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, pool_pre_ping=True)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield engine
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    except Exception:
        pytest.skip("Postgres not available — skipping integration tests")
    finally:
        await engine.dispose()


@pytest.fixture
async def db_session(db_engine) -> AsyncIterator[AsyncSession]:
    maker = async_sessionmaker(db_engine, expire_on_commit=False)
    async with maker() as session:
        yield session
        await session.rollback()  # isolate each test
