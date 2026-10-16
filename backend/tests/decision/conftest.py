"""Fake Redis and real isolated SQL for legacy feedback route regressions."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fakeredis.aioredis import FakeRedis
from httpx import ASGITransport, AsyncClient

from hyperion import redis_client
from hyperion.db import get_session
from hyperion.main import create_app


@pytest.fixture(autouse=True)
async def fake_redis(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[FakeRedis]:
    fake: FakeRedis = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda: fake)
    yield fake
    await fake.aclose()


@pytest.fixture
async def api_client(db_factory) -> AsyncIterator[AsyncClient]:
    app = create_app()
    async with db_factory() as session:
        added_rows: list[object] = []
        original_add = session.add

        def record_add(row: object) -> None:
            added_rows.append(row)
            original_add(row)

        session.add = record_add
        session.added_rows = added_rows

        async def real_session():
            yield session

        app.dependency_overrides[get_session] = real_session
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            c.mock_session = session  # Historical test attribute; actual SQL session.
            yield c
