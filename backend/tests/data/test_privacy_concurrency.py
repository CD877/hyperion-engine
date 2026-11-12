"""Deterministic real PostgreSQL barriers at export snapshot acquisition."""

import json
from datetime import UTC, datetime

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.auth.session import create_session
from hyperion.data_versions import record_app_activity
from hyperion.privacy import service


def barrier_factory(db_factory, after_admission):
    """Observe actual admission; never replace a query, its result, or SQL errors."""
    snapshots, errors = [], []

    class BarrierSession(AsyncSession):
        async def scalar(self, statement, *args, **kwargs):
            try:
                result = await super().scalar(statement, *args, **kwargs)
            except DBAPIError as exc:
                errors.append(getattr(exc.orig, "sqlstate", None))
                raise
            if "pg_try_advisory_xact_lock" in str(statement) and result:
                snapshots.append(await super().scalar(text("SELECT txid_current_snapshot()::text")))
                await after_admission(len(snapshots))
            return result

    return (
        async_sessionmaker(db_factory.kw["bind"], class_=BarrierSession, expire_on_commit=False),
        snapshots,
        errors,
    )


async def test_route_recovers_profile_commit_after_snapshot(
    db_factory, account_sessions, fake_redis, monkeypatch
):
    from hyperion.routes import me

    generation = account_sessions[101]
    cookie = await create_session(101, auth_generation=generation)
    async with db_factory() as writer:
        await record_app_activity(
            writer, 101, datetime(2030, 1, 2, tzinfo=UTC), expected_auth_generation=generation
        )
        await writer.flush()

        async def commit_activity(attempt):
            if attempt == 1:
                await writer.commit()

        factory, snapshots, errors = barrier_factory(db_factory, commit_activity)
        monkeypatch.setattr(me, "get_sessionmaker", lambda: factory)
        app = FastAPI()
        app.include_router(me.router)
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            client.cookies.set(cookie["key"], cookie["value"])
            response = await client.get(
                "/me/export", headers={"X-Account-Incarnation": str(generation)}
            )
        assert response.status_code == 200, (response.text, errors)
        data = response.json()
        assert data["steam_id"] == "101"
        # Three header fields and all 41 owner sections (PSN source identities, Xbox, GOG and
        # the four favourites tables included).
        assert len(data) == 44
        assert data["users"][0]["auth_generation"] == str(generation)
        assert data["users"][0]["last_active_at"].startswith("2030-01-02")
        assert errors == ["40001"]
        assert len(snapshots) == 2 and snapshots[0] != snapshots[1]


async def test_retried_snapshot_stays_consistent(db_factory, account_generations):
    generation = account_generations[101]
    async with db_factory.begin() as writer:
        await writer.execute(
            text("INSERT INTO excluded_games(steam_id,app_id,notes) VALUES(101,730,'before')")
        )

    async def update_activity(attempt):
        if attempt == 1:
            async with db_factory.begin() as writer:
                await record_app_activity(
                    writer,
                    101,
                    datetime(2030, 1, 2, tzinfo=UTC),
                    expected_auth_generation=generation,
                )

    factory, snapshots, errors = barrier_factory(db_factory, update_activity)
    async with service.export_user_data(
        factory, 101, expected_auth_generation=generation
    ) as stream:
        async with db_factory.begin() as writer:
            await writer.execute(text("UPDATE excluded_games SET notes='after' WHERE steam_id=101"))
        chunks = [chunk async for chunk in stream]
    data = json.loads(b"".join(chunks))
    assert data["excluded_games"][0]["notes"] == "before"
    assert len(data) == 44 and max(map(len, chunks)) <= 16384
    assert errors == ["40001"] and len(snapshots) == 2


async def test_exhausted_conflicts_return_retryable_route_error(
    db_factory, account_sessions, fake_redis, monkeypatch
):
    from hyperion.routes import me

    generation = account_sessions[101]
    cookie = await create_session(101, auth_generation=generation)

    async def conflict(attempt):
        async with db_factory.begin() as writer:
            await record_app_activity(
                writer,
                101,
                datetime(2030, 1, attempt, tzinfo=UTC),
                expected_auth_generation=generation,
            )

    factory, snapshots, errors = barrier_factory(db_factory, conflict)
    monkeypatch.setattr(me, "get_sessionmaker", lambda: factory)
    app = FastAPI()
    app.include_router(me.router)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        client.cookies.set(cookie["key"], cookie["value"])
        response = await client.get(
            "/me/export", headers={"X-Account-Incarnation": str(generation)}
        )
        assert response.status_code == 503, (response.text, errors)
        assert response.json() == {"detail": {"code": "export_busy"}}
        assert response.headers["retry-after"] == "2"
        assert "content-disposition" not in response.headers
        assert errors == ["40001"] * 3
        assert len(set(snapshots)) == 3
        monkeypatch.setattr(me, "get_sessionmaker", lambda: db_factory)
        assert (
            await client.get("/me/export", headers={"X-Account-Incarnation": str(generation)})
        ).status_code == 200


