"""Imported counters retain high-water provenance, never fabricated sessions."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from hyperion.ingestion.parsers import OwnedGameRow
from hyperion.ingestion.store import reconcile_library, write_ingestion
from hyperion.models.owned_game import OwnedGame
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.models.recommendation_event import ActivityObservation

AT = datetime(2026, 10, 15, 14, tzinfo=UTC)


async def imported(factory, generation, value, at, job=None, app=730):
    rows = [OwnedGameRow(101, app, value, value, 0, 0, 0, None, "Synthetic")]
    async with factory.begin() as s:
        await reconcile_library(
            s, 101, rows, job or uuid4(), at, expected_auth_generation=generation
        )
        await write_ingestion(s, at, rows, None, None, write_snapshot=False)


@pytest.mark.parametrize("legacy", [False, True])
async def test_recovery_is_not_new_activity(db_factory, account_generations, legacy):
    if legacy:
        async with db_factory.begin() as s:
            s.add(
                OwnedGame(
                    steam_id=101,
                    app_id=730,
                    playtime_forever=100,
                    updated_at=AT - timedelta(days=400),
                )
            )
    else:
        await imported(db_factory, account_generations[101], 100, AT)
    for i, value in enumerate([90, 100, 110]):
        await imported(db_factory, account_generations[101], value, AT + timedelta(days=i + 1))
    async with db_factory() as s:
        events = list((await s.scalars(select(ActivityObservation))).all())
        assert [(e.before_value, e.after_value) for e in events] == [(100, 110)]
        anchors = list((await s.scalars(select(PlaytimeSnapshot))).all())
        assert any(a.playtime_forever == 100 for a in anchors)
        assert (await s.get(OwnedGame, (101, 730))).playtime_forever == 110


async def test_first_ledger_import_is_baseline(db_factory, account_generations):
    async with db_factory.begin() as s:
        s.add(
            OwnedGame(
                steam_id=101, app_id=730, playtime_forever=50, updated_at=AT - timedelta(days=1)
            )
        )
    await imported(db_factory, account_generations[101], 100, AT)
    async with db_factory() as s:
        assert list((await s.scalars(select(ActivityObservation))).all()) == []


async def test_latest_strictly_earlier_link_and_duplicate(
    db_factory, account_generations, saved_run_factory
):
    from hyperion.private_api_contract import RunCreate
    from hyperion.recommendation_events.read_model import summarize_outcomes
    from hyperion.recommendation_events.service import record_sync_observations

    old = await saved_run_factory(now=AT - timedelta(days=2))
    latest = await saved_run_factory(
        now=AT - timedelta(hours=1),
        request=RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True),
    )
    await saved_run_factory(
        now=AT + timedelta(hours=1),
        request=RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True),
    )
    await imported(db_factory, account_generations[101], 100, AT - timedelta(days=3))
    job = uuid4()
    await imported(db_factory, account_generations[101], 110, AT, job)
    async with db_factory.begin() as s:
        assert (
            await record_sync_observations(
                s, 101, job, expected_auth_generation=account_generations[101]
            )
            == 1
        )
        assert (
            await record_sync_observations(
                s, 101, job, expected_auth_generation=account_generations[101]
            )
            == 0
        )
    async with db_factory() as s:
        summary = await summarize_outcomes(
            s, 101, latest.run_id, expected_auth_generation=account_generations[101]
        )
        old_summary = await summarize_outcomes(
            s, 101, old.run_id, expected_auth_generation=account_generations[101]
        )
    assert old_summary.observations == []
    assert len(summary.observations) == 1
    observed = summary.observations[0]
    assert observed.source_job_id == job and observed.attribution_kind == "temporal_association"
    assert observed.observation.observed_at == AT and observed.observation.before_value == 100
    assert summary.reports == [] and summary.intents == []


async def test_new_app_between_weekly_snapshots_and_provider_reset(db_factory, account_generations):
    generation = account_generations[101]
    await imported(db_factory, generation, 50, AT, app=1)
    await imported(db_factory, generation, 100, AT + timedelta(hours=1), app=2)
    # A genuine reset is conservatively unknown until its old maximum is exceeded.
    for i, value in enumerate([0, 90, 100]):
        await imported(db_factory, generation, value, AT + timedelta(hours=i + 2), app=2)
    job = uuid4()
    await imported(db_factory, generation, 110, AT + timedelta(hours=6), job, app=2)
    await imported(db_factory, generation, 110, AT + timedelta(hours=6), job, app=2)
    async with db_factory() as s:
        events = list(
            (
                await s.scalars(
                    select(ActivityObservation).where(
                        ActivityObservation.kind == "playtime_increased"
                    )
                )
            ).all()
        )
        assert [(e.before_value, e.after_value) for e in events] == [(100, 110)]
        assert (await s.get(OwnedGame, (101, 2))).playtime_forever == 110


@pytest.mark.parametrize(
    "offset", [timedelta(0), timedelta(days=30, seconds=1), timedelta(days=-1)]
)
async def test_no_equal_future_or_out_of_window_link(
    db_factory, account_generations, saved_run_factory, offset
):
    from hyperion.models.recommendation_event import RecommendationObservationLink
    from hyperion.recommendation_events.service import record_sync_observations

    run = await saved_run_factory(now=AT - timedelta(days=1))
    observed = run.created_at + offset
    job = uuid4()
    async with db_factory.begin() as s:
        s.add(
            ActivityObservation(
                steam_id=101,
                auth_generation=account_generations[101],
                source_job_id=job,
                app_id=730,
                kind="playtime_increased",
                before_value=100,
                after_value=110,
                observed_at=observed,
            )
        )
        await s.flush()
        assert (
            await record_sync_observations(
                s, 101, job, expected_auth_generation=account_generations[101]
            )
            == 0
        )
    async with db_factory() as s:
        assert list((await s.scalars(select(RecommendationObservationLink))).all()) == []


class LibraryProvider:
    def __init__(self, value):
        self.value = value

    async def get_owned_games(self, user):
        return [OwnedGameRow(user, 730, self.value, self.value, 0, 0, 0, None, "Synthetic")]

    async def get_player_summary(self, user):
        from hyperion.ingestion.parsers import PlayerSummaryRow

        return PlayerSummaryRow(user, "Synthetic", "", "", None)

    async def get_recently_played(self, user):
        return {}


async def test_worker_delayed_clock_hook_rollback_retry_and_retention(
    db_factory, account_generations, saved_run, monkeypatch
):
    from hyperion.models.data_version import UserDataVersion
    from hyperion.models.recommendation_event import RecommendationObservationLink
    from hyperion.models.sync_job import SyncJob
    from hyperion.sync import worker
    from hyperion.sync.service import claim_job, enqueue_sync

    generation = account_generations[101]
    old = AT - timedelta(days=400)
    await imported(db_factory, generation, 100, old)
    async with db_factory.begin() as s:
        s.add(
            PlaytimeSnapshot(
                steam_id=101, app_id=730, playtime_forever=80, snapshot_at=old - timedelta(days=1)
            )
        )
        accepted = await enqueue_sync(
            s, 101, uuid4(), AT - timedelta(days=2), expected_auth_generation=generation
        )
        claim = await claim_job(s, "d4-worker", AT)
    assert claim and claim.job_id == accepted.job_id
    original = worker.record_sync_observations

    async def fail_after_link(*args, **kwargs):
        assert await original(*args, **kwargs) == 1
        raise RuntimeError("transaction failure")

    monkeypatch.setattr(worker, "record_sync_observations", fail_after_link)
    with pytest.raises(RuntimeError):
        await worker._import_stages(claim, LibraryProvider(110), db_factory, lambda: AT, None)
    async with db_factory() as s:
        assert (await s.get(OwnedGame, (101, 730))).playtime_forever == 100
        assert (await s.get(UserDataVersion, 101)).ingestion_revision == 1
        assert list((await s.scalars(select(ActivityObservation))).all()) == []
        assert list((await s.scalars(select(RecommendationObservationLink))).all()) == []
        assert (await s.get(SyncJob, claim.job_id)).stage_checkpoints["library"][
            "status"
        ] != "succeeded"
    monkeypatch.setattr(worker, "record_sync_observations", original)
    await worker._import_stages(claim, LibraryProvider(110), db_factory, lambda: AT, None)
    await worker._import_stages(claim, LibraryProvider(110), db_factory, lambda: AT, None)
    async with db_factory() as s:
        observed = list((await s.scalars(select(ActivityObservation))).all())
        assert len(observed) == 1 and observed[0].observed_at == AT
        assert observed[0].source_job_id == claim.job_id and observed[0].before_value == 100
        links = list((await s.scalars(select(RecommendationObservationLink))).all())
        assert len(links) == 1 and links[0].impression_id == saved_run.items[0].impression_id
        samples = list((await s.scalars(select(PlaytimeSnapshot))).all())
        assert any(
            p.snapshot_at == claim.snapshot_at and p.playtime_forever == 110 for p in samples
        )
        assert all(p.playtime_forever != 80 for p in samples)


async def test_retention_preserves_maximum_beyond_365_days(db_factory, account_generations):
    from hyperion.sync.service import claim_job, enqueue_sync
    from hyperion.sync.worker import _import_stages

    old = AT - timedelta(days=400)
    await imported(db_factory, account_generations[101], 100, old)
    async with db_factory.begin() as s:
        s.add(
            PlaytimeSnapshot(
                steam_id=101, app_id=730, playtime_forever=50, snapshot_at=old - timedelta(days=1)
            )
        )
        await enqueue_sync(s, 101, uuid4(), AT, expected_auth_generation=account_generations[101])
        claim = await claim_job(s, "d4-retention", AT)
    await _import_stages(claim, LibraryProvider(90), db_factory, lambda: AT, None)
    async with db_factory() as s:
        samples = list((await s.scalars(select(PlaytimeSnapshot))).all())
        assert sum(p.snapshot_at < AT - timedelta(days=365) for p in samples) == 1
        assert any(p.playtime_forever == 100 and p.snapshot_at == old for p in samples)
        assert (await s.get(OwnedGame, (101, 730))).playtime_forever == 90
    await imported(db_factory, account_generations[101], 100, AT + timedelta(days=1))
    async with db_factory() as s:
        assert list((await s.scalars(select(ActivityObservation))).all()) == []


async def test_observation_highwater_and_tenant_generation_fence(
    db_factory, account_generations, saved_run_factory
):
    from hyperion.data_versions import AccountChanged
    from hyperion.models.recommendation_event import RecommendationObservationLink
    from hyperion.recommendation_events.service import record_sync_observations

    other = await saved_run_factory(steam_id=202, now=AT - timedelta(hours=1))
    await imported(db_factory, account_generations[101], 100, AT - timedelta(days=1))
    prior_job = uuid4()
    async with db_factory.begin() as s:
        s.add(
            ActivityObservation(
                steam_id=101,
                auth_generation=account_generations[101],
                source_job_id=prior_job,
                app_id=730,
                kind="playtime_increased",
                before_value=100,
                after_value=120,
                observed_at=AT - timedelta(hours=2),
            )
        )
    await imported(db_factory, account_generations[101], 110, AT)
    job = uuid4()
    await imported(db_factory, account_generations[101], 130, AT + timedelta(hours=1), job)
    async with db_factory.begin() as s:
        assert (
            await record_sync_observations(
                s, 101, job, expected_auth_generation=account_generations[101]
            )
            == 0
        )
    with pytest.raises(AccountChanged):
        async with db_factory.begin() as s:
            await record_sync_observations(s, 101, job, expected_auth_generation=uuid4())
    async with db_factory() as s:
        rows = list(
            (
                await s.scalars(
                    select(ActivityObservation).where(ActivityObservation.source_job_id == job)
                )
            ).all()
        )
        assert len(rows) == 1 and (rows[0].before_value, rows[0].after_value) == (120, 130)
        assert (
            list(
                (
                    await s.scalars(
                        select(RecommendationObservationLink).where(
                            RecommendationObservationLink.impression_id
                            == other.items[0].impression_id
                        )
                    )
                ).all()
            )
            == []
        )
