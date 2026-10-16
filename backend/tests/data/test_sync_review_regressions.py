"""Focused independent-review regressions; no provider network."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from hyperion.auth.session import create_session
from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.ingestion.errors import SteamApiError
from hyperion.ingestion.parsers import parse_owned_games, parse_player_achievements
from hyperion.main import create_app
from hyperion.models.sync_job import SyncJob, SyncRequest
from hyperion.profile.builder import BUILDER_VERSION
from hyperion.profile.contracts import ProfileBuildResult
from hyperion.profile.models import PlayerProfile
from hyperion.profile.service import get_profile_snapshot
from hyperion.security.csrf import mint_token
from hyperion.sync.service import enqueue_sync, get_sync_status

NOW = datetime(2026, 10, 15, tzinfo=UTC)


def test_only_explicit_complete_zero_establishes_empty():
    with pytest.raises(SteamApiError):
        parse_owned_games({"response": {"games": []}}, 101)
    assert parse_owned_games({"response": {"game_count": 0}}, 101) == []
    assert parse_owned_games({"response": {"game_count": 0, "games": []}}, 101) == []


@pytest.mark.parametrize(
    "stats",
    [
        {},
        {"success": True},
        {"success": True, "achievements": [{"apiname": "retained", "unlocktime": 0}]},
    ],
)
def test_incomplete_achievement_result_cannot_clear_or_count_success(stats):
    with pytest.raises(SteamApiError):
        parse_player_achievements({"playerstats": stats}, 101, 1)


async def build(session, user, **kwargs):
    return ProfileBuildResult(PlayerProfile(user, kwargs["as_of"]), (), ())


async def test_limited_and_old_library_profiles_are_usable_but_not_fresh(
    db_factory, account_generations
):
    generation = account_generations[101]
    async with db_factory.begin() as s:
        profile = await get_profile_snapshot(
            s,
            101,
            NOW,
            expected_auth_generation=generation,
            builder=build,
            builder_version=BUILDER_VERSION,
        )
    async with db_factory() as s:
        status = await get_sync_status(s, 101, NOW, expected_auth_generation=generation)
        assert status.profile_version == profile.profile_version
        assert status.freshness != "fresh"
    async with db_factory.begin() as s:
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
        row = await s.get(SyncJob, accepted.job_id)
        row.status = "succeeded"
        row.stage_checkpoints = {
            "library": {
                "status": "succeeded",
                "last_success_at": (NOW - timedelta(days=2)).isoformat(),
            }
        }
    async with db_factory() as s:
        assert (
            await get_sync_status(s, 101, NOW, expected_auth_generation=generation)
        ).freshness == "stale"


async def test_status_compares_current_builder_and_encoder_identity(
    db_factory, account_generations, monkeypatch
):
    from hyperion.catalog import encoder

    generation = account_generations[101]
    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: None)
    async with db_factory.begin() as s:
        await get_profile_snapshot(
            s,
            101,
            NOW,
            expected_auth_generation=generation,
            builder=build,
            builder_version="old-builder",
        )
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
        row = await s.get(SyncJob, accepted.job_id)
        row.status = "succeeded"
        row.stage_checkpoints = {
            "library": {"status": "succeeded", "last_success_at": NOW.isoformat()}
        }
    async with db_factory() as s:
        assert (
            await get_sync_status(s, 101, NOW, expected_auth_generation=generation)
        ).freshness == "stale"
    async with db_factory.begin() as s:
        await get_profile_snapshot(
            s,
            101,
            NOW,
            expected_auth_generation=generation,
            builder=build,
            builder_version=BUILDER_VERSION,
        )
    async with db_factory() as s:
        assert (
            await get_sync_status(s, 101, NOW, expected_auth_generation=generation)
        ).freshness == "fresh"
    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "synthetic-verified")
    async with db_factory() as s:
        assert (
            await get_sync_status(s, 101, NOW, expected_auth_generation=generation)
        ).freshness == "stale"


async def test_sync_admission_bounds_new_alias_growth(db_factory, account_sessions, fake_redis):
    app = create_app()

    async def db():
        async with db_factory() as s:
            yield s

    app.dependency_overrides[get_session] = db
    cookie = await create_session(101, auth_generation=account_sessions[101])
    headers = {
        "X-Account-Incarnation": str(account_sessions[101]),
        "X-CSRF-Token": mint_token(cookie["value"]),
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set(get_settings().session_cookie_name, cookie["value"])
        responses = [
            await client.post("/sync", json={"request_id": str(uuid4())}, headers=headers)
            for _ in range(11)
        ]
        assert responses[-1].status_code == 429
        assert all(response.status_code == 202 for response in responses[:10])
    async with db_factory() as s:
        assert await s.scalar(select(func.count()).select_from(SyncRequest)) == 10
        assert await s.scalar(select(func.count()).select_from(SyncJob)) == 1


async def test_sync_limits_are_independent_and_redis_failure_adds_no_alias(
    db_factory, account_sessions, fake_redis, monkeypatch
):
    from unittest.mock import AsyncMock

    from redis.exceptions import ConnectionError

    app = create_app()

    async def db():
        async with db_factory() as s:
            yield s

    app.dependency_overrides[get_session] = db
    cookies = {
        user: await create_session(user, auth_generation=account_sessions[user])
        for user in (101, 202)
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for user in (101, 202):
            client.cookies.set(get_settings().session_cookie_name, cookies[user]["value"])
            headers = {
                "X-Account-Incarnation": str(account_sessions[user]),
                "X-CSRF-Token": mint_token(cookies[user]["value"]),
            }
            if user == 101:
                await fake_redis.set(
                    f"ratelimit:sync_create:101:{account_sessions[101]}", 10, ex=60
                )
                response = await client.post(
                    "/sync", json={"request_id": str(uuid4())}, headers=headers
                )
                assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0
                await fake_redis.set(
                    f"ratelimit:sync_status:101:{account_sessions[101]}", 60, ex=60
                )
                response = await client.get("/sync/status", headers=headers)
                assert response.status_code == 429
            else:
                response = await client.post(
                    "/sync", json={"request_id": str(uuid4())}, headers=headers
                )
                assert response.status_code == 202
                monkeypatch.setattr(
                    fake_redis, "incr", AsyncMock(side_effect=ConnectionError("synthetic"))
                )
                response = await client.post(
                    "/sync", json={"request_id": str(uuid4())}, headers=headers
                )
                assert response.status_code == 503
    async with db_factory() as s:
        aliases = (await s.scalars(select(SyncRequest))).all()
        assert len(aliases) == 1 and aliases[0].steam_id == 202
