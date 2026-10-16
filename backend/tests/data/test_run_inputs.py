"""Real current input capture and non-building historical envelopes."""

import importlib.util
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from hyperion.auth.models import User
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.profile_snapshot import ProfileSnapshotRow
from hyperion.recommendation_runs.schemas import RunCreate

AT = datetime(2026, 10, 16, 12, tzinfo=UTC)


def real_inputs():
    import hyperion.recommendation_runs

    assert (
        importlib.util.find_spec(hyperion.recommendation_runs.__name__ + ".inputs") is not None
    ), "real loader missing"
    from hyperion.recommendation_runs import inputs

    return inputs


async def test_current_lookup_never_initializes_or_substitutes_old_snapshot(
    db_factory, account_generations
):
    from hyperion.profile import service

    assert hasattr(service, "get_current_profile_snapshot"), "exact current lookup missing"
    generation = account_generations[101]
    async with db_factory.begin() as db:
        current = await service.get_current_profile_snapshot(
            db, 101, AT, expected_auth_generation=generation
        )
        assert current.snapshot is None
        assert await db.scalar(select(func.count()).select_from(ProfileSnapshotRow)) == 0
        assert await db.scalar(select(func.count()).select_from(UserDataVersion)) == 0
    async with db_factory.begin() as db:
        old = await service.get_profile_snapshot(db, 101, AT, expected_auth_generation=generation)
    async with db_factory.begin() as db:
        current = await service.get_current_profile_snapshot(
            db, 101, AT, expected_auth_generation=generation
        )
        assert current.snapshot == old
        tomorrow = await service.get_current_profile_snapshot(
            db, 101, AT + timedelta(days=1), expected_auth_generation=generation
        )
        assert (
            tomorrow.snapshot is None and tomorrow.expected_profile_version != old.profile_version
        )
        assert await db.scalar(select(func.count()).select_from(ProfileSnapshotRow)) == 1


async def test_real_sparse_either_and_get_identity_do_not_rebuild(
    db_factory, account_generations, monkeypatch
):
    inputs = real_inputs()
    from hyperion.profile import service as profiles
    from hyperion.recommendation_runs.service import build_run_response, create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add(CatalogGame(app_id=730, name="Synthetic catalog choice", positive=90, negative=10))
    request = RunCreate(request_id=uuid4(), mode="playstyle", scope="either", force_refresh=True)
    result = await create_or_reuse_run(
        db_factory,
        101,
        request,
        generate_ranked_run,
        AT,
        expected_auth_generation=generation,
        input_loader=inputs.load_inputs,
        input_preparer=inputs.prepare_inputs,
    )
    assert result.created and result.run.items and result.run.items[0].pool == "unknown"
    async with db_factory() as db:
        before = await db.scalar(select(func.count()).select_from(ProfileSnapshotRow))
        activity = (await db.get(User, 101)).last_active_at

    async def forbidden(*args, **kwargs):
        raise AssertionError("GET must not build or hydrate source arrays")

    monkeypatch.setattr(profiles, "get_profile_snapshot", forbidden)
    monkeypatch.setattr(profiles, "_hydrate", forbidden)
    async with db_factory.begin() as db:
        envelope = await build_run_response(
            db,
            101,
            result.run,
            AT + timedelta(days=1),
            expected_auth_generation=generation,
            identity_loader=inputs.load_identity,
        )
        assert envelope.run == result.run
        assert envelope.quota.used == 0
        assert "profile_changed" in envelope.freshness.stale_reasons
        assert "as_of_day_changed" in envelope.freshness.stale_reasons
        assert await db.scalar(select(func.count()).select_from(ProfileSnapshotRow)) == before
        assert (await db.get(User, 101)).last_active_at == activity
    replay = await create_or_reuse_run(
        db_factory,
        101,
        request,
        generate_ranked_run,
        AT + timedelta(days=1),
        expected_auth_generation=generation,
        input_loader=inputs.load_inputs,
        input_preparer=inputs.prepare_inputs,
    )
    assert replay.run == result.run


