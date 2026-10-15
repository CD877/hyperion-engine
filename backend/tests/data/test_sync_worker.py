from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from hyperion.ingestion.errors import ProviderUnavailable
from hyperion.ingestion.parsers import OwnedGameRow, PlayerSummaryRow
from hyperion.models.achievement_sync_coverage import AchievementSyncCoverage
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.models.sync_job import SyncJob
from hyperion.profile.contracts import ProfileBuildResult
from hyperion.profile.models import PlayerProfile
from hyperion.sync.service import claim_job, enqueue_sync, get_sync_status
from hyperion.sync.worker import run_claimed_job

NOW = datetime(2026, 10, 15, tzinfo=UTC)


class Provider:
    def __init__(self):
        self.attempts = []
        self.failed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def get_owned_games(self, user):
        return [OwnedGameRow(user, i, 100, 100, 0, 0, 0, None, f"App {i}") for i in range(1, 122)]

    async def get_player_summary(self, user):
        return PlayerSummaryRow(user, "Synthetic", "", "", None)

    async def get_recently_played(self, user):
        return {}

    async def get_player_achievements(self, user, app):
        self.attempts.append(app)
        if app == 1 and not self.failed:
            self.failed = True
            raise ProviderUnavailable("provider_unavailable")
        return []

    async def get_achievement_percentages(self, app):
        return []

    async def get_catalog_tags(self, app):
        return {}


async def build(session, user, **kwargs):
    return ProfileBuildResult(PlayerProfile(steam_id=user, computed_at=kwargs["as_of"]), (), ())


async def test_121_app_cycle_restart_is_fair_and_publishes_first_profile(
    db_factory, account_generations
):
    provider = Provider()
    async with db_factory.begin() as s:
        accepted = await enqueue_sync(
            s, 101, uuid4(), NOW, expected_auth_generation=account_generations[101]
        )

    async def process(at):
        async with db_factory.begin() as s:
            claim = await claim_job(s, "worker", at)
        assert claim
        await run_claimed_job(
            claim,
            lambda: provider,
            at,
            session_factory=db_factory,
            profile_builder=build,
            builder_version="synthetic-v1",
        )

    await process(NOW)
    assert len(provider.attempts) == 50
    async with db_factory() as s:
        status = await get_sync_status(
            s, 101, NOW, expected_auth_generation=account_generations[101]
        )
        assert status.profile_version is not None
        assert status.stages["profile"].status == "succeeded"
        assert status.stages["achievements"].status == "partial"
        assert status.stages["achievements"].completed_count == 49
        assert status.status == "queued"
    await process(NOW + timedelta(seconds=1))
    assert len(set(provider.attempts)) == 100
    await process(NOW + timedelta(seconds=31))
    # Failed app retried only after all 121 first attempts; successful apps aren't repeated.
    assert set(provider.attempts) == set(range(1, 122))
    assert provider.attempts.count(1) == 2
    assert all(provider.attempts.count(i) == 1 for i in range(2, 122))
    async with db_factory() as s:
        job = await s.get(SyncJob, accepted.job_id)
        assert job.status == "succeeded"
        assert job.achievement_checkpoint["attempted_count"] == 122
        assert job.stage_checkpoints["achievements"]["completed_count"] == 121
        assert len(list((await s.scalars(select(PlaytimeSnapshot))).all())) == 121
        assert len(list((await s.scalars(select(AchievementSyncCoverage))).all())) == 121


