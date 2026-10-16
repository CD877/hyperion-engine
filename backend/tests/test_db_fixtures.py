"""Disposable SQL smoke checks; run only with scripts/test-data-up.sh env."""

from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.db_fixtures import open_test_engine
from tests.db_guard import UnsafeTestDatabase


async def test_unsafe_target_rejected_before_engine_creation():
    with pytest.raises(UnsafeTestDatabase):
        async with open_test_engine({}):
            pytest.fail("unsafe target reached engine")


async def test_existing_migrations_applied(db_engine, db_migration_target):
    async with db_engine.connect() as connection:
        revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))
        assert revision == "0009" if db_migration_target == "0009" else revision is not None
        tables = set(
            await connection.scalars(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        )
    assert {
        "users",
        "owned_games",
        "catalog_games",
        "player_unlocks",
        "platform_identities",
        "recommendation_feedback",
        "excluded_games",
    } <= tables


async def test_committed_session_work_is_rolled_back(db_session):
    async with db_session.begin():
        await db_session.execute(
            text("INSERT INTO users (steam_id,auth_generation) VALUES (101,:generation)"),
            {"generation": uuid4()},
        )
    assert await db_session.scalar(text("SELECT count(*) FROM users")) == 1


async def test_next_session_has_no_previous_rows(db_session):
    assert await db_session.scalar(text("SELECT count(*) FROM users")) == 0


def test_missing_url_fails_fixture_setup_instead_of_skipping():
    import os
    import subprocess
    import sys

    child_env = dict(os.environ)
    child_env.pop("TEST_DATABASE_URL", None)
    # This deliberately unsafe fallback must never be used by the shared fixture.
    child_env["DATABASE_URL"] = "postgresql+asyncpg://hyperion:hyperion@localhost:5432/hyperion"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "pytest_asyncio.plugin",
            "tests/test_db_fixtures.py::test_existing_migrations_applied",
            "-q",
            "--tb=short",
        ],
        env=child_env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert "1 error" in result.stdout
    assert "skipped" not in result.stdout
    assert "UnsafeTestDatabase" in result.stdout


async def test_factory_uses_independent_transactions(db_factory):
    async with db_factory() as first, db_factory() as second:
        async with first.begin():
            first_pid = await first.scalar(text("SELECT pg_backend_pid()"))
            await first.execute(
                text("INSERT INTO users (steam_id,auth_generation) VALUES (202,:generation)"),
                {"generation": uuid4()},
            )
            second_pid = await second.scalar(text("SELECT pg_backend_pid()"))
            assert first_pid != second_pid
            assert await second.scalar(text("SELECT count(*) FROM users")) == 0
        assert await second.scalar(text("SELECT count(*) FROM users")) == 1


def test_backend_only_rejects_pytest_options_before_provisioning(monkeypatch):
    from tests import e2e_runner

    def unexpected_docker(*args, **kwargs):
        raise AssertionError("pytest option reached resource provisioning")

    monkeypatch.setattr(e2e_runner.sys, "argv", ["e2e_runner", "--backend-only", "-o"])
    monkeypatch.setattr(e2e_runner, "check_ports", lambda _ports: None)
    monkeypatch.setattr(e2e_runner.subprocess, "run", unexpected_docker)
    with pytest.raises(RuntimeError, match="explicit test files or node IDs"):
        e2e_runner.main()