async def test_retry_never_rebinds_after_real_erase_and_relogin(
    db_factory, account_sessions, fake_redis, monkeypatch
):
    from hyperion.auth.routes import _upsert_user
    from hyperion.routes import me

    generation = account_sessions[101]
    cookie = await create_session(101, auth_generation=generation)
    replacements = []

    async def erase_and_replace(attempt):
        if attempt == 1:
            await service.erase_user_data(
                db_factory, fake_redis, 101, expected_auth_generation=generation
            )
            async with db_factory.begin() as writer:
                replacements.append(await _upsert_user(writer, 101))
                await writer.execute(
                    text(
                        "INSERT INTO excluded_games(steam_id,app_id,notes) "
                        "VALUES(101,730,'replacement-private-data')"
                    )
                )

    factory, snapshots, errors = barrier_factory(db_factory, erase_and_replace)
    monkeypatch.setattr(me, "get_sessionmaker", lambda: factory)
    app = FastAPI()
    app.include_router(me.router)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        client.cookies.set(cookie["key"], cookie["value"])
        response = await client.get(
            "/me/export", headers={"X-Account-Incarnation": str(generation)}
        )
    assert response.status_code == 401, (response.text, errors)
    assert response.json() == {"detail": {"code": "account_changed"}}
    assert "replacement-private-data" not in response.text
    assert replacements[0] != generation
    assert errors == ["40001"] and len(snapshots) == 2
    async with service.export_user_data(
        db_factory, 101, expected_auth_generation=replacements[0]
    ) as stream:
        data = json.loads(b"".join([chunk async for chunk in stream]))
    assert data["excluded_games"][0]["notes"] == "replacement-private-data"


async def test_retry_rechecks_durable_revocation(db_factory, account_generations):
    import pytest
    from fastapi import HTTPException

    from hyperion.privacy.journal import get_journal

    generation = account_generations[101]

    async def revoke(attempt):
        if attempt == 1:
            async with db_factory.begin() as writer:
                await record_app_activity(
                    writer,
                    101,
                    datetime(2030, 1, 2, tzinfo=UTC),
                    expected_auth_generation=generation,
                )
            get_journal().append(generation, datetime.now(UTC))

    factory, snapshots, errors = barrier_factory(db_factory, revoke)
    with pytest.raises(HTTPException) as exc:
        async with service.export_user_data(factory, 101, expected_auth_generation=generation):
            raise AssertionError("revoked account reached streaming")
    assert exc.value.status_code == 401
    assert errors == ["40001"] and len(snapshots) == 2


async def test_lock_contention_is_bounded_and_retryable(db_factory, account_generations):
    import asyncio

    import pytest
    from fastapi import HTTPException
    from sqlalchemy import select

    from hyperion.auth.models import User

    generation = account_generations[101]

    async def observe(attempt):
        pass

    factory, snapshots, errors = barrier_factory(db_factory, observe)
    async with db_factory.begin() as writer:
        await writer.scalar(select(User).where(User.steam_id == 101).with_for_update())
        # Real lock_timeout, no injected exception or timing sleep.
        async with asyncio.timeout(12):
            with pytest.raises(HTTPException) as exc:
                async with service.export_user_data(
                    factory, 101, expected_auth_generation=generation
                ):
                    raise AssertionError("blocked account reached streaming")
        assert exc.value.status_code == 503
        assert errors == ["55P03"] * 3 and len(snapshots) == 3
    async with service.export_user_data(
        db_factory, 101, expected_auth_generation=generation
    ) as stream:
        assert await anext(stream)


async def assert_locks_released(db_factory):
    from sqlalchemy import select

    from hyperion.auth.models import User

    async with db_factory.begin() as probe:
        assert await probe.scalar(
            text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": service.EXPORT_LOCK}
        )
        user = await probe.scalar(
            select(User).where(User.steam_id == 101).with_for_update(nowait=True)
        )
        assert user is not None


