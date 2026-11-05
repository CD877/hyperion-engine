from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from hyperion.ingestion.errors import ProviderUnavailable
from hyperion.ingestion.parsers import AchievementRow, OwnedGameRow, PlayerSummaryRow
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
        snapshots = list((await s.scalars(select(PlaytimeSnapshot))).all())
        assert len(snapshots) == 2
        assert {(row.app_id, row.snapshot_at, row.playtime_forever) for row in snapshots} == {
            (1, claim.snapshot_at, 120),
            (1, NOW + timedelta(seconds=121), 120),
        }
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
        # Nominal weekly job provenance and actual captured baseline are distinct.
        captured_at = NOW + timedelta(seconds=121)
        assert len(snapshots) == 242
        assert {(row.app_id, row.snapshot_at, row.playtime_forever) for row in snapshots} == {
            (app_id, at, 100) for app_id in range(1, 122) for at in (claim.snapshot_at, captured_at)
        }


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


async def test_ambiguous_empty_library_preserves_membership_before_explicit_zero(
    db_factory, account_generations
):
    from hyperion.ingestion.parsers import parse_owned_games
    from hyperion.ingestion.store import reconcile_library
    from hyperion.models.data_version import UserDataVersion
    from hyperion.models.library_membership import CurrentLibraryMembership

    class Ambiguous(Provider):
        explicit = False

        async def get_owned_games(self, user):
            return parse_owned_games(
                {"response": {"game_count": 0}} if self.explicit else {"response": {"games": []}},
                user,
            )

        async def get_player_achievements(self, user, app):
            return []

    provider = Ambiguous()
    generation = account_generations[101]
    async with db_factory.begin() as s:
        await reconcile_library(
            s,
            101,
            [OwnedGameRow(101, 1, 100, 100, 0, 0, 0, None, "One")],
            uuid4(),
            NOW - timedelta(days=2),
            expected_auth_generation=generation,
        )
        first = await enqueue_sync(
            s, 101, uuid4(), NOW - timedelta(days=2), expected_auth_generation=generation
        )
        old = await s.get(SyncJob, first.job_id)
        old.status = "succeeded"
        old.stage_checkpoints = {
            "library": {
                "status": "succeeded",
                "last_success_at": (NOW - timedelta(days=2)).isoformat(),
            }
        }
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
        revision = (await s.get(UserDataVersion, 101)).ownership_revision
    async with db_factory.begin() as s:
        claim = await claim_job(s, "worker", NOW)
    await run_claimed_job(
        claim,
        lambda: provider,
        NOW,
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        assert (await s.get(CurrentLibraryMembership, (101, 1))).present is True
        assert (await s.get(UserDataVersion, 101)).ownership_revision == revision
        row = await s.get(SyncJob, accepted.job_id)
        assert datetime.fromisoformat(
            row.stage_checkpoints["library"]["last_success_at"]
        ) == NOW - timedelta(days=2)
    provider.explicit = True
    async with db_factory.begin() as s:
        retry = await claim_job(s, "retry", NOW + timedelta(seconds=31))
    await run_claimed_job(
        retry,
        lambda: provider,
        NOW + timedelta(seconds=31),
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        assert (await s.get(CurrentLibraryMembership, (101, 1))).present is False


@pytest.mark.parametrize(
    "malformed_stats",
    [{}, {"success": True, "achievements": [{"apiname": "retained", "unlocktime": 0}]}],
)
async def test_malformed_achievements_keep_unlock_and_success_date_through_worker(
    db_factory, account_generations, malformed_stats
):
    from hyperion.ingestion.parsers import parse_player_achievements
    from hyperion.ingestion.store import reconcile_library
    from hyperion.models.player_unlock import PlayerUnlock

    class Malformed(Provider):
        async def get_owned_games(self, user):
            return [OwnedGameRow(user, 1, 100, 100, 0, 0, 0, None, "One")]

        async def get_player_achievements(self, user, app):
            return parse_player_achievements(
                {"playerstats": malformed_stats},
                user,
                app,
            )

    generation = account_generations[101]
    old = NOW - timedelta(days=2)
    async with db_factory.begin() as s:
        await reconcile_library(
            s,
            101,
            [OwnedGameRow(101, 1, 100, 100, 0, 0, 0, None, "One")],
            uuid4(),
            old,
            expected_auth_generation=generation,
        )
        s.add(
            PlayerUnlock(
                steam_id=101,
                source="steam",
                source_game_key="1",
                api_name="retained",
                achieved=True,
                unlock_time=old,
                updated_at=old,
            )
        )
        s.add(
            AchievementSyncCoverage(
                steam_id=101,
                auth_generation=generation,
                app_id=1,
                last_success_at=old,
                next_due_at=NOW,
            )
        )
        prior = await enqueue_sync(s, 101, uuid4(), old, expected_auth_generation=generation)
        row = await s.get(SyncJob, prior.job_id)
        row.status = "succeeded"
        row.stage_checkpoints = {
            "achievements": {"status": "succeeded", "last_success_at": old.isoformat()}
        }
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
    async with db_factory.begin() as s:
        claim = await claim_job(s, "worker", NOW)
    await run_claimed_job(
        claim,
        lambda: Malformed(),
        NOW,
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        unlock = await s.get(PlayerUnlock, (101, "steam", "1", "retained"))
        coverage = await s.get(AchievementSyncCoverage, (101, generation, 1))
        job = await s.get(SyncJob, accepted.job_id)
        assert unlock.achieved and unlock.updated_at == old
        assert coverage.last_success_at == old and coverage.last_outcome == "malformed_response"
        assert job.stage_checkpoints["achievements"]["completed_count"] == 0
        assert (
            datetime.fromisoformat(job.stage_checkpoints["achievements"]["last_success_at"]) == old
        )


async def test_two_121_app_cycles_with_material_library_change_reuse_public_cache(
    db_factory, account_generations, fake_redis
):
    import httpx

    from hyperion.ingestion.client import SteamApiClient
    from hyperion.sync.budget import ProviderBudget

    class Budget(ProviderBudget):
        async def acquire(self):
            pass

    clock = [NOW]
    public_calls = []

    async def handler(request):
        public_calls.append(request.url.params["gameid"])
        return httpx.Response(
            200,
            json={"achievementpercentages": {"achievements": [{"name": "public", "percent": 5}]}},
        )

    class CycleProvider(Provider):
        size = 121

        async def get_owned_games(self, user):
            return [
                OwnedGameRow(user, i, 100, 100, 0, 0, 0, None, f"App {i}")
                for i in range(1, self.size + 1)
            ]

        async def get_player_achievements(self, user, app):
            # Every app has an achievement schema here; public percentages are only
            # requested for apps that do (a no-schema answer asks for nothing more).
            await super().get_player_achievements(user, app)
            return [AchievementRow(user, app, "one", False, None)]

        async def get_achievement_percentages(self, app):
            return await public.get_achievement_percentages(app)

    provider = CycleProvider()
    generation = account_generations[101]
    async with SteamApiClient(
        _transport=httpx.MockTransport(handler), _budget=Budget(), _now=lambda: clock[0]
    ) as public:
        for cycle in range(2):
            base = NOW + timedelta(days=cycle)
            if cycle:
                # Genuine material membership change makes weekly coverage due early.
                provider.size = 122
                provider.attempts = []
                provider.failed = False
            async with db_factory.begin() as s:
                accepted = await enqueue_sync(
                    s, 101, uuid4(), base, expected_auth_generation=generation
                )
            for seconds in (0, 1, 31) if cycle == 0 else (0, 1, 31, 62):
                clock[0] = base + timedelta(seconds=seconds)
                async with db_factory.begin() as s:
                    claim = await claim_job(s, f"cycle-{cycle}", clock[0])
                assert claim
                await run_claimed_job(
                    claim,
                    lambda: provider,
                    clock[0],
                    session_factory=db_factory,
                    profile_builder=build,
                    builder_version="synthetic-v1",
                )
            async with db_factory() as s:
                row = await s.get(SyncJob, accepted.job_id)
                assert row.status == "succeeded"
                assert row.stage_checkpoints["achievements"]["completed_count"] == provider.size
                assert row.stage_checkpoints["achievements"]["total_count"] == provider.size
                assert row.achievement_checkpoint["attempted_count"] == provider.size + 1
            assert provider.attempts.count(1) == 2
            assert all(provider.attempts.count(i) == 1 for i in range(2, provider.size + 1))
    assert len(public_calls) == 122
    assert len(set(public_calls)) == 122


async def test_a_game_without_achievement_schema_completes_as_no_schema_without_a_percentages_call(
    db_factory, account_generations
):
    """Live 2026-10-27: 16 owned apps answered "Requested app has no stats" and then failed as
    private_or_unavailable because the public percentages endpoint returns an empty 403 for
    such an app. A no-schema answer completes the app and asks nothing more."""
    from hyperion.ingestion.parsers import parse_player_achievements
    from hyperion.ingestion.store import reconcile_library

    class NoSchema(Provider):
        async def get_owned_games(self, user):
            return [OwnedGameRow(user, 1, 100, 100, 0, 0, 0, None, "One")]

        async def get_player_achievements(self, user, app):
            return parse_player_achievements(
                {"playerstats": {"error": "Requested app has no stats", "success": False}},
                user,
                app,
            )

        async def get_achievement_percentages(self, app):
            raise AssertionError("no percentages request for a game without an achievement schema")

    generation = account_generations[101]
    async with db_factory.begin() as s:
        await reconcile_library(
            s,
            101,
            [OwnedGameRow(101, 1, 100, 100, 0, 0, 0, None, "One")],
            uuid4(),
            NOW - timedelta(days=2),
            expected_auth_generation=generation,
        )
        s.add(
            AchievementSyncCoverage(
                steam_id=101, auth_generation=generation, app_id=1, next_due_at=NOW
            )
        )
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
    async with db_factory.begin() as s:
        claim = await claim_job(s, "worker", NOW)
    await run_claimed_job(
        claim,
        lambda: NoSchema(),
        NOW,
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    async with db_factory() as s:
        coverage = await s.get(AchievementSyncCoverage, (101, generation, 1))
        job = await s.get(SyncJob, accepted.job_id)
        assert coverage.last_outcome == "no_schema" and coverage.last_success_at == NOW
        assert job.stage_checkpoints["achievements"]["status"] == "succeeded"
        assert job.stage_checkpoints["achievements"]["completed_count"] == 1
        assert job.stage_checkpoints["achievements"]["error_code"] is None


class OneAppRefuses(Provider):
    """Steam's 403 for a playtest (live 2026-11-04), or for every app on a private profile."""

    refused = (2,)

    async def get_owned_games(self, user):
        return [OwnedGameRow(user, i, 100, 100, 0, 0, 0, None, f"App {i}") for i in (1, 2, 3)]

    async def get_player_achievements(self, user, app):
        from hyperion.ingestion.errors import ProviderBlocked

        if app in self.refused:
            raise ProviderBlocked("private_or_unavailable")
        return []


async def _achievement_job(db_factory, generation, provider):
    from hyperion.ingestion.store import reconcile_library

    async with db_factory.begin() as s:
        await reconcile_library(
            s,
            101,
            await provider.get_owned_games(101),
            uuid4(),
            NOW - timedelta(days=2),
            expected_auth_generation=generation,
        )
        for app in (1, 2, 3):
            s.add(
                AchievementSyncCoverage(
                    steam_id=101, auth_generation=generation, app_id=app, next_due_at=NOW
                )
            )
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
    async with db_factory.begin() as s:
        claim = await claim_job(s, "worker", NOW)
    await run_claimed_job(
        claim,
        lambda: provider,
        NOW,
        session_factory=db_factory,
        profile_builder=build,
        builder_version="synthetic-v1",
    )
    return accepted.job_id


async def test_one_app_refusing_while_others_answer_does_not_mark_the_sync_partial(
    db_factory, account_generations
):
    generation = account_generations[101]
    job_id = await _achievement_job(db_factory, generation, OneAppRefuses())
    async with db_factory() as s:
        job = await s.get(SyncJob, job_id)
        coverage = await s.get(AchievementSyncCoverage, (101, generation, 2))
        stage = job.stage_checkpoints["achievements"]
        assert stage["status"] == "succeeded" and stage["error_code"] is None
        assert stage["completed_count"] == 3
        assert job.achievement_checkpoint["failed_count"] == 0
        assert coverage.last_outcome == "app_unavailable" and coverage.last_success_at is None
        assert coverage.next_due_at == NOW + timedelta(days=7)


async def test_a_private_profile_refusing_every_app_stays_partial_with_its_reason(
    db_factory, account_generations
):
    class AllRefuse(OneAppRefuses):
        refused = (1, 2, 3)

    generation = account_generations[101]
    job_id = await _achievement_job(db_factory, generation, AllRefuse())
    async with db_factory() as s:
        job = await s.get(SyncJob, job_id)
        stage = job.stage_checkpoints["achievements"]
        assert stage["status"] == "partial" and stage["error_code"] == "private_or_unavailable"
        assert stage["completed_count"] == 0


async def test_a_later_success_keeps_the_reason_a_stage_is_still_partial(
    db_factory, account_generations
):
    from hyperion.ingestion.errors import ProviderUnavailable as Unavailable

    class FirstAppDown(OneAppRefuses):
        async def get_player_achievements(self, user, app):
            if app == 1:
                raise Unavailable("provider_unavailable")
            return []

    generation = account_generations[101]
    job_id = await _achievement_job(db_factory, generation, FirstAppDown())
    async with db_factory() as s:
        job = await s.get(SyncJob, job_id)
        stage = job.stage_checkpoints["achievements"]
        assert stage["status"] == "partial" and stage["error_code"] == "provider_unavailable"


class NoMetadata(Provider):
    """One owned app that no public provider knows; every other stage succeeds cleanly."""

    def __init__(self):
        super().__init__()
        self.tag_calls = []

    async def get_owned_games(self, user):
        return [OwnedGameRow(user, 1, 100, 100, 0, 0, 0, None, "Open Beta Test")]

    async def get_player_achievements(self, user, app):
        return []

    async def get_catalog_tags(self, app):
        self.tag_calls.append(app)
        return {}


async def _run_job(db_factory, provider, generation, at):
    async with db_factory.begin() as s:
        accepted = await enqueue_sync(s, 101, uuid4(), at, expected_auth_generation=generation)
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
    async with db_factory() as s:
        return await s.get(SyncJob, accepted.job_id)


async def test_an_app_with_no_public_metadata_anywhere_is_terminal_and_the_job_succeeds(
    db_factory, account_generations
):
    """Live 2026-10-27: 14 owned betas, playtests and delisted apps have no SteamSpy tags and
    no store genres. A provider miss was retried like an outage, so every sync job ended
    partial forever. A miss everywhere is a recorded terminal outcome; nothing is invented."""
    from hyperion.data_versions import get_catalog_version
    from hyperion.ingestion.store import reconcile_library
    from hyperion.models.catalog_game import CatalogGame

    provider = NoMetadata()
    generation = account_generations[101]
    async with db_factory.begin() as s:
        await reconcile_library(
            s,
            101,
            [OwnedGameRow(101, 1, 100, 100, 0, 0, 0, None, "Open Beta Test")],
            uuid4(),
            NOW - timedelta(days=1),
            expected_auth_generation=generation,
        )
    async with db_factory() as s:
        original = await s.get(CatalogGame, 1)
        version = await get_catalog_version(s)

    job = await _run_job(db_factory, provider, generation, NOW)

    assert provider.tag_calls == [1]
    assert job.status == "succeeded" and job.error_code is None
    state = job.stage_checkpoints["metadata_enrichment"]
    assert state["pending_ids"] == [] and state["no_public_metadata_ids"] == [1]
    assert state["attempts"] == {"1": 1}
    async with db_factory() as s:
        game = await s.get(CatalogGame, 1)
        assert (game.metadata_status, game.tags, game.cover_url) == ("minimal", {}, "")
        assert game.metadata_outcome == "no_public_metadata"
        assert game.metadata_checked_at == NOW
        # The app's own metadata did not change: no catalog version bump, no row update.
        assert game.updated_at == original.updated_at
        assert await get_catalog_version(s) == version


async def test_a_no_public_metadata_app_is_rechecked_only_after_thirty_days(
    db_factory, account_generations
):
    provider = NoMetadata()
    generation = account_generations[101]

    for days in (0, 1, 29):
        job = await _run_job(db_factory, provider, generation, NOW + timedelta(days=days))
        assert job.status == "succeeded", days
        assert job.stage_checkpoints["metadata_enrichment"]["pending_ids"] == []
    assert provider.tag_calls == [1]

    job = await _run_job(db_factory, provider, generation, NOW + timedelta(days=30))

    assert provider.tag_calls == [1, 1]
    assert job.status == "succeeded"
    assert job.stage_checkpoints["metadata_enrichment"]["no_public_metadata_ids"] == [1]


async def test_public_tags_make_the_owned_row_ready_with_the_standard_cover(
    db_factory, account_generations
):
    from hyperion.catalog.schemas import steam_cover_url
    from hyperion.models.catalog_game import CatalogGame

    class Tagged(NoMetadata):
        async def get_catalog_tags(self, app):
            self.tag_calls.append(app)
            return {"Fighting": 9}

    provider = Tagged()
    generation = account_generations[101]

    job = await _run_job(db_factory, provider, generation, NOW)

    assert job.status == "succeeded"
    state = job.stage_checkpoints["metadata_enrichment"]
    assert state["enriched_ids"] == [1]
    assert state["pending_ids"] == [] and state["no_public_metadata_ids"] == []
    async with db_factory() as s:
        game = await s.get(CatalogGame, 1)
        assert (game.metadata_status, game.tags) == ("ready", {"Fighting": 9})
        assert game.cover_url == steam_cover_url(1)
        assert game.metadata_outcome is None and game.metadata_checked_at == NOW
    # A ready row is no longer a minimal identity, so the next job asks nothing for it.
    job = await _run_job(db_factory, provider, generation, NOW + timedelta(days=1))
    assert provider.tag_calls == [1]
    assert job.stage_checkpoints["metadata_enrichment"]["pending_ids"] == []


async def test_a_provider_error_during_enrichment_keeps_retrying_and_exhaustion_is_partial(
    db_factory, account_generations
):
    from hyperion.models.catalog_game import CatalogGame

    class Outage(NoMetadata):
        async def get_catalog_tags(self, app):
            self.tag_calls.append(app)
            raise ProviderUnavailable("provider_unavailable")

    provider = Outage()
    generation = account_generations[101]
    async with db_factory.begin() as s:
        accepted = await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)

    # 30/120/600 second backoff between the four attempts, like every other provider retry.
    for seconds in (0, 30, 150, 750):
        at = NOW + timedelta(seconds=seconds)
        async with db_factory.begin() as s:
            claim = await claim_job(s, "worker", at)
        assert claim, seconds
        await run_claimed_job(
            claim,
            lambda: provider,
            at,
            session_factory=db_factory,
            profile_builder=build,
            builder_version="synthetic-v1",
        )

    assert provider.tag_calls == [1, 1, 1, 1]
    async with db_factory() as s:
        job = await s.get(SyncJob, accepted.job_id)
        game = await s.get(CatalogGame, 1)
    assert job.status == "partial" and job.error_code == "provider_unavailable"
    state = job.stage_checkpoints["metadata_enrichment"]
    assert state["pending_ids"] == [1] and state["attempts"] == {"1": 4}
    assert state["errors"] == {"1": "provider_unavailable"}
    assert state["no_public_metadata_ids"] == [] and state["enriched_ids"] == []
    # An outage is not a miss: nothing is recorded against the app itself.
    assert game.metadata_status == "minimal"
    assert game.metadata_outcome is None and game.metadata_checked_at is None
