"""Required SQL fixtures. No fallback connection, broad skip, create_all or drop_all.

Consumers may override db_migration_target or set HYPERION_TEST_MIGRATION_TARGET=0009
for a standalone baseline. Future D1 consumers default to head.
"""

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from hyperion.auth import models as _auth_models  # noqa: F401
from hyperion.db import Base
from hyperion.models import (  # noqa: F401 — register every existing model for cleanup
    CatalogGame,
    ExcludedGame,
    GameAchievementPct,
    OwnedGame,
    PlatformIdentity,
    PlayerSummary,
    PlayerUnlock,
    PlaytimeSnapshot,
    RecommendationFeedback,
)
from tests.db_guard import (
    TestDatabase,
    UnsafeTestDatabase,
    confirm_database_identity,
    parse_test_database,
    verify_compose_target,
)

BACKEND = Path(__file__).resolve().parents[1]
IDENTITY_SQL = text(
    "SELECT current_database(), current_setting('hyperion.test_run_id', true), "
    "current_setting('hyperion.test_project', true), "
    "current_setting('hyperion.test_sentinel', true)"
)


async def check_database(connection: AsyncConnection, target: TestDatabase) -> None:
    observed = (await connection.execute(IDENTITY_SQL)).one()
    confirm_database_identity(target, observed)


@asynccontextmanager
async def open_test_engine(env: Mapping[str, str]) -> AsyncIterator[AsyncEngine]:
    target = parse_test_database(env)
    verify_compose_target(target)
    engine = create_async_engine(target.url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await check_database(connection, target)
        yield engine
    finally:
        await engine.dispose()


async def migrate_test_database(engine: AsyncEngine, target: TestDatabase, revision: str) -> None:
    if revision not in {"0009", "head"}:
        raise UnsafeTestDatabase("Test migration target must be 0009 or head")
    async with engine.connect() as connection:
        await check_database(connection, target)
    # Existing Alembic env remains authoritative; every subprocess receives the same DSN.
    env = dict(os.environ, DATABASE_URL=target.url)
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        "upgrade",
        revision,
        cwd=BACKEND,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode:
        # Migration errors must fail setup. Redact DSN credentials from diagnostics.
        from sqlalchemy.engine import make_url

        password = make_url(target.url).password or ""
        details = (stdout + stderr).decode(errors="replace").replace(target.url, "<test-dsn>")
        if password:
            details = details.replace(password, "<redacted>")
        raise RuntimeError(f"Disposable test migration failed ({process.returncode}): {details}")
    async with engine.connect() as connection:
        await check_database(connection, target)
        actual = await connection.scalar(text("SELECT version_num FROM alembic_version"))
        if revision == "0009" and actual != revision:
            raise UnsafeTestDatabase("Baseline requires a fresh database at exactly schema 0009")


async def truncate_test_tables(engine: AsyncEngine, target: TestDatabase) -> None:
    async with engine.begin() as connection:
        await check_database(connection, target)
        # Quote registered identifiers, never accept an interpolated caller table name.
        preparer = connection.dialect.identifier_preparer
        tables = ", ".join(preparer.format_table(table) for table in Base.metadata.sorted_tables)
        await connection.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session")
def db_migration_target() -> str:
    return os.environ.get("HYPERION_TEST_MIGRATION_TARGET", "head")


@pytest.fixture(scope="session")
async def db_engine(db_migration_target: str) -> AsyncIterator[AsyncEngine]:
    target = parse_test_database(os.environ)
    async with open_test_engine(os.environ) as engine:
        await migrate_test_database(engine, target, db_migration_target)
        await truncate_test_tables(engine, target)
        try:
            yield engine
        finally:
            await truncate_test_tables(engine, target)


@pytest.fixture
async def db_factory(db_engine: AsyncEngine) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # Multi-session/concurrency consumers can commit normally; clean only this run's tables.
    target = parse_test_database(os.environ)
    await truncate_test_tables(db_engine, target)
    try:
        yield async_sessionmaker(db_engine, expire_on_commit=False)
    finally:
        await truncate_test_tables(db_engine, target)


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    target = parse_test_database(os.environ)
    async with db_engine.connect() as connection:
        await check_database(connection, target)
        await connection.rollback()  # finish the identity SELECT's implicit transaction
        transaction = await connection.begin()
        try:
            async with AsyncSession(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session
        finally:
            await transaction.rollback()
