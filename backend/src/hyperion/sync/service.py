"""Short durable job transactions; never performs provider I/O."""

from datetime import datetime, timedelta
from typing import Literal, cast
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.models import User
from hyperion.data_versions import AccountChanged, get_catalog_version, lock_account
from hyperion.models.data_version import UserDataVersion
from hyperion.models.profile_snapshot import ProfileSnapshotRow
from hyperion.models.sync_job import SyncJob, SyncRequest
from hyperion.private_api_contract import (
    StageOut,
    SyncAccepted,
    SyncStage,
    SyncStatus,
    SyncStatusOut,
    VersionsOut,
)
from hyperion.sync.schemas import ClaimedJob

LEASE_SECONDS = 120
STAGES: tuple[SyncStage, ...] = ("library", "recent", "achievements", "profile")


async def enqueue_sync(
    session: AsyncSession,
    steam_id: int,
    request_id: UUID,
    now: datetime,
    *,
    expected_auth_generation: UUID,
) -> SyncAccepted:
    await lock_account(session, steam_id, expected_auth_generation)
    alias = await session.get(SyncRequest, (steam_id, request_id))
    if alias is not None:
        job = await session.get(SyncJob, alias.job_id)
        assert job is not None
        return SyncAccepted(job_id=job.id, status=cast(SyncStatus, job.status), coalesced=True)
    job = await session.scalar(
        select(SyncJob).where(
            SyncJob.steam_id == steam_id,
            SyncJob.auth_generation == expected_auth_generation,
            SyncJob.status.in_(("queued", "running")),
        )
    )
    coalesced = job is not None
    if job is None:
        # Preserve last-good stage timestamps across subsequent cycles.
        prior = await session.scalar(
            select(SyncJob)
            .where(
                SyncJob.steam_id == steam_id, SyncJob.auth_generation == expected_auth_generation
            )
            .order_by(SyncJob.requested_at.desc())
            .limit(1)
        )
        stages = {}
        if prior is not None:
            for stage in STAGES:
                previous = StageOut.model_validate(prior.stage_checkpoints.get(stage, {}))
                stages[stage] = StageOut(last_success_at=previous.last_success_at).model_dump(
                    mode="json"
                )
        job = SyncJob(
            steam_id=steam_id,
            auth_generation=expected_auth_generation,
            status="queued",
            requested_at=now,
            snapshot_at=now,
            available_at=now,
            stage_checkpoints=stages,
            achievement_checkpoint={},
            attempt_count=0,
        )
        session.add(job)
        await session.flush()
    session.add(
        SyncRequest(
            steam_id=steam_id,
            auth_generation=expected_auth_generation,
            request_id=request_id,
            job_id=job.id,
            requested_at=now,
        )
    )
    await session.flush()
    return SyncAccepted(job_id=job.id, status=cast(SyncStatus, job.status), coalesced=coalesced)


async def claim_job(session: AsyncSession, worker_id: str, now: datetime) -> ClaimedJob | None:
    del worker_id  # lease token, rather than a worker name, grants write authority
    job = await session.scalar(
        select(SyncJob)
        .join(
            User,
            and_(
                User.steam_id == SyncJob.steam_id, User.auth_generation == SyncJob.auth_generation
            ),
        )
        .where(
            or_(
                and_(SyncJob.status == "queued", SyncJob.available_at <= now),
                and_(SyncJob.status == "running", SyncJob.lease_until < now),
            )
        )
        .order_by(
            # Library work before achievement-only continuations, then fair due ordering.
            func.coalesce(
                SyncJob.stage_checkpoints["library"]["status"].astext == "succeeded", False
            ),
            SyncJob.available_at,
            SyncJob.requested_at,
        )
        .with_for_update(skip_locked=True, of=SyncJob)
        .limit(1)
    )
    if job is None:
        return None
    from hyperion.privacy.journal import check_generation

    await check_generation(job.auth_generation)
    job.status = "running"
    job.started_at = job.started_at or now
    job.lease_token = uuid4()
    job.lease_until = now + timedelta(seconds=LEASE_SECONDS)
    job.attempt_count += 1
    await session.flush()
    return ClaimedJob(job.id, job.steam_id, job.auth_generation, job.lease_token, job.snapshot_at)


