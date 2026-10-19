"""Per-user daily entitlement counter tests."""

from __future__ import annotations

import pytest
from fakeredis.aioredis import FakeRedis

from hyperion.entitlements import quota


async def test_first_three_calls_return_counts() -> None:
    assert await quota.consume_refresh(steam_id=1, limit=3) == 1
    assert await quota.consume_refresh(steam_id=1, limit=3) == 2
    assert await quota.consume_refresh(steam_id=1, limit=3) == 3


async def test_fourth_call_raises_quota_exceeded() -> None:
    for _ in range(3):
        await quota.consume_refresh(steam_id=2, limit=3)
    with pytest.raises(quota.QuotaExceeded) as exc:
        await quota.consume_refresh(steam_id=2, limit=3)
    assert exc.value.status_code == 429
    assert "Retry-After" in exc.value.headers


async def test_different_users_have_independent_counters() -> None:
    for _ in range(3):
        await quota.consume_refresh(steam_id=10, limit=3)
    # user 10 is at the cap; user 11 is unaffected.
    assert await quota.consume_refresh(steam_id=11, limit=3) == 1


async def test_ttl_set_on_first_hit_of_day(fake_redis: FakeRedis) -> None:
    await quota.consume_refresh(steam_id=20, limit=3)
    key = quota._day_key_for(20)
    ttl = await fake_redis.ttl(key)
    # 48h window — tolerate latency.
    assert 0 < ttl <= 60 * 60 * 48


async def test_default_limit_comes_from_settings() -> None:
    from hyperion.config import get_settings

    s = get_settings()
    for _ in range(s.free_tier_refresh_limit_per_day):
        await quota.consume_refresh(steam_id=30)
    with pytest.raises(quota.QuotaExceeded):
        await quota.consume_refresh(steam_id=30)


async def test_testing_override_allows_more_refreshes_without_erasing_counts(monkeypatch):
    from hyperion.config import get_settings

    monkeypatch.setenv("TESTING_UNLIMITED_REFRESHES", "true")
    get_settings.cache_clear()
    try:
        for expected in range(1, 6):
            assert await quota.consume_refresh(steam_id=40) == expected
        monkeypatch.setenv("TESTING_UNLIMITED_REFRESHES", "false")
        get_settings.cache_clear()
        with pytest.raises(quota.QuotaExceeded):
            await quota.consume_refresh(steam_id=40)
    finally:
        get_settings.cache_clear()
