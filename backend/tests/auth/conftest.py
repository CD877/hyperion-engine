"""Auth-scoped test fixtures.

All Redis calls inside `hyperion.auth.*` route through
`hyperion.redis_client.get_redis`. The autouse `fake_redis` fixture
swaps that out for a `fakeredis.aioredis.FakeRedis` so tests run
without a real Redis dependency.
"""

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
