"""Test fixtures for the decision module.

Two pieces:
  1. Autouse FakeRedis monkey-patch — mirrors `tests/security/conftest.py`
     so session.create_session + the rate-limiter both have a working Redis.
  2. `api_client` — FastAPI test client with `get_session` overridden by a
     mock async session that simulates `add()` + `refresh()` (populating
     `row.id` and `row.created_at` the way real Postgres would). Tests
     inspect `api_client.mock_session.added_rows` to verify what the
     feedback route handed to the ORM.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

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
async def api_client() -> AsyncIterator[AsyncClient]:
    app = create_app()

    added_rows: list[object] = []
    id_counter = {"next": 0}

    def _add(row: object) -> None:
        added_rows.append(row)

    async def _refresh(row: object) -> None:
        # Postgres autoincrement + server-default timestamp simulation.
        if getattr(row, "id", None) is None:
            id_counter["next"] += 1
            object.__setattr__(row, "id", id_counter["next"])
        if getattr(row, "created_at", None) is None:
            object.__setattr__(row, "created_at", datetime.now(UTC))

    mock_session = MagicMock()
    mock_session.add = _add
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock(side_effect=_refresh)
    mock_session.added_rows = added_rows  # type: ignore[attr-defined]

    async def _fake_get_session():
        yield mock_session

    app.dependency_overrides[get_session] = _fake_get_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        # Stash the mock session on the client so tests can inspect what
        # the feedback route handed to the ORM.
        c.mock_session = mock_session  # type: ignore[attr-defined]
        yield c