async def test_real_empty_scope_is_corrective_and_never_charged(db_factory, account_generations):
    inputs = real_inputs()
    from fastapi import HTTPException

    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    with pytest.raises(HTTPException) as caught:
        await create_or_reuse_run(
            db_factory,
            101,
            RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True),
            generate_ranked_run,
            AT,
            expected_auth_generation=account_generations[101],
            input_loader=inputs.load_inputs,
            input_preparer=inputs.prepare_inputs,
        )
    assert caught.value.status_code == 409
    assert caught.value.detail["reason_code"] == "membership_unknown"
    assert caught.value.detail["scope"] == "library"
    assert caught.value.detail["suggested_scope"] == "either"
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 0


async def real_save(factory, generation, *, request=None, generate=None, now=AT):
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    inputs = real_inputs()
    return await create_or_reuse_run(
        factory,
        101,
        request or RunCreate(request_id=uuid4(), mode="playstyle", scope="either"),
        generate or generate_ranked_run,
        now,
        expected_auth_generation=generation,
        input_loader=inputs.load_inputs,
        input_preparer=inputs.prepare_inputs,
    )


async def seed_catalog(factory):
    async with factory.begin() as db:
        db.add(CatalogGame(app_id=730, name="Synthetic choice", positive=90, negative=10))


async def test_concurrent_current_envelopes_never_upgrade_shared_user_lock(
    db_factory, account_generations
):
    import asyncio

    from hyperion.recommendation_runs.service import build_run_response, get_current_run

    inputs = real_inputs()
    generation = account_generations[101]
    await seed_catalog(db_factory)
    result = await real_save(db_factory, generation)
    barrier = asyncio.Barrier(2)

    async def read():
        async with db_factory() as db:
            current = await get_current_run(db, 101, expected_auth_generation=generation)
            await barrier.wait()
            return await build_run_response(
                db,
                101,
                current,
                AT,
                expected_auth_generation=generation,
                identity_loader=inputs.load_identity,
            )

    first, second = await asyncio.wait_for(asyncio.gather(read(), read()), timeout=5)
    assert first == second and first.run == result.run
    assert first.freshness.matches_current_inputs


async def test_successful_stage_clocks_timezone_and_source_age_are_truthful(
    db_factory, account_generations
):
    from hyperion.models.sync_job import SyncJob
    from hyperion.preferences.service import replace_preferences
    from hyperion.recommendation_runs.service import build_run_response
    from hyperion.recommender.contracts import RunContext, RunRequest

    inputs = real_inputs()
    generation = account_generations[101]
    library = AT - timedelta(days=10)
    achievements = AT - timedelta(days=12)
    async with db_factory.begin() as db:
        db.add(
            SyncJob(
                steam_id=101,
                auth_generation=generation,
                status="partial",
                requested_at=AT,
                snapshot_at=AT,
                started_at=AT,
                finished_at=AT,
                stage_checkpoints={
                    "library": {
                        "status": "failed",
                        "last_attempt_at": AT.isoformat(),
                        "last_success_at": library.isoformat(),
                    },
                    "achievements": {
                        "status": "partial",
                        "last_attempt_at": AT.isoformat(),
                        "last_success_at": achievements.isoformat(),
                    },
                },
            )
        )
        await replace_preferences(
            db, 101, 0, {}, timezone="Europe/London", expected_auth_generation=generation
        )
    await seed_catalog(db_factory)
    first = await real_save(db_factory, generation)
    async with db_factory() as db:
        capture = await inputs.load_inputs(
            db,
            101,
            RunRequest(uuid4(), "playstyle", RunContext(), AT, scope="either"),
            expected_auth_generation=generation,
        )
        assert capture.ranking.library_synced_at == library
        assert capture.ranking.achievement_synced_at == achievements
        assert capture.ranking.preferences.timezone == "Europe/London"
        envelope = await build_run_response(
            db,
            101,
            first.run,
            AT,
            expected_auth_generation=generation,
            identity_loader=inputs.load_identity,
        )
        assert envelope.freshness.matches_current_inputs
    again = await real_save(db_factory, generation)
    assert not again.created and again.run == first.run


