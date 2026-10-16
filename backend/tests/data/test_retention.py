from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from hyperion.auth.models import User
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.privacy.retention import prune_expired_data


async def test_retention_reaches_expired_owner_after_many_empty_accounts(db_factory):
    now = datetime(2026, 10, 16, tzinfo=UTC)
    async with db_factory.begin() as db:
        db.add_all([User(steam_id=n) for n in range(1000, 1121)])
        await db.flush()
        db.add_all(
            [
                PlaytimeSnapshot(
                    steam_id=1120,
                    app_id=1,
                    snapshot_at=now - timedelta(days=500 + n),
                    playtime_forever=n,
                )
                for n in range(3)
            ]
        )
    async with db_factory.begin() as db:
        counts = await prune_expired_data(db, now)
    assert counts.get("playtime_snapshots") == 2
    async with db_factory() as db:
        assert list(await db.scalars(select(PlaytimeSnapshot.playtime_forever))) == [2]


async def test_retention_caps_each_batch_and_preserves_maximum_anchor(
    db_factory, account_generations
):
    from sqlalchemy import text

    async with db_factory.begin() as db:
        await db.execute(
            text("""INSERT INTO playtime_snapshots(
            steam_id,app_id,snapshot_at,playtime_forever)
        SELECT 101,730,'2020-01-01'::timestamptz + n * interval '1 day',n
        FROM generate_series(0,103) n""")
        )
    now = datetime(2026, 10, 16, tzinfo=UTC)
    async with db_factory.begin() as db:
        assert (await prune_expired_data(db, now))["playtime_snapshots"] == 100
    async with db_factory.begin() as db:
        assert (await prune_expired_data(db, now))["playtime_snapshots"] == 3
    async with db_factory() as db:
        assert list(await db.scalars(select(PlaytimeSnapshot.playtime_forever))) == [103]


async def test_retention_references_descendants_and_active_work(
    db_factory, account_generations, saved_run_factory
):
    from uuid import uuid4

    from sqlalchemy import text

    from hyperion.models.profile_snapshot import ProfileSnapshotRow
    from hyperion.models.recommendation_event import (
        ActivityObservation,
        RecommendationObservationLink,
    )
    from hyperion.models.recommendation_run import GenerationClaim
    from hyperion.models.sync_job import SyncJob, SyncRequest

    now = datetime(2027, 2, 16, tzinfo=UTC)
    run = await saved_run_factory(now=now - timedelta(days=100))
    common = dict(steam_id=101, auth_generation=account_generations[101])
    async with db_factory.begin() as db:
        referenced = await db.scalar(
            select(ProfileSnapshotRow).where(ProfileSnapshotRow.steam_id == 101)
        )
        old = ProfileSnapshotRow(
            **common,
            id=uuid4(),
            profile_version="old-unreferenced",
            builder_version="test",
            ingestion_revision=1,
            catalog_version="1",
            as_of=now,
            created_at=now - timedelta(days=40),
            profile={},
            provenance={},
        )
        newest = ProfileSnapshotRow(
            **common,
            id=uuid4(),
            profile_version="latest-old",
            builder_version="test",
            ingestion_revision=1,
            catalog_version="1",
            as_of=now,
            created_at=now + timedelta(days=1),
            profile={},
            provenance={},
        )
        terminal = SyncJob(
            **common,
            id=uuid4(),
            status="succeeded",
            snapshot_at=now,
            finished_at=now - timedelta(days=31),
        )
        active = SyncJob(
            **common,
            id=uuid4(),
            status="queued",
            snapshot_at=now,
            achievement_checkpoint={"pending_ids": [730]},
        )
        observation = ActivityObservation(
            **common,
            id=uuid4(),
            app_id=730,
            source_job_id=terminal.id,
            kind="playtime_increased",
            before_value=1,
            after_value=2,
            observed_at=now - timedelta(days=100),
        )
        failed = GenerationClaim(
            **common,
            normalized_key="expired-failure",
            lease_token=uuid4(),
            lease_until=now,
            status="failed",
            created_at=now - timedelta(days=31),
        )
        running = GenerationClaim(
            **common,
            normalized_key="active",
            lease_token=uuid4(),
            lease_until=now,
            status="running",
            created_at=now - timedelta(days=31),
        )
        db.add_all([old, newest, terminal, active, observation, failed, running])
        await db.flush()
        db.add(SyncRequest(**common, request_id=uuid4(), job_id=terminal.id))
        db.add(
            RecommendationObservationLink(
                **common,
                observation_id=observation.id,
                impression_id=run.items[0].impression_id,
                app_id=730,
                attribution_kind="temporal_association",
            )
        )
        ids = (old.id, newest.id, referenced.id, terminal.id, active.id, observation.id)
    # The linked observation is not selected until its expired run has been removed.
    async with db_factory.begin() as db:
        counts = await prune_expired_data(db, now)
        assert counts["recommendation_runs"] == 1
        assert counts["sync_jobs"] == 1
        assert counts["generation_claims"] == 1
        assert counts["profile_snapshots"] == 1
        assert await db.get(ActivityObservation, ids[5]) is not None
        assert await db.get(ProfileSnapshotRow, ids[2]) is not None
    async with db_factory.begin() as db:
        assert (await prune_expired_data(db, now))["activity_observations"] == 1
        assert await db.get(ProfileSnapshotRow, ids[1]) is not None
        assert await db.get(SyncJob, ids[4]) is not None
        for table in (
            "sync_requests",
            "recommendation_runs",
            "recommendation_impressions",
            "recommendation_observation_links",
            "recommendation_candidate_features",
        ):
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
        assert await db.scalar(text("SELECT count(*) FROM catalog_features")) == 1
