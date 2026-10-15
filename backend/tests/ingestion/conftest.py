"""Ingestion uses the suite's strict disposable SQL fixtures.

Provision scripts/test-data-up.sh and source its generated env first.
SQL setup failures are errors; pure ingestion tests do not request SQL fixtures.
"""

from collections.abc import AsyncIterator

import pytest
from fakeredis.aioredis import FakeRedis

from hyperion import redis_client


@pytest.fixture(autouse=True)
async def isolated_provider_budget(monkeypatch) -> AsyncIterator[FakeRedis]:
    # Function-scoped loops must not reuse the production module Redis connection.
    # Mock HTTP tests still exercise shared admission against a fresh local store.
    fake = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda: fake)
    try:
        yield fake
    finally:
        await fake.aclose()