async def test_real_correction_reprepares_outside_short_lock_and_retries(
    db_factory, account_generations
):
    from hyperion.preferences.service import replace_preferences
    from hyperion.recommender.run_adapter import generate_ranked_run

    generation = account_generations[101]
    await seed_catalog(db_factory)
    calls = 0

    async def corrected(db, owner, request, inputs):
        nonlocal calls
        calls += 1
        actual = await generate_ranked_run(db, owner, request, inputs)
        if calls == 1:
            # A separate real writer can commit while ranking runs.
            async with db_factory.begin() as writer:
                await replace_preferences(
                    writer,
                    101,
                    0,
                    {},
                    timezone="Europe/London",
                    expected_auth_generation=generation,
                )
        return actual

    result = await real_save(db_factory, generation, generate=corrected)
    assert calls == 2 and result.run.versions.declared_input_revision == 1
    assert result.run.versions.preferences_revision == 1


async def test_journaled_generation_after_real_generation_cannot_persist(
    db_factory, account_generations
):
    from fastapi import HTTPException

    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.privacy.journal import get_journal
    from hyperion.recommender.run_adapter import generate_ranked_run

    generation = account_generations[101]
    await seed_catalog(db_factory)

    async def revoked(db, owner, request, inputs):
        actual = await generate_ranked_run(db, owner, request, inputs)
        # SQL is deliberately still present, modelling durable intent then SQL failure.
        import asyncio

        await asyncio.to_thread(get_journal().append, generation, AT)
        return actual

    with pytest.raises(HTTPException) as caught:
        await real_save(db_factory, generation, generate=revoked)
    assert caught.value.status_code == 401
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 0
        assert await db.get(User, 101) is not None


async def test_missing_current_preparation_contention_is_bounded(db_factory, account_generations):
    from fastapi import HTTPException

    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.preferences.service import replace_preferences
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    inputs = real_inputs()
    generation = account_generations[101]
    attempts = 0

    async def changing(factory, owner, now, *, expected_auth_generation):
        nonlocal attempts
        await inputs.prepare_inputs(
            factory, owner, now, expected_auth_generation=expected_auth_generation
        )
        async with factory.begin() as db:
            await replace_preferences(
                db,
                owner,
                attempts,
                {},
                timezone="Europe/London" if attempts == 0 else "UTC",
                expected_auth_generation=expected_auth_generation,
            )
        attempts += 1

    with pytest.raises(HTTPException) as error:
        await create_or_reuse_run(
            db_factory,
            101,
            RunCreate(request_id=uuid4(), mode="playstyle", scope="either"),
            generate_ranked_run,
            AT,
            expected_auth_generation=generation,
            input_loader=inputs.load_inputs,
            input_preparer=changing,
        )
    assert error.value.status_code == 409 and error.value.detail["code"] == "inputs_changed"
    assert attempts == 2
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 0
        assert await db.scalar(select(func.count()).select_from(ProfileSnapshotRow)) == 2


async def test_real_simultaneous_ids_single_flight_after_profile_preparation(
    db_factory, account_generations
):
    import asyncio

    from hyperion.recommender.run_adapter import generate_ranked_run

    generation = account_generations[101]
    await seed_catalog(db_factory)
    calls = 0
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow(db, owner, request, inputs):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return await generate_ranked_run(db, owner, request, inputs)

    first = asyncio.create_task(real_save(db_factory, generation, generate=slow))
    await asyncio.wait_for(started.wait(), 5)
    second = asyncio.create_task(real_save(db_factory, generation, generate=slow))
    await asyncio.sleep(0.15)
    release.set()
    a, b = await asyncio.wait_for(asyncio.gather(first, second), 10)
    assert a.run == b.run and calls == 1
    assert sorted([a.created, b.created]) == [False, True]
