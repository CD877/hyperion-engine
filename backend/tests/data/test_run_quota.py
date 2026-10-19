"""Successful-refresh quota and live envelope checks using independent SQL sessions."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from tests.data.test_runs import AT, row_count, save
from tests.data.test_runs import generated_run as generated_run
from tests.data.test_runs import run_setup as run_setup

from hyperion.entitlements.quota import count_successful_forced_runs
from hyperion.models.recommendation_run import RecommendationRun
from hyperion.recommendation_runs.schemas import RunCreate
from hyperion.recommendation_runs.service import build_run_response, get_current_run, get_run


async def envelope(factory, loader, generations, run, now=AT):
    async with factory() as session:
        return await build_run_response(
            session, 101, run, now, expected_auth_generation=generations[101], input_loader=loader
        )


async def test_forced_replay_has_live_quota_and_midnight_reset(
    db_factory, account_generations, run_setup, generated_run
):
    request = RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True)
    first = await save(db_factory, run_setup, generated_run, account_generations, request)
    second = await save(
        db_factory,
        run_setup,
        generated_run,
        account_generations,
        request.model_copy(update={"request_id": uuid4()}),
    )
    replay = await save(db_factory, run_setup, generated_run, account_generations, request)
    assert replay.run == first.run and first.run.run_id != second.run.run_id
    live = await envelope(db_factory, run_setup, account_generations, replay.run)
    assert (live.quota.limit, live.quota.used, live.quota.remaining) == (3, 2, 1)
    tomorrow = await envelope(
        db_factory, run_setup, account_generations, first.run, AT + timedelta(days=1)
    )
    assert (tomorrow.quota.used, tomorrow.quota.remaining) == (0, 3)
    assert tomorrow.run == first.run
    assert tomorrow.freshness.stale_reasons == ["as_of_day_changed"]
    async with db_factory() as session:
        assert await count_successful_forced_runs(session, 101, AT.date()) == 2
        rows = (await session.scalars(select(RecommendationRun))).all()
        assert len({row.sampling_seed for row in rows}) == 2


async def test_distinct_concurrent_forced_ids_cannot_exceed_limit(
    db_factory, account_generations, run_setup, generated_run
):
    arrived = 0
    barrier = asyncio.Event()

    async def generate(session, steam_id, request, inputs):
        nonlocal arrived
        arrived += 1
        if arrived == 4:
            barrier.set()
        await asyncio.wait_for(barrier.wait(), 5)
        return generated_run

    results = await asyncio.gather(
        *(
            save(
                db_factory,
                run_setup,
                generated_run,
                account_generations,
                RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True),
                generate=generate,
            )
            for _ in range(4)
        ),
        return_exceptions=True,
    )
    errors = [result for result in results if isinstance(result, HTTPException)]
    assert len(errors) == 1 and errors[0].status_code == 429
    quota = errors[0].detail["quota"]
    assert (quota["limit"], quota["used"], quota["remaining"]) == (3, 3, 0)
    retry = errors[0].detail["retry_after_seconds"]
    assert 43190 < retry <= 43200
    assert errors[0].headers["Retry-After"] == str(retry)
    assert await row_count(db_factory, RecommendationRun) == 3


async def test_failed_empty_and_rolled_back_runs_are_free(
    db_factory, account_generations, run_setup, generated_run, monkeypatch
):
    from hyperion.recommendation_runs import repository

    async def failed(session, steam_id, request, inputs):
        raise RuntimeError("synthetic failure")

    request = RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        await save(
            db_factory, run_setup, generated_run, account_generations, request, generate=failed
        )
    empty = replace(
        generated_run, items=(), candidate_snapshot=(), lead_app_id=None, owned_app_ids=()
    )
    with pytest.raises(HTTPException) as no_candidates:
        await save(db_factory, run_setup, empty, account_generations, request)
    assert no_candidates.value.status_code == 409
    assert no_candidates.value.detail["code"] == "no_eligible_candidates"
    original = repository.touch_request

    async def fail_after_insert(*args, **kwargs):
        await original(*args, **kwargs)
        raise RuntimeError("rollback boundary")

    monkeypatch.setattr(repository, "touch_request", fail_after_insert)
    with pytest.raises(RuntimeError, match="rollback boundary"):
        await save(db_factory, run_setup, generated_run, account_generations, request)
    assert await row_count(db_factory, RecommendationRun) == 0
    async with db_factory() as session:
        assert await count_successful_forced_runs(session, 101, AT.date()) == 0


async def test_current_follows_only_successful_post_including_cache_and_replay(
    db_factory, account_generations, run_setup, generated_run
):
    request = RunCreate(request_id=uuid4(), mode="playstyle")
    a = await save(db_factory, run_setup, generated_run, account_generations, request)
    b = await save(
        db_factory,
        run_setup,
        generated_run,
        account_generations,
        RunCreate(request_id=uuid4(), mode="similar"),
    )
    async with db_factory() as session:
        await get_run(session, 101, a.run.run_id, expected_auth_generation=account_generations[101])
        assert (
            await get_current_run(session, 101, expected_auth_generation=account_generations[101])
        ).run_id == b.run.run_id
    await save(db_factory, run_setup, generated_run, account_generations, request)
    with pytest.raises(HTTPException):
        await save(
            db_factory,
            run_setup,
            generated_run,
            account_generations,
            request.model_copy(update={"force_refresh": True}),
        )
    async with db_factory() as session:
        assert (
            await get_current_run(session, 101, expected_auth_generation=account_generations[101])
        ).run_id == a.run.run_id
    cached_b = await save(
        db_factory,
        run_setup,
        generated_run,
        account_generations,
        RunCreate(request_id=uuid4(), mode="similar"),
    )
    assert not cached_b.created
    async with db_factory() as session:
        assert (
            await get_current_run(session, 101, expected_auth_generation=account_generations[101])
        ).run_id == b.run.run_id


async def test_old_unchanged_source_does_not_regenerate_current_day_run(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.models.profile_snapshot import ProfileSnapshotRow

    first = await save(db_factory, run_setup, generated_run, account_generations)
    for _ in range(2):
        live = await envelope(db_factory, run_setup, account_generations, first.run)
        assert live.freshness.matches_current_inputs
        assert live.freshness.stale_reasons == []
        assert live.run.notes == ["Imported library is older than seven days."]
    cached = await save(db_factory, run_setup, generated_run, account_generations)
    assert cached.run == first.run and not cached.created
    assert await row_count(db_factory, RecommendationRun) == 1
    async with db_factory.begin() as session:
        old = await session.scalar(
            select(ProfileSnapshotRow).where(ProfileSnapshotRow.steam_id == 101)
        )
        session.add(
            ProfileSnapshotRow(
                id=uuid4(),
                steam_id=101,
                auth_generation=account_generations[101],
                profile_version="synthetic-revised-profile",
                builder_version=old.builder_version,
                ingestion_revision=2,
                catalog_version=old.catalog_version,
                as_of=AT,
                profile=old.profile,
                provenance={},
            )
        )
    stale = await envelope(db_factory, run_setup, account_generations, first.run)
    assert stale.freshness.stale_reasons == ["profile_changed"]
    refreshed = await save(db_factory, run_setup, generated_run, account_generations)
    assert refreshed.created
    assert (
        await envelope(db_factory, run_setup, account_generations, refreshed.run)
    ).freshness.matches_current_inputs
    assert (await envelope(db_factory, run_setup, account_generations, first.run)).quota.used == 0


async def test_dismissal_expiry_changes_freshness_and_free_generation(
    db_factory, account_generations, run_setup, generated_run
):
    async def loader(session, steam_id, request, *, expected_auth_generation):
        captured = await run_setup(
            session, steam_id, request, expected_auth_generation=expected_auth_generation
        )
        digest = "active" if request.as_of.hour < 13 else "expired"
        return replace(captured, ranking=replace(captured.ranking, active_dismissal_digest=digest))

    first = await save(db_factory, loader, generated_run, account_generations)
    later = AT + timedelta(hours=1)
    stale = await envelope(db_factory, loader, account_generations, first.run, later)
    assert stale.freshness.stale_reasons == ["dismissal_changed"]
    new = await save(db_factory, loader, generated_run, account_generations, now=later)
    fresh = await envelope(db_factory, loader, account_generations, new.run, later)
    assert fresh.freshness.matches_current_inputs and fresh.quota.used == 0


async def test_testing_unlimited_refreshes_preserves_usage_replay_and_can_be_disabled(
    db_factory, account_generations, run_setup, generated_run, monkeypatch
):
    from hyperion.config import get_settings

    monkeypatch.setenv("TESTING_UNLIMITED_REFRESHES", "true")
    get_settings.cache_clear()
    try:
        request = None
        for _ in range(5):
            request = RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True)
            result = await save(db_factory, run_setup, generated_run, account_generations, request)
            assert result.created
        replay = await save(db_factory, run_setup, generated_run, account_generations, request)
        assert not replay.created
        live = await envelope(db_factory, run_setup, account_generations, replay.run)
        assert live.quota.unlimited is True
        assert live.quota.used == 5
        assert await row_count(db_factory, RecommendationRun) == 5
        monkeypatch.setenv("TESTING_UNLIMITED_REFRESHES", "false")
        get_settings.cache_clear()
        limited = await envelope(db_factory, run_setup, account_generations, replay.run)
        assert limited.quota.unlimited is False
        assert limited.quota.remaining == 0
        with pytest.raises(HTTPException) as rejected:
            await save(
                db_factory,
                run_setup,
                generated_run,
                account_generations,
                RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True),
            )
        assert rejected.value.status_code == 429
        assert await row_count(db_factory, RecommendationRun) == 5
    finally:
        get_settings.cache_clear()
