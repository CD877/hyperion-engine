"""Unit tests for the custom Redis rate limiter (D5 parity with D3's
hostile-fixture requirement on OpenID)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fakeredis.aioredis import FakeRedis
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from redis.exceptions import RedisError

from hyperion import redis_client
from hyperion.config import get_settings
from hyperion.security.ratelimit import _check_and_increment, rate_limit
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")

# --- Low-level _check_and_increment ---------------------------------------


async def test_incr_under_limit_passes() -> None:
    for _ in range(5):
        await _check_and_increment("ratelimit:test:alice", limit=10, window_s=60)
    # Nothing raised.


async def test_incr_at_limit_passes() -> None:
    for _ in range(10):
        await _check_and_increment("ratelimit:test:alice", limit=10, window_s=60)


async def test_incr_over_limit_raises_429() -> None:
    for _ in range(10):
        await _check_and_increment("ratelimit:test:alice", limit=10, window_s=60)
    with pytest.raises(HTTPException) as exc:
        await _check_and_increment("ratelimit:test:alice", limit=10, window_s=60)
    assert exc.value.status_code == 429
    assert "Retry-After" in exc.value.headers


async def test_sets_ttl_on_first_hit(fake_redis: FakeRedis) -> None:
    await _check_and_increment("ratelimit:test:bob", limit=10, window_s=60)
    ttl = await fake_redis.ttl("ratelimit:test:bob")
    # TTL is set; exact value can vary 58..60 depending on call latency.
    assert 0 < ttl <= 60


async def test_redis_error_fails_closed() -> None:
    """If Redis is unreachable, the limiter raises 503 — never silently
    allows the request through."""
    with patch.object(redis_client, "get_redis") as mock_get:
        mock_get.return_value = AsyncMock(incr=AsyncMock(side_effect=RedisError("redis down")))
        with pytest.raises(HTTPException) as exc:
            await _check_and_increment("ratelimit:test:carol", limit=10, window_s=60)
        assert exc.value.status_code == 503


# --- Per-identity isolation -----------------------------------------------


async def test_different_identities_have_independent_buckets() -> None:
    for _ in range(10):
        await _check_and_increment("ratelimit:test:alice", limit=10, window_s=60)
    # Alice is at the limit; Bob is unaffected.
    for _ in range(10):
        await _check_and_increment("ratelimit:test:bob", limit=10, window_s=60)


async def test_different_scopes_have_independent_buckets() -> None:
    for _ in range(10):
        await _check_and_increment("ratelimit:login:alice", limit=10, window_s=60)
    # Same identity, different scope — independent bucket.
    for _ in range(10):
        await _check_and_increment("ratelimit:recommend:alice", limit=10, window_s=60)


# --- Dep factory integration ---------------------------------------------


async def test_dep_uses_steam_id_when_authenticated(
    fake_redis: FakeRedis,
) -> None:
    app = FastAPI()
    from fastapi import Depends

    @app.get("/t", dependencies=[Depends(rate_limit("integ", 2, 60))])
    async def endpoint() -> dict:
        return {"ok": True}

    attrs = await issue_session(steam_id=42)
    settings = get_settings()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        c.cookies.set(settings.session_cookie_name, attrs["value"])
        r1 = await c.get("/t")
        r2 = await c.get("/t")
        r3 = await c.get("/t")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
    # Identity and incarnation both come from the server session.
    import json

    payload = json.loads(await fake_redis.get(f"session:{attrs['value']}"))
    assert await fake_redis.get(f"ratelimit:integ:42:{payload['auth_generation']}") is not None


@pytest.mark.parametrize(
    ("peer", "bucket"), [(("192.0.2.23", 123), "192.0.2.23"), (None, "unknown")]
)
async def test_dep_uses_ip_when_anonymous(fake_redis: FakeRedis, peer, bucket: str) -> None:
    app = FastAPI()
    from fastapi import Depends

    @app.get("/t", dependencies=[Depends(rate_limit("integ2", 1, 60))])
    async def endpoint() -> dict:
        return {"ok": True}

    async with AsyncClient(
        transport=ASGITransport(app=app, client=peer), base_url="http://test"
    ) as c:
        r1 = await c.get("/t")
        r2 = await c.get("/t")
    assert r1.status_code == 200
    assert r2.status_code == 429
    # Anonymous bucket is ip-prefixed.
    # Peer and absent-client fallback are explicit; HTTPX defaults are not assumed.
    assert await fake_redis.get(f"ratelimit:integ2:ip:{bucket}") is not None
