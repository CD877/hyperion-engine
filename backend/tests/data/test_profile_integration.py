"""Actual reviewed R1 producer through D1b immutable persistence and public adapters."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from hyperion.auth.models import User
from hyperion.auth.session import create_session
from hyperion.catalog.feature_contracts import make_encoder_input
from hyperion.catalog.store import publish_catalog_changes
from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.ingestion.parsers import OwnedGameRow
from hyperion.ingestion.store import reconcile_library
from hyperion.main import create_app
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.owned_game import OwnedGame
from hyperion.models.profile_snapshot import ProfileSourceFeature
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.profile.evidence import profile_evidence_out
from hyperion.profile.service import get_profile_affinity, get_profile_snapshot

NOW = datetime(2026, 10, 15, tzinfo=UTC)


async def seed(factory, generation):
    async with factory.begin() as s:
        owned = [
            OwnedGameRow(101, 1, 120, 120, 0, 0, 0, None, "One"),
            OwnedGameRow(101, 2, 240, 240, 0, 0, 0, None, "Two"),
        ]
        await reconcile_library(s, 101, owned, uuid4(), NOW, expected_auth_generation=generation)
        for row, tag in zip(owned, ["RPG", "Action"], strict=True):
            await publish_catalog_changes(s, row.app_id, {"tags": {tag: 5}})
            s.add(
                OwnedGame(
                    steam_id=101,
                    app_id=row.app_id,
                    playtime_forever=row.playtime_forever,
                    playtime_2weeks=10,
                )
            )


async def test_actual_build_hydrates_once_retains_features_and_projects_current_rejection(
    db_factory, account_generations
):
    generation = account_generations[101]
    await seed(db_factory, generation)

    async def get():
        async with db_factory.begin() as s:
            return await get_profile_snapshot(s, 101, NOW, expected_auth_generation=generation)

    first, second = await asyncio.gather(get(), get())
    assert first.snapshot_id == second.snapshot_id
    assert first.profile == second.profile
    assert first.profile.profile_schema_version == "evidence-v1"
    assert len(first.source_contributions) == 2
    async with db_factory() as s:
        assert await s.scalar(select(func.count()).select_from(CatalogFeature)) == 2
        assert await s.scalar(select(func.count()).select_from(ProfileSourceFeature)) == 2
    async with db_factory.begin() as s:
        s.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=generation,
                app_id=1,
                revision=1,
                status="unknown",
                excluded=False,
                enjoyment="not_for_me",
            )
        )
        (await s.get(UserDataVersion, 101)).state_revision += 1
    unchanged = await get()
    assert unchanged.snapshot_id == first.snapshot_id
    async with db_factory.begin() as s:
        affinity = await get_profile_affinity(
            s, 101, unchanged, expected_auth_generation=generation
        )
    assert affinity.supporting_app_ids == (2,)
    public = profile_evidence_out(unchanged.profile, unchanged.profile_version, affinity=affinity)
    assert any(i["facet"] == "Action" for i in public["interests"])
    assert not any(i["facet"] == "RPG" for i in public["interests"])
    assert {source.app_id for source in first.source_contributions} == {1, 2}


async def test_same_configured_encoder_path_transitions_version_and_vector_fallback(
    db_factory, account_generations, tmp_path, monkeypatch
):
    from tests.data.test_encoder_verification import install

    from hyperion.catalog import encoder
    from hyperion.models.sync_job import SyncJob
    from hyperion.profile import builder
    from hyperion.sync.service import enqueue_sync, get_sync_status

    generation = account_generations[101]
    await seed(db_factory, generation)
    async with db_factory.begin() as s:
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
        job = await s.get(SyncJob, accepted.job_id)
        job.status = "succeeded"
        job.stage_checkpoints = {
            "library": {"status": "succeeded", "last_success_at": NOW.isoformat()}
        }
        game = await s.get(CatalogGame, 1)
        value = make_encoder_input(game.name, game.tags)
        game.canonical_input_hash = game.embedding_input_hash = value.input_hash
        game.embedding_encoder_version = encoder.ENCODER_VERSION
        game.embedding = [1.0] + [0.0] * 383
    root = tmp_path / "same-encoder"
    monkeypatch.setattr(get_settings(), "encoder_directory", str(root))
    original = builder.build_evidence_profile
    calls = []

    async def build(*args, **kwargs):
        calls.append(kwargs["expected_encoder_version"])
        return await original(*args, **kwargs)

    monkeypatch.setattr(builder, "build_evidence_profile", build)

    async def get():
        async with db_factory.begin() as s:
            return await get_profile_snapshot(s, 101, NOW, expected_auth_generation=generation)

    async def status():
        async with db_factory() as s:
            return await get_sync_status(s, 101, NOW, expected_auth_generation=generation)

    absent = await get()
    assert (await status()).freshness == "fresh"
    assert absent.profile.taste_embedding == ()
    monkeypatch.setattr(encoder, "MANIFEST_SHA256", install(root))
    verified = await get()
    assert verified.snapshot_id != absent.snapshot_id
    assert len(verified.profile.taste_embedding) == 384
    assert (await status()).profile_version == verified.profile_version
    (root / "00.bin").unlink()
    unavailable = await get()
    assert unavailable.snapshot_id == absent.snapshot_id
    assert unavailable.profile.taste_embedding == ()
    current = await status()
    assert current.profile_version == absent.profile_version
    assert current.freshness == "fresh"
    assert calls == [None, encoder.ENCODER_VERSION]


async def test_actual_profile_http_nested_allowlist_and_zero_history_limited_path(
    db_factory, account_sessions, fake_redis
):
    await seed(db_factory, account_sessions[101])
    app = create_app()

    async def db():
        async with db_factory() as s:
            yield s

    app.dependency_overrides[get_session] = db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for user in (101, 202):
            cookie = await create_session(user, auth_generation=account_sessions[user])
            client.cookies.set(get_settings().session_cookie_name, cookie["value"])
            headers = {"X-Account-Incarnation": str(account_sessions[user])}
            async with db_factory() as session:
                before_activity = (await session.get(User, user)).last_active_at
            polled = await client.get("/sync/status", headers=headers)
            assert polled.status_code == 200
            async with db_factory() as session:
                assert (await session.get(User, user)).last_active_at == before_activity
            response = await client.get("/profile", headers=headers)
            async with db_factory() as session:
                viewed_at = (await session.get(User, user)).last_active_at
                assert viewed_at is not None
                assert before_activity is None or viewed_at > before_activity
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["steam_id"] == str(user)
            assert body["freshness"] != "fresh"
            assert set(body["evidence"]) == {
                "schema_version",
                "profile_version",
                "observations",
                "interests",
                "unavailable",
            }
            assert body["evidence"]["schema_version"] == "evidence-v1"
            assert "taste_embedding" not in response.text
            assert "base_weight" not in response.text
            assert "avg_session_hours" not in response.text
            if user == 202:
                assert body["evidence"]["interests"] == []
                assert body["profile_version"]


async def test_public_feature_repository_deduplicates_and_preserves_historical_blobs(
    db_factory, account_generations
):
    from hyperion.catalog.store import (
        catalog_feature_from_game,
        ensure_public_features,
        load_public_features,
    )

    await seed(db_factory, account_generations[101])
    async with db_factory.begin() as session:
        game = await session.get(CatalogGame, 1)
        original = catalog_feature_from_game(game)
        await ensure_public_features(session, [original, original])
        await publish_catalog_changes(session, 1, {"tags": {"Strategy": 7}})
        updated = catalog_feature_from_game(game)
        await ensure_public_features(session, [updated])
    async with db_factory() as session:
        retained = await load_public_features(
            session, [original.feature_hash, updated.feature_hash, "missing"]
        )
        assert retained == {original.feature_hash: original, updated.feature_hash: updated}
        assert await session.scalar(select(func.count()).select_from(CatalogFeature)) == 2
        assert dict(retained[original.feature_hash].tags) == {"RPG": 5}
        assert dict(retained[updated.feature_hash].tags) == {"Strategy": 7}


async def test_registered_d2_corrections_feed_current_profile_projection(
    db_factory, account_sessions, fake_redis
):
    from hyperion.security.csrf import mint_token

    await seed(db_factory, account_sessions[101])
    app = create_app()

    async def db():
        async with db_factory() as session:
            yield session

    app.dependency_overrides[get_session] = db
    cookie = await create_session(101, auth_generation=account_sessions[101])
    headers = {
        "X-Account-Incarnation": str(account_sessions[101]),
        "X-CSRF-Token": mint_token(cookie["value"]),
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set(get_settings().session_cookie_name, cookie["value"])
        original = await client.get("/profile", headers=headers)
        assert original.status_code == 200
        original = original.json()
        saved = await client.patch(
            "/library/games/1/state",
            headers=headers,
            json={
                "expected_revision": 0,
                "status": "unknown",
                "excluded": False,
                "enjoyment": "not_for_me",
                "platform": None,
                "note": None,
            },
        )
        assert saved.status_code == 200, saved.text
        assert (await client.get("/library/games/1/state", headers=headers)).json()[
            "enjoyment"
        ] == "not_for_me"
        current = (await client.get("/profile", headers=headers)).json()
        assert current["profile_version"] == original["profile_version"]
        assert current["evidence"]["observations"] == original["evidence"]["observations"]
        assert any(i["facet"] == "RPG" for i in original["evidence"]["interests"])
        assert not any(i["facet"] == "RPG" for i in current["evidence"]["interests"])
        declared = await client.patch(
            "/preferences",
            headers=headers,
            json={
                "expected_revision": 0,
                "facet_weights": {"jrpg": 1.2},
                "timezone": "UTC",
                "typical_available_minutes": 60,
            },
        )
        assert declared.status_code == 200, declared.text
        assert (await client.get("/preferences", headers=headers)).json()[
            "typical_available_minutes"
        ] == 60
        rebuilt = (await client.get("/profile", headers=headers)).json()
        assert rebuilt["profile_version"] != current["profile_version"]