async def test_failed_recent_retains_last_good_and_generation_erasure_fences(
    db_factory, account_generations
):
    from sqlalchemy import delete

    from hyperion.auth.models import User
    from hyperion.models.owned_game import OwnedGame

    class LimitedProvider(Provider):
        async def get_owned_games(self, user):
            return [OwnedGameRow(user, 1, 120, 120, 0, 0, 0, None, "One")]

        async def get_recently_played(self, user):
            raise ProviderUnavailable("provider_unavailable")

    async with db_factory.begin() as s:
        s.add(OwnedGame(steam_id=101, app_id=1, playtime_forever=100, playtime_2weeks=45))
        accepted = await enqueue_sync(
            s, 101, uuid4(), NOW, expected_auth_generation=account_generations[101]
        )
    async with db_factory.begin() as s:
        claim = await claim_job(s, "worker", NOW)
    await run_claimed_job(
        claim,
        lambda: LimitedProvider(),
        NOW,
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        assert (await s.get(OwnedGame, (101, 1))).playtime_2weeks == 45
        job = await s.get(SyncJob, accepted.job_id)
        assert job.stage_checkpoints["library"]["status"] == "succeeded"
        assert job.stage_checkpoints["recent"]["last_success_at"] is None
    async with db_factory.begin() as s:
        await s.execute(delete(User).where(User.steam_id == 101))
        s.add(User(steam_id=101))
    # Erased generation cannot write to a newly created account, even with captured token.
    await run_claimed_job(
        claim,
        lambda: LimitedProvider(),
        NOW,
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        assert await s.get(SyncJob, accepted.job_id) is None


async def test_crash_after_fetch_has_no_partial_stage_and_reclaim_is_idempotent(
    db_factory, account_generations
):
    class WorkerDied(BaseException):
        pass

    async def crash(stage):
        if stage == "library":
            raise WorkerDied()

    class One(Provider):
        async def get_owned_games(self, user):
            return [OwnedGameRow(user, 1, 120, 120, 0, 0, 0, None, "One")]

    provider = One()
    async with db_factory.begin() as s:
        accepted = await enqueue_sync(
            s, 101, uuid4(), NOW, expected_auth_generation=account_generations[101]
        )
    async with db_factory.begin() as s:
        claim = await claim_job(s, "a", NOW)
    import pytest

    with pytest.raises(WorkerDied):
        await run_claimed_job(
            claim,
            lambda: provider,
            NOW,
            session_factory=db_factory,
            profile_builder=build,
            builder_version="synthetic-v1",
            after_fetch=crash,
        )
    async with db_factory() as s:
        assert not list((await s.scalars(select(PlaytimeSnapshot))).all())
    async with db_factory.begin() as s:
        replacement = await claim_job(s, "b", NOW + timedelta(seconds=121))
    assert replacement.lease_token != claim.lease_token
    await run_claimed_job(
        replacement,
        lambda: provider,
        NOW + timedelta(seconds=121),
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        assert len(list((await s.scalars(select(PlaytimeSnapshot))).all())) == 1
        assert (await s.get(SyncJob, accepted.job_id)).stage_checkpoints["library"][
            "status"
        ] == "succeeded"


async def test_scheduler_uses_real_activity_and_status_poll_cannot_reactivate(
    db_factory, account_generations, monkeypatch
):
    from hyperion.auth.models import User
    from hyperion.config import get_settings
    from hyperion.data_versions import record_app_activity
    from hyperion.sync.worker import scheduler_tick

    monkeypatch.setattr(get_settings(), "sync_scheduler_enabled", True)
    async with db_factory.begin() as s:
        (await s.get(User, 101)).last_active_at = NOW - timedelta(days=31)
        (await s.get(User, 202)).last_active_at = None
    async with db_factory.begin() as s:
        await get_sync_status(s, 101, NOW, expected_auth_generation=account_generations[101])
        assert await scheduler_tick(s, NOW) == 0
    async with db_factory.begin() as s:
        await record_app_activity(s, 101, NOW, expected_auth_generation=account_generations[101])
    async with db_factory.begin() as s:
        assert await scheduler_tick(s, NOW) == 1
    async with db_factory.begin() as s:
        assert await scheduler_tick(s, NOW) == 0


async def test_blocked_import_preserves_membership_and_profile_failure_is_separate(
    db_factory, account_generations
):
    from hyperion.ingestion.errors import ProviderBlocked
    from hyperion.ingestion.store import reconcile_library
    from hyperion.models.library_membership import CurrentLibraryMembership

    class Private(Provider):
        async def get_owned_games(self, user):
            raise ProviderBlocked("private_or_unavailable")

    async with db_factory.begin() as s:
        await reconcile_library(
            s,
            101,
            [OwnedGameRow(101, 1, 100, 100, 0, 0, 0, None, "One")],
            uuid4(),
            NOW - timedelta(days=1),
            expected_auth_generation=account_generations[101],
        )
        await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=account_generations[101])
    async with db_factory.begin() as s:
        claim = await claim_job(s, "a", NOW)

    async def broken(*args, **kwargs):
        raise ValueError("synthetic")

    await run_claimed_job(
        claim,
        lambda: Private(),
        NOW,
        session_factory=db_factory,
        profile_builder=broken,
        builder_version="bad-v1",
    )
    async with db_factory() as s:
        assert (await s.get(CurrentLibraryMembership, (101, 1))).present is True
        status = await get_sync_status(
            s, 101, NOW, expected_auth_generation=account_generations[101]
        )
        assert status.stages["library"].status == "blocked"
        assert status.stages["profile"].status == "partial"
        assert status.stages["profile"].error_code == "profile_build_failed"


async def test_subprocess_hard_exit_after_fetch_recovers_same_job_snapshot(
    db_factory, account_generations
):
    import asyncio
    import os
    import sys
    from pathlib import Path

    async with db_factory.begin() as s:
        accepted = await enqueue_sync(
            s, 101, uuid4(), NOW, expected_auth_generation=account_generations[101]
        )
    async with db_factory.begin() as s:
        claim = await claim_job(s, "subprocess", NOW)
    backend = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(backend / "src"))
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "tests.data.worker_probe",
        str(claim.job_id),
        str(claim.auth_generation),
        str(claim.lease_token),
        claim.snapshot_at.isoformat(),
        cwd=backend,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    assert process.returncode == 93, (stdout + stderr).decode(errors="replace")
    async with db_factory() as s:
        assert not list((await s.scalars(select(PlaytimeSnapshot))).all())
        assert (await s.get(SyncJob, accepted.job_id)).stage_checkpoints["library"][
            "status"
        ] == "running"
    async with db_factory.begin() as s:
        replacement = await claim_job(s, "replacement", NOW + timedelta(seconds=121))
    assert replacement.job_id == claim.job_id and replacement.lease_token != claim.lease_token
    await run_claimed_job(
        replacement,
        lambda: Provider(),
        NOW + timedelta(seconds=121),
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        snapshots = list((await s.scalars(select(PlaytimeSnapshot))).all())
        assert len(snapshots) == 121
        assert {row.snapshot_at for row in snapshots} == {claim.snapshot_at}


async def test_failed_stage_backoff_is_not_bypassed_by_due_achievement_continuation(
    db_factory, account_generations
):
    class RecentFailure(Provider):
        def __init__(self):
            super().__init__()
            self.recent_calls = 0

        async def get_recently_played(self, user):
            self.recent_calls += 1
            raise ProviderUnavailable("provider_unavailable")

    provider = RecentFailure()
    async with db_factory.begin() as s:
        await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=account_generations[101])
    for offset in (0, 1):
        at = NOW + timedelta(seconds=offset)
        async with db_factory.begin() as s:
            claim = await claim_job(s, "worker", at)
        assert claim
        await run_claimed_job(
            claim,
            lambda: provider,
            at,
            session_factory=db_factory,
            profile_builder=build,
            builder_version="synthetic-v1",
        )
    assert provider.recent_calls == 1
