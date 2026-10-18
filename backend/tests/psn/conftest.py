import pytest
from fakeredis.aioredis import FakeRedis

from hyperion import redis_client


@pytest.fixture
async def fake_redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda: fake)
    yield fake
    await fake.aclose()