async def test_cancel_during_reacquisition_releases_resources(db_factory, account_generations):
    import asyncio

    import pytest

    generation = account_generations[101]
    reacquiring = asyncio.Event()
    blocked = asyncio.Event()

    async def block_retry(attempt):
        if attempt == 1:
            async with db_factory.begin() as writer:
                await record_app_activity(
                    writer,
                    101,
                    datetime(2030, 1, 2, tzinfo=UTC),
                    expected_auth_generation=generation,
                )
        else:
            reacquiring.set()
            await blocked.wait()

    factory, snapshots, errors = barrier_factory(db_factory, block_retry)

    async def export():
        async with service.export_user_data(factory, 101, expected_auth_generation=generation):
            raise AssertionError("cancelled acquisition reached stream")

    task = asyncio.create_task(export())
    try:
        async with asyncio.timeout(10):
            await reacquiring.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert errors == ["40001"] and len(snapshots) == 2
    await assert_locks_released(db_factory)


async def test_acquisition_deadline_returns_503_before_headers(
    db_factory, account_sessions, fake_redis, monkeypatch
):
    import asyncio

    from hyperion.routes import me

    generation = account_sessions[101]
    cookie = await create_session(101, auth_generation=generation)
    never = asyncio.Event()

    async def block_retry(attempt):
        if attempt == 1:
            async with db_factory.begin() as writer:
                await record_app_activity(
                    writer,
                    101,
                    datetime(2030, 1, 2, tzinfo=UTC),
                    expected_auth_generation=generation,
                )
        else:
            await never.wait()

    factory, snapshots, errors = barrier_factory(db_factory, block_retry)
    monkeypatch.setattr(service, "EXPORT_SECONDS", 1)
    monkeypatch.setattr(me, "get_sessionmaker", lambda: factory)
    app = FastAPI()
    app.include_router(me.router)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        client.cookies.set(cookie["key"], cookie["value"])
        response = await client.get(
            "/me/export", headers={"X-Account-Incarnation": str(generation)}
        )
    assert response.status_code == 503, response.text
    assert response.json() == {"detail": {"code": "export_busy"}}
    assert response.headers["retry-after"] == "2"
    assert "content-disposition" not in response.headers
    assert errors == ["40001"] and len(snapshots) == 2
    await assert_locks_released(db_factory)


async def test_serialization_failure_after_first_byte_is_never_retried(
    db_factory, account_generations, monkeypatch
):
    import pytest
    from sqlalchemy import select

    from hyperion.auth.models import User

    generation = account_generations[101]
    original_stream = service._stream

    async def conflict_during_stream(session, owner, auth_generation, now):
        stream = original_stream(session, owner, auth_generation, now)
        try:
            yield await anext(stream)
            async with db_factory.begin() as writer:
                await record_app_activity(
                    writer,
                    202,
                    datetime(2030, 1, 2, tzinfo=UTC),
                    expected_auth_generation=account_generations[202],
                )
            # Actual 40001 in the already-started RR stream, never simulated.
            await session.scalar(
                select(User).where(User.steam_id == 202).with_for_update(read=True)
            )
        finally:
            await stream.aclose()

    async def observe(attempt):
        pass

    factory, snapshots, errors = barrier_factory(db_factory, observe)
    monkeypatch.setattr(service, "_stream", conflict_during_stream)
    chunks = []
    with pytest.raises(DBAPIError) as exc:
        async with service.export_user_data(
            factory, 101, expected_auth_generation=generation
        ) as stream:
            async for chunk in stream:
                chunks.append(chunk)
    assert getattr(exc.value.orig, "sqlstate", None) == "40001"
    assert len(chunks) == 1 and b'"steam_id":"101"' in chunks[0]
    assert errors == ["40001"] and len(snapshots) == 1
    await assert_locks_released(db_factory)


async def test_unrelated_acquisition_sql_error_is_not_retried(db_factory, account_generations):
    import pytest

    admissions = []

    class BrokenAcquisition(AsyncSession):
        async def scalar(self, statement, *args, **kwargs):
            if getattr(statement, "_for_update_arg", None) is not None:
                # A real non-retryable PostgreSQL programming/data error at the
                # same acquisition boundary must retain its original failure.
                await self.execute(text("SELECT 1 / 0"))
            result = await super().scalar(statement, *args, **kwargs)
            if "pg_try_advisory_xact_lock" in str(statement):
                admissions.append(result)
            return result

    factory = async_sessionmaker(
        db_factory.kw["bind"], class_=BrokenAcquisition, expire_on_commit=False
    )
    with pytest.raises(DBAPIError) as exc:
        async with service.export_user_data(
            factory, 101, expected_auth_generation=account_generations[101]
        ):
            raise AssertionError("SQL error reached streaming")
    assert getattr(exc.value.orig, "sqlstate", None) == "22012"
    assert admissions == [True]
    await assert_locks_released(db_factory)
