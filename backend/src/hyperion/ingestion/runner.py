"""Legacy command adapter over durable sync; no competing ingestion path."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from hyperion.auth.routes import _upsert_user
from hyperion.db import get_sessionmaker
from hyperion.ingestion.errors import IngestionError
from hyperion.sync.service import enqueue_sync, get_sync_status


@dataclass
class IngestionReport:
    snapshot_at: datetime
    game_count: int
    recent_count: int
    elapsed_ms: int
    job_id: UUID | None = None
    status: str = "queued"


@dataclass
class AchievementReport:
    games_processed: int
    achievement_rows: int
    pct_rows: int
    elapsed_ms: int
    attempted_count: int = 0
    succeeded_count: int = 0
    failed_count: int = 0
    status: str = "queued"


async def ingest_once(steam_id: int) -> IngestionReport:
    # The legacy adapter must not import the worker while its provider package loads.
    from hyperion.sync.worker import run_claimed_job

    start = time.monotonic()
    now = datetime.now(UTC)
    factory = get_sessionmaker()
    async with factory.begin() as session:
        generation = await _upsert_user(session, steam_id)
        accepted = await enqueue_sync(
            session, steam_id, uuid4(), now, expected_auth_generation=generation
        )
    # One bounded slice; queued continuations are completed by the regular worker.
    async with factory.begin() as session:
        # Claim exactly the CLI account job, never another account.
        from hyperion.sync.service import claim_specific_job

        job = await claim_specific_job(session, accepted.job_id, "cli", now)
    if job:
        await run_claimed_job(job)
    async with factory() as session:
        status = await get_sync_status(
            session, steam_id, datetime.now(UTC), expected_auth_generation=generation
        )
    if status.status in ("blocked", "failed"):
        raise IngestionError(
            "sync blocked; inspect GET /sync and retry after correcting configuration"
        )
    return IngestionReport(
        now,
        status.stages["library"].completed_count,
        status.stages["recent"].completed_count,
        int((time.monotonic() - start) * 1000),
        accepted.job_id,
        status.status,
    )


async def ingest_achievements(steam_id: int, top_n: int = 50) -> AchievementReport:
    # Compatibility parameter no longer limits lifetime eligibility.
    del top_n
    report = await ingest_once(steam_id)
    from typing import Any, cast

    from hyperion.models.sync_job import SyncJob

    async with get_sessionmaker()() as session:
        row = await session.get(SyncJob, report.job_id)
        assert row is not None
        checkpoint = cast(dict[str, Any], row.achievement_checkpoint)
    return AchievementReport(
        len(checkpoint.get("attempts", {})),
        int(checkpoint.get("achievement_rows", 0)),
        int(checkpoint.get("pct_rows", 0)),
        report.elapsed_ms,
        int(checkpoint.get("attempted_count", 0)),
        len(checkpoint.get("succeeded_ids", [])),
        int(checkpoint.get("failed_count", 0)),
        report.status,
    )
