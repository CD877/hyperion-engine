import json
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete

from hyperion.auth import session
from hyperion.auth.models import User

pytestmark = pytest.mark.usefixtures("account_sessions", "fake_redis")


async def test_old_generation_session_fails_after_same_steam_recreation(
    db_factory, account_generations, client
):
    attrs = await session.create_session(101, auth_generation=account_generations[101])
    async with db_factory() as db, db.begin():
        await db.execute(delete(User).where(User.steam_id == 101))
        replacement = User(steam_id=101)
        db.add(replacement)
        await db.flush()
        assert replacement.auth_generation != account_generations[101]
        new_generation = replacement.auth_generation
    client.cookies.set(attrs["key"], attrs["value"])
    assert (await client.get("/me")).status_code == 401
    fresh = await session.create_session(101, auth_generation=new_generation)
    client.cookies.set(fresh["key"], fresh["value"])
    response = await client.get("/me")
    assert response.status_code == 200
    assert response.json() == {"steam_id": "101", "account_incarnation": str(new_generation)}


async def test_generationless_session_fails_closed(fake_redis):
    await fake_redis.set(
        "session:legacy", json.dumps({"steam_id": 101, "created_at": datetime.now(UTC).isoformat()})
    )
    assert await session.refresh_session("legacy") is None


async def test_current_session_captures_generation_and_uses_string_safe_wire_identity(
    db_factory, client
):
    async with db_factory() as db, db.begin():
        user = User(steam_id=76561198000001001)
        db.add(user)
        await db.flush()
        generation = user.auth_generation
    attrs = await session.create_session(76561198000001001, auth_generation=generation)
    current = await session.refresh_session(attrs["value"])
    assert current.auth_generation == generation
    client.cookies.set(attrs["key"], attrs["value"])
    assert (await client.get("/me")).json()["steam_id"] == "76561198000001001"


@pytest.mark.parametrize("created_at", ["2026-01-01T00:00:00", "not-a-time"])
async def test_malformed_timestamp_fails_closed(fake_redis, account_generations, created_at):
    await fake_redis.set(
        "session:bad",
        json.dumps(
            {
                "steam_id": 101,
                "auth_generation": str(account_generations[101]),
                "created_at": created_at,
            }
        ),
    )
    assert await session.refresh_session("bad") is None


@pytest.mark.parametrize("generation", [123, [], {}, False])
async def test_malformed_generation_fails_closed(fake_redis, generation):
    await fake_redis.set(
        "session:bad-generation",
        json.dumps(
            {
                "steam_id": 101,
                "auth_generation": generation,
                "created_at": datetime.now(UTC).isoformat(),
            }
        ),
    )
    assert await session.refresh_session("bad-generation") is None
