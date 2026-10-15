"""Unit tests for `hyperion.auth.session` — SECURITY.md §4.8 coverage:
fixation, idle expiry, absolute expiry, logout.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from fakeredis.aioredis import FakeRedis

from hyperion.auth import session
from hyperion.config import get_settings
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")

# --- create_session -------------------------------------------------------


async def test_create_session_returns_expected_cookie_attrs() -> None:
    attrs = await issue_session(steam_id=76561198000000000)
    s = get_settings()
    assert attrs["key"] == s.session_cookie_name
    assert attrs["httponly"] is True
    assert attrs["samesite"] == "lax"
    assert attrs["secure"] == s.session_cookie_secure
    assert attrs["path"] == "/"
    assert attrs["max_age"] == s.session_ttl_seconds
    assert isinstance(attrs["value"], str) and len(attrs["value"]) >= 32


async def test_create_session_writes_redis_payload(fake_redis: FakeRedis) -> None:
    attrs = await issue_session(steam_id=12345)
    raw = await fake_redis.get(f"session:{attrs['value']}")
    assert raw is not None
    payload = json.loads(raw)
    assert payload["steam_id"] == 12345
    # created_at is an ISO-8601 string.
    datetime.fromisoformat(payload["created_at"])


# --- Session fixation (SECURITY.md §4.8 gate item a) ----------------------


async def test_fixation_create_session_uses_fresh_id_each_call() -> None:
    """A fresh random session_id on every create_session means any
    pre-existing cookie the attacker planted is overwritten — fixation
    mitigation by construction."""
    a = await issue_session(steam_id=11)
    b = await issue_session(steam_id=11)
    assert a["value"] != b["value"]


# --- Idle expiry (SECURITY.md §4.8 gate item b) ---------------------------


async def test_refresh_session_returns_none_when_key_absent(fake_redis: FakeRedis) -> None:
    """TTL elapsed → Redis returns None → refresh_session returns None.
    We simulate the elapsed TTL by deleting the key, which is what
    Redis does on expiry."""
    attrs = await issue_session(steam_id=1)
    await fake_redis.delete(f"session:{attrs['value']}")
    assert await session.refresh_session(attrs["value"]) is None


async def test_refresh_session_refreshes_ttl(fake_redis: FakeRedis) -> None:
    """Every successful refresh resets the idle timer."""
    attrs = await issue_session(steam_id=1)
    # Artificially shorten TTL to observe the refresh.
    await fake_redis.expire(f"session:{attrs['value']}", 10)
    ttl_before = await fake_redis.ttl(f"session:{attrs['value']}")
    assert ttl_before <= 10
    await session.refresh_session(attrs["value"])
    ttl_after = await fake_redis.ttl(f"session:{attrs['value']}")
    assert ttl_after > ttl_before


# --- Absolute expiry (SECURITY.md §4.8 gate item c) -----------------------


async def test_refresh_session_rejects_over_absolute_cap(fake_redis: FakeRedis) -> None:
    """A 91-day-old session is rejected even if idle TTL is fresh."""
    s = get_settings()
    session_id = "fake-id-over-cap"
    old_created_at = datetime.now(UTC) - timedelta(seconds=s.session_absolute_ttl_seconds + 60)
    await fake_redis.set(
        f"session:{session_id}",
        json.dumps(
            {
                "steam_id": 42,
                "auth_generation": "11111111-1111-4111-8111-111111111111",
                "created_at": old_created_at.isoformat(),
            }
        ),
        ex=s.session_ttl_seconds,
    )
    result = await session.refresh_session(session_id)
    assert result is None
    # Over-cap session is destroyed in-flight.
    assert await fake_redis.get(f"session:{session_id}") is None


async def test_refresh_session_accepts_fresh_session() -> None:
    attrs = await issue_session(steam_id=123)
    current = await session.refresh_session(attrs["value"])
    assert current is not None
    assert current.steam_id == 123
    assert current.session_id == attrs["value"]


# --- Payload integrity ---------------------------------------------------


async def test_refresh_session_rejects_malformed_payload(fake_redis: FakeRedis) -> None:
    await fake_redis.set("session:garbage-id", "not json", ex=60)
    assert await session.refresh_session("garbage-id") is None


async def test_refresh_session_rejects_missing_fields(fake_redis: FakeRedis) -> None:
    await fake_redis.set("session:missing-fields", json.dumps({"foo": "bar"}), ex=60)
    assert await session.refresh_session("missing-fields") is None


# --- Logout (SECURITY.md §4.8 gate item d) --------------------------------


async def test_destroy_session_removes_redis_record_and_refresh_returns_none(
    fake_redis: FakeRedis,
) -> None:
    attrs = await issue_session(steam_id=99)
    await session.destroy_session(attrs["value"])
    assert await fake_redis.get(f"session:{attrs['value']}") is None
    assert await session.refresh_session(attrs["value"]) is None
