"""Favourites tests need session, rate-limit and journal state without a real Redis."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fakeredis.aioredis import FakeRedis

from hyperion import redis_client


@pytest.fixture(autouse=True)
async def fake_redis(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[FakeRedis]:
    fake: FakeRedis = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda: fake)
    yield fake
    await fake.aclose()
