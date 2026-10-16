"""Real SQL lifecycle and streamed export regressions."""

import importlib.util
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text

from hyperion.auth.models import User
from hyperion.models.excluded_game import ExcludedGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.playtime_snapshot import PlaytimeSnapshot


def privacy():
    from hyperion import privacy

    assert importlib.util.find_spec(privacy.__name__ + ".service") is not None, (
        "privacy lifecycle missing"
    )
    from hyperion.privacy import service

    return service


async def test_erases_legacy_and_cascades_but_preserves_other_owner(
    db_factory, account_generations, saved_run, fake_redis
):
    service = privacy()
    async with db_factory.begin() as db:
        db.add_all([OwnedGame(steam_id=101, app_id=730), OwnedGame(steam_id=202, app_id=730)])
        db.add(ExcludedGame(steam_id=101, app_id=730, notes="original" * 1000))
    await service.erase_user_data(
        db_factory, fake_redis, 101, expected_auth_generation=account_generations[101]
    )
    async with db_factory() as db:
        assert await db.get(User, 101) is None
        assert await db.get(User, 202) is not None
        assert await db.scalar(select(OwnedGame).where(OwnedGame.steam_id == 101)) is None
        assert await db.scalar(select(OwnedGame).where(OwnedGame.steam_id == 202)) is not None
        assert (
            await db.scalar(text("SELECT count(*) FROM recommendation_runs WHERE steam_id=101"))
            == 0
        )
        assert await db.scalar(text("SELECT count(*) FROM catalog_features")) == 1


async def test_durable_intent_blocks_failed_sql_and_same_steam_recreation(
    db_factory, account_sessions, fake_redis, monkeypatch
):
    service = privacy()
    from hyperion.auth import routes, session
    from hyperion.privacy.journal import get_journal

    generation = account_sessions[101]
    cookie = await session.create_session(101, auth_generation=generation)

    async def fail(*args, **kwargs):
        raise RuntimeError("injected sql failure")

    with monkeypatch.context() as patch:
        patch.setattr(service, "delete_locked_account", fail)
        with pytest.raises(RuntimeError):
            await service.erase_user_data(
                db_factory, fake_redis, 101, expected_auth_generation=generation
            )
    assert get_journal().contains(generation)
    assert await session.refresh_session(cookie["value"]) is None
    async with db_factory.begin() as db:
        with pytest.raises(HTTPException):
            await routes._upsert_user(db, 101)
    await service.reconcile_erasure(db_factory, fake_redis)
    async with db_factory.begin() as db:
        new_generation = await routes._upsert_user(db, 101)
    assert new_generation != generation
    new_cookie = await session.create_session(101, auth_generation=new_generation)
    await service.reconcile_erasure(db_factory, fake_redis)
    assert await session.refresh_session(new_cookie["value"]) is not None
    assert await session.refresh_session(cookie["value"]) is None


async def test_export_complete_stable_strings_features_once(
    db_factory, account_generations, saved_run
):
    service = privacy()
    async with db_factory.begin() as db:
        db.add(ExcludedGame(steam_id=101, app_id=730, notes="untruncated-original" * 100))
    async with service.export_user_data(
        db_factory, 101, expected_auth_generation=account_generations[101]
    ) as stream:
        payload = json.loads(b"".join([chunk async for chunk in stream]))
    assert payload["schema_version"] == 1
    assert payload["steam_id"] == "101"
    assert payload["users"][0]["steam_id"] == "101"
    assert len(payload["catalog_features"]) == 1
    assert len(payload["recommendation_runs"]) == 1
    assert payload["excluded_games"][0]["notes"] == "untruncated-original" * 100
    assert "lease_token" not in json.dumps(payload)
    assert "auth_payload_encrypted" not in json.dumps(payload)


async def test_retention_keeps_maximum_anchor_and_current_data(db_factory, account_generations):
    privacy()
    from hyperion.privacy.retention import prune_expired_data

    now = datetime(2026, 10, 16, tzinfo=UTC)
    async with db_factory.begin() as db:
        db.add(OwnedGame(steam_id=101, app_id=730, playtime_forever=90))
        for index, value in enumerate([100, 110, 90]):
            db.add(
                PlaytimeSnapshot(
                    steam_id=101,
                    app_id=730,
                    snapshot_at=now - timedelta(days=500 - index),
                    playtime_forever=value,
                )
            )
    async with db_factory.begin() as db:
        await prune_expired_data(db, now)
    async with db_factory() as db:
        assert list(await db.scalars(select(PlaytimeSnapshot.playtime_forever))) == [110]
        assert (await db.get(OwnedGame, (101, 730))).playtime_forever == 90


async def test_large_steam_identity_is_string_inside_retained_profile(db_factory):
    from uuid import uuid4

    from hyperion.models.profile_snapshot import ProfileSnapshotRow

    owner, generation = 76561198000000001, uuid4()
    now = datetime.now(UTC)
    async with db_factory.begin() as db:
        db.add(User(steam_id=owner, auth_generation=generation))
        await db.flush()
        db.add(
            ProfileSnapshotRow(
                steam_id=owner,
                auth_generation=generation,
                id=uuid4(),
                profile_version="identity",
                builder_version="test",
                ingestion_revision=1,
                catalog_version="1",
                as_of=now,
                profile={"steam_id": owner, "taste_embedding": [0.1, 0.2]},
                provenance={},
            )
        )
    async with privacy().export_user_data(
        db_factory, owner, expected_auth_generation=generation
    ) as stream:
        payload = json.loads(b"".join([chunk async for chunk in stream]))
    assert payload["steam_id"] == str(owner)
    assert payload["users"][0]["steam_id"] == str(owner)
    assert payload["profile_snapshots"][0]["profile"]["steam_id"] == str(owner)
    assert payload["profile_snapshots"][0]["profile"]["taste_embedding"] == [0.1, 0.2]
