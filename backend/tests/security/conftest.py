"""Security-scoped fixtures. Reuses the fakeredis monkey-patch pattern
from tests/auth/conftest so `hyperion.redis_client.get_redis` returns a
FakeRedis for the duration of each test."""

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