async def locked_job(
    session: AsyncSession, job_id: UUID, lease_token: UUID, now: datetime
) -> SyncJob | None:
    identity = (
        await session.execute(
            select(SyncJob.steam_id, SyncJob.auth_generation).where(SyncJob.id == job_id)
        )
    ).first()
    if identity is None:
        return None
    try:
        await lock_account(session, identity.steam_id, identity.auth_generation)
    except AccountChanged:
        return None
    job = await session.scalar(
        select(SyncJob)
        .where(SyncJob.id == job_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        job is None
        or job.status != "running"
        or job.lease_token != lease_token
        or job.lease_until is None
        or job.lease_until <= now
    ):
        return None
    return job


async def heartbeat(session: AsyncSession, job_id: UUID, lease_token: UUID, now: datetime) -> bool:
    job = await locked_job(session, job_id, lease_token, now)
    if job is None:
        return False
    job.lease_until = now + timedelta(seconds=LEASE_SECONDS)
    return True


async def complete_stage(
    session: AsyncSession,
    job_id: UUID,
    lease_token: UUID,
    stage: str,
    result: StageOut,
    *,
    now: datetime,
) -> bool:
    job = await locked_job(session, job_id, lease_token, now)
    if job is None:
        return False
    checkpoints = dict(job.stage_checkpoints)
    checkpoints[stage] = result.model_dump(mode="json")
    job.stage_checkpoints = checkpoints
    await session.flush()
    return True


async def get_sync_status(
    session: AsyncSession, steam_id: int, now: datetime, *, expected_auth_generation: UUID
) -> SyncStatusOut:
    # Read path deliberately never records authenticated app activity.
    user = await session.get(User, steam_id, populate_existing=True)
    if user is None or user.auth_generation != expected_auth_generation:
        raise AccountChanged("account_changed")
    job = await session.scalar(
        select(SyncJob)
        .where(SyncJob.steam_id == steam_id, SyncJob.auth_generation == expected_auth_generation)
        .order_by(SyncJob.requested_at.desc())
        .limit(1)
    )
    snapshot = await session.scalar(
        select(ProfileSnapshotRow)
        .where(
            ProfileSnapshotRow.steam_id == steam_id,
            ProfileSnapshotRow.auth_generation == expected_auth_generation,
        )
        .order_by(ProfileSnapshotRow.created_at.desc())
        .limit(1)
    )
    from hyperion.preferences.service import AccountContextChanged, get_preferences

    try:
        prefs = await get_preferences(
            session, steam_id, expected_auth_generation=expected_auth_generation
        )
    except AccountContextChanged:
        raise AccountChanged("account_changed") from None
    versions = await session.get(UserDataVersion, steam_id)
    catalog = await get_catalog_version(session)
    stages = {
        stage: StageOut.model_validate(job.stage_checkpoints.get(stage, {}) if job else {})
        for stage in STAGES
    }
    library_success = stages["library"].last_success_at
    from hyperion.catalog.encoder import verified_encoder_version
    from hyperion.profile.builder import BUILDER_VERSION
    from hyperion.profile.service import profile_cache_identity

    _, expected_profile_version = profile_cache_identity(
        auth_generation=expected_auth_generation,
        ingestion_revision=versions.ingestion_revision if versions else 0,
        catalog_version=catalog,
        builder_version=BUILDER_VERSION,
        as_of=now,
        declared_inputs=prefs,
        expected_encoder_version=verified_encoder_version(),
    )
    matching = await session.scalar(
        select(ProfileSnapshotRow).where(
            ProfileSnapshotRow.steam_id == steam_id,
            ProfileSnapshotRow.auth_generation == expected_auth_generation,
            ProfileSnapshotRow.profile_version == expected_profile_version,
        )
    )
    # A prior immutable snapshot may become eligible again after an artifact toggle.
    # Prefer its exact input identity; polling never builds or rewrites history.
    snapshot = matching or snapshot
    freshness = "missing"
    if snapshot:
        freshness = "fresh"
        if (
            library_success is None
            or not now - timedelta(hours=24) <= library_success <= now
            or snapshot.profile_version != expected_profile_version
        ):
            freshness = "partial" if library_success is None else "stale"
        elif job and (
            job.status in ("partial", "blocked", "failed")
            or any(stages[s].status in ("partial", "failed", "blocked") for s in STAGES)
        ):
            freshness = "partial"
    import logging

    from hyperion.observability.logging import operation_fields

    logging.getLogger(__name__).info(
        "sync.status",
        extra=operation_fields(
            steam_id=steam_id,
            operation_id=str(job.id) if job else None,
            job_id=str(job.id) if job else None,
            version_key=snapshot.profile_version if snapshot else None,
            terminal_status=job.status if job else "never_synced",
            freshness=freshness,
            error_category=job.error_code if job else None,
            oldest_job_age_seconds=max(0, (now - job.requested_at).total_seconds())
            if job
            else None,
            last_success_age_seconds=max(0, (now - library_success).total_seconds())
            if library_success
            else None,
        ),
    )
    return SyncStatusOut(
        status=cast(SyncStatus, job.status if job else "never_synced"),
        job_id=job.id if job else None,
        requested_at=job.requested_at if job else None,
        started_at=job.started_at if job else None,
        finished_at=job.finished_at if job else None,
        next_retry_at=job.available_at if job and job.status == "queued" else None,
        last_success_at=library_success,
        stages=stages,
        profile_version=snapshot.profile_version if snapshot else None,
        freshness=cast("LiteralFreshness", freshness),
        versions=VersionsOut(
            ingestion_revision=versions.ingestion_revision if versions else 0,
            preferences_revision=prefs.revision,
            declared_input_revision=prefs.declared_input_revision,
            state_revision=versions.state_revision if versions else 0,
            feedback_revision=versions.feedback_revision if versions else 0,
            catalog_version=catalog,
            profile_version=snapshot.profile_version if snapshot else None,
            builder_version=snapshot.builder_version if snapshot else None,
        ),
    )


LiteralFreshness = Literal["missing", "fresh", "stale", "partial"]


async def claim_specific_job(
    session: AsyncSession, job_id: UUID, worker_id: str, now: datetime
) -> ClaimedJob | None:
    del worker_id
    job = await session.scalar(
        select(SyncJob).where(SyncJob.id == job_id).with_for_update(skip_locked=True)
    )
    if job is None or not (
        (job.status == "queued" and job.available_at <= now)
        or (job.status == "running" and job.lease_until is not None and job.lease_until < now)
    ):
        return None
    from hyperion.privacy.journal import check_generation

    await check_generation(job.auth_generation)
    job.status = "running"
    job.started_at = job.started_at or now
    job.lease_token = uuid4()
    job.lease_until = now + timedelta(seconds=LEASE_SECONDS)
    job.attempt_count += 1
    return ClaimedJob(job.id, job.steam_id, job.auth_generation, job.lease_token, job.snapshot_at)


async def operational_summary(
    session: AsyncSession, now: datetime
) -> dict[str, int | float | None]:
    """Global bounded operational counts. A stalled job has an expired D1 lease."""
    from sqlalchemy import DateTime

    row = (
        await session.execute(
            select(
                *(
                    func.count().filter(SyncJob.status == status)
                    for status in ("queued", "running", "failed")
                ),
                func.count().filter(SyncJob.status == "running", SyncJob.lease_until < now),
                func.min(SyncJob.requested_at).filter(SyncJob.status == "queued"),
                func.max(
                    SyncJob.stage_checkpoints["library"]["last_success_at"].astext.cast(
                        DateTime(timezone=True)
                    )
                ),
                func.coalesce(func.sum(func.greatest(SyncJob.attempt_count - 1, 0)), 0),
            )
        )
    ).one()
    return {
        "queued": row[0],
        "running": row[1],
        "failed": row[2],
        "stalled": row[3],
        "oldest_queued_seconds": max(0, (now - row[4]).total_seconds()) if row[4] else None,
        "last_success_age_seconds": max(0, (now - row[5]).total_seconds()) if row[5] else None,
        "retry_count": row[6],
    }
