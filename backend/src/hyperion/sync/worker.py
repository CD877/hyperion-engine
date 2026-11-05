"""Durable bounded sync slices. No SQL transaction spans provider requests."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, suppress
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any, Protocol, cast
from uuid import NAMESPACE_URL, uuid5

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.auth.models import User
from hyperion.catalog.schemas import steam_cover_url
from hyperion.catalog.store import publish_catalog_changes
from hyperion.config import get_settings
from hyperion.data_versions import AccountChanged, bump_ingestion_revision
from hyperion.db import get_sessionmaker
from hyperion.ingestion.client import SteamApiClient
from hyperion.ingestion.errors import ProviderBlocked, ProviderUnavailable, SteamApiError
from hyperion.ingestion.parsers import (
    AchievementPctRow,
    AchievementRow,
    OwnedGameRow,
    PlayerSummaryRow,
)
from hyperion.ingestion.store import (
    reconcile_library,
    upsert_achievement_pcts,
    upsert_achievements,
    write_ingestion,
)
from hyperion.models.achievement_sync_coverage import AchievementSyncCoverage
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.models.sync_job import SyncJob
from hyperion.observability.logging import operation_fields
from hyperion.private_api_contract import StageOut, SyncError
from hyperion.profile.service import Builder, current_membership, get_profile_snapshot
from hyperion.recommendation_events.service import record_sync_observations
from hyperion.sync.schemas import ClaimedJob
from hyperion.sync.service import STAGES, enqueue_sync, heartbeat, locked_job

log = logging.getLogger(__name__)
BACKOFF = (30, 120, 600)
SLICE_APPS = 50
# An owned app no public provider knows is asked again this long after the recorded miss.
METADATA_RECHECK = timedelta(days=30)
EXPECTED = (SteamApiError, httpx.HTTPError)


class Provider(Protocol):
    async def get_owned_games(self, steam_id: int) -> list[OwnedGameRow]: ...
    async def get_recently_played(self, steam_id: int) -> dict[int, int]: ...
    async def get_player_summary(self, steam_id: int) -> PlayerSummaryRow: ...
    async def get_player_achievements(self, steam_id: int, app_id: int) -> list[AchievementRow]: ...
    async def get_achievement_percentages(self, app_id: int) -> list[AchievementPctRow]: ...
    async def get_catalog_tags(self, app_id: int) -> dict[str, int]: ...


ProviderFactory = Callable[[], AbstractAsyncContextManager[Provider]]


def error_code(exc: Exception) -> SyncError:
    if isinstance(exc, ProviderBlocked):
        return "private_or_unavailable"
    if isinstance(exc, ProviderUnavailable):
        return "provider_unavailable"
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
        return "provider_rate_limited"
    if isinstance(exc, httpx.HTTPError):
        return "provider_unavailable"
    return "malformed_response"


def _stage(job: SyncJob, stage: str) -> StageOut:
    return StageOut.model_validate(job.stage_checkpoints.get(stage, {}))


def _set_stage(job: SyncJob, stage: str, result: StageOut) -> None:
    job.stage_checkpoints = {**job.stage_checkpoints, stage: result.model_dump(mode="json")}


async def _pulse(
    job: ClaimedJob, factory: async_sessionmaker[AsyncSession], clock: Callable[[], datetime]
) -> None:
    while True:
        await asyncio.sleep(20)
        async with factory.begin() as session:
            if not await heartbeat(session, job.job_id, job.lease_token, clock()):
                return


async def run_claimed_job(
    job: ClaimedJob,
    client_factory: ProviderFactory = SteamApiClient,
    now: datetime | None = None,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    profile_builder: Builder | None = None,
    builder_version: str | None = None,
    after_fetch: Callable[[str], Awaitable[None]] | None = None,
) -> None:
    factory = session_factory or get_sessionmaker()

    def clock() -> datetime:
        return now if now is not None else datetime.now(UTC)

    started = monotonic()
    pulse = asyncio.create_task(_pulse(job, factory, clock))
    try:
        if client_factory is SteamApiClient and not get_settings().steam_api_key.get_secret_value():
            async with factory.begin() as session:
                row = await locked_job(session, job.job_id, job.lease_token, clock())
                if row:
                    row.status = "blocked"
                    row.error_code = "credentials_unavailable"
                    row.finished_at = clock()
                    row.lease_until = None
                    for stage in ("library", "recent", "achievements"):
                        previous = _stage(row, stage)
                        _set_stage(
                            row,
                            stage,
                            StageOut(
                                status="blocked",
                                last_attempt_at=clock(),
                                last_success_at=previous.last_success_at,
                                error_code="credentials_unavailable",
                            ),
                        )
            # On-demand limited profile is available even without provider credentials.
            return
        async with client_factory() as client:
            await _import_stages(job, client, factory, clock, after_fetch)
            # Publish first value before ANY achievement/enrichment request starts.
            await _profile(job, factory, clock, profile_builder, builder_version)
            await _achievements(job, client, factory, clock)
            await _metadata(job, client, factory, clock)
            await _profile(job, factory, clock, profile_builder, builder_version)
            await _finish(job, factory, clock)
    except AccountChanged:
        return
    except Exception as exc:
        # Unexpected programming/DB errors fail the work unit, never masquerade as per-app coverage.
        log.error(
            "sync work unit failed",
            extra={"job_id": str(job.job_id), "error_class": type(exc).__name__},
        )
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row:
                failures = int(cast(int, row.stage_checkpoints.get("unexpected_failures", 0))) + 1
                row.stage_checkpoints = {**row.stage_checkpoints, "unexpected_failures": failures}
                row.status = "queued" if failures < 4 else "failed"
                row.available_at = clock() + timedelta(seconds=BACKOFF[min(failures - 1, 2)])
                row.error_code = "provider_unavailable"
                row.lease_token = None
                row.lease_until = None
                if row.status == "failed":
                    row.finished_at = clock()
        raise
    finally:
        pulse.cancel()
        with suppress(asyncio.CancelledError):
            await pulse
        # Outcome read happens after work transactions finish; telemetry cannot change the result.
        with suppress(Exception):
            async with factory() as outcome_session:
                outcome = await outcome_session.get(SyncJob, job.job_id)
                log.info(
                    "sync.slice",
                    extra=operation_fields(
                        steam_id=job.steam_id,
                        operation_id=str(job.job_id),
                        job_id=str(job.job_id),
                        duration_ms=int((monotonic() - started) * 1000),
                        terminal_status=outcome.status if outcome else "account_changed",
                        error_category=outcome.error_code if outcome else "account_changed",
                        retry_count=max(0, outcome.attempt_count - 1) if outcome else 0,
                    ),
                )


async def _import_stages(
    job: ClaimedJob,
    client: Provider,
    factory: async_sessionmaker[AsyncSession],
    clock: Callable[[], datetime],
    after_fetch: Callable[[str], Awaitable[None]] | None,
) -> None:
    for stage in ("library", "recent"):
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row is None:
                return
            previous = _stage(row, stage)
            retry_at = cast(dict[str, str], row.stage_checkpoints.get("work_retry_at", {}))
            if stage in retry_at and datetime.fromisoformat(retry_at[stage]) > clock():
                continue
            if previous.status in ("succeeded", "blocked") or (
                previous.status == "failed"
                and int(
                    cast(dict[str, Any], row.stage_checkpoints.get("work_attempts", {})).get(
                        stage, 0
                    )
                )
                >= 4
            ):
                continue
            _set_stage(
                row,
                stage,
                previous.model_copy(update={"status": "running", "last_attempt_at": clock()}),
            )
        try:
            if stage == "library":
                owned = await client.get_owned_games(job.steam_id)
                summary = await client.get_player_summary(job.steam_id)
                if summary.steam_id != job.steam_id or any(
                    g.steam_id != job.steam_id for g in owned
                ):
                    raise SteamApiError("mismatched ingestion identity")
            else:
                recent = await client.get_recently_played(job.steam_id)
            if after_fetch:
                await after_fetch(stage)
        except EXPECTED as exc:
            async with factory.begin() as session:
                row = await locked_job(session, job.job_id, job.lease_token, clock())
                if row is None:
                    return
                attempts = dict(
                    cast(dict[str, int], row.stage_checkpoints.get("work_attempts", {}))
                )
                attempts[stage] = attempts.get(stage, 0) + 1
                retry_at = dict(
                    cast(dict[str, str], row.stage_checkpoints.get("work_retry_at", {}))
                )
                retry_at[stage] = (
                    clock() + timedelta(seconds=BACKOFF[min(attempts[stage] - 1, 2)])
                ).isoformat()
                row.stage_checkpoints = {
                    **row.stage_checkpoints,
                    "work_attempts": attempts,
                    "work_retry_at": retry_at,
                }
                _set_stage(
                    row,
                    stage,
                    StageOut(
                        status="blocked" if isinstance(exc, ProviderBlocked) else "failed",
                        last_attempt_at=clock(),
                        last_success_at=previous.last_success_at,
                        error_code=error_code(exc),
                    ),
                )
            continue
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row is None:
                return
            if stage == "library":
                prior_membership = await current_membership(
                    session, job.steam_id, job.auth_generation
                )
                # Anchors may cover only one app. Their timestamp must not reset
                # another app's weekly coverage; keep due samples at the job timestamp.
                last_snapshots = {
                    app_id: captured
                    for app_id, captured in (
                        await session.execute(
                            select(PlaytimeSnapshot.app_id, func.max(PlaytimeSnapshot.snapshot_at))
                            .where(
                                PlaytimeSnapshot.steam_id == job.steam_id,
                                PlaytimeSnapshot.app_id.in_([game.app_id for game in owned]),
                            )
                            .group_by(PlaytimeSnapshot.app_id)
                        )
                    ).all()
                }
                snapshot_app_ids = frozenset(
                    game.app_id
                    for game in owned
                    if game.app_id not in last_snapshots
                    or last_snapshots[game.app_id] <= job.snapshot_at - timedelta(days=7)
                )
                await reconcile_library(
                    session,
                    job.steam_id,
                    owned,
                    job.job_id,
                    clock(),
                    expected_auth_generation=job.auth_generation,
                )
                await write_ingestion(
                    session,
                    job.snapshot_at,
                    owned,
                    None,
                    summary,
                    write_snapshot=bool(snapshot_app_ids),
                    snapshot_app_ids=snapshot_app_ids,
                    steam_id=job.steam_id,
                )
                await record_sync_observations(
                    session,
                    job.steam_id,
                    job.job_id,
                    expected_auth_generation=job.auth_generation,
                )
                if prior_membership is not None and prior_membership != frozenset(
                    game.app_id for game in owned
                ):
                    await session.execute(
                        update(AchievementSyncCoverage)
                        .where(
                            AchievementSyncCoverage.steam_id == job.steam_id,
                            AchievementSyncCoverage.auth_generation == job.auth_generation,
                            AchievementSyncCoverage.app_id.in_([g.app_id for g in owned]),
                        )
                        .values(next_due_at=clock())
                    )
                # A row recorded as having no public metadata is re-asked only after
                # METADATA_RECHECK; a never-checked or long-ago-checked minimal row is due.
                minimal = list(
                    (
                        await session.scalars(
                            select(CatalogGame.app_id)
                            .where(
                                CatalogGame.app_id.in_([g.app_id for g in owned]),
                                CatalogGame.metadata_status == "minimal",
                                CatalogGame.metadata_checked_at.is_(None)
                                | (CatalogGame.metadata_checked_at <= clock() - METADATA_RECHECK),
                            )
                            .order_by(CatalogGame.app_id)
                        )
                    ).all()
                )
                row.stage_checkpoints = {
                    **row.stage_checkpoints,
                    "metadata_enrichment": {"pending_ids": minimal, "attempts": {}},
                }
                total = len(owned)
                # Retain one maximum imported-counter anchor per app beyond the
                # ordinary window. A regressed provider counter must not erase H.
                anchors = (
                    select(PlaytimeSnapshot.id)
                    .where(PlaytimeSnapshot.steam_id == job.steam_id)
                    .distinct(PlaytimeSnapshot.app_id)
                    .order_by(
                        PlaytimeSnapshot.app_id,
                        PlaytimeSnapshot.playtime_forever.desc(),
                        PlaytimeSnapshot.snapshot_at.desc(),
                        PlaytimeSnapshot.id.desc(),
                    )
                )
                await session.execute(
                    delete(PlaytimeSnapshot).where(
                        PlaytimeSnapshot.steam_id == job.steam_id,
                        PlaytimeSnapshot.snapshot_at < job.snapshot_at - timedelta(days=365),
                        PlaytimeSnapshot.id.not_in(anchors),
                    )
                )
            else:
                await write_ingestion(
                    session,
                    job.snapshot_at,
                    [],
                    recent,
                    None,
                    write_snapshot=False,
                    steam_id=job.steam_id,
                )
                total = len(recent)
            await bump_ingestion_revision(
                session, job.steam_id, expected_auth_generation=job.auth_generation
            )
            _set_stage(
                row,
                stage,
                StageOut(
                    status="succeeded",
                    last_attempt_at=clock(),
                    last_success_at=clock(),
                    completed_count=total,
                    total_count=total,
                ),
            )


async def _profile(
    job: ClaimedJob,
    factory: async_sessionmaker[AsyncSession],
    clock: Callable[[], datetime],
    builder: Builder | None,
    version: str | None,
) -> None:
    try:
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row is None:
                return
            await get_profile_snapshot(
                session,
                job.steam_id,
                clock(),
                expected_auth_generation=job.auth_generation,
                builder=builder,
                builder_version=version,
            )
            _set_stage(
                row,
                "profile",
                StageOut(
                    status="succeeded",
                    last_attempt_at=clock(),
                    last_success_at=clock(),
                    completed_count=1,
                    total_count=1,
                ),
            )
    except AccountChanged:
        raise
    except Exception as exc:
        log.warning(
            "profile build failed",
            extra={"job_id": str(job.job_id), "error_class": type(exc).__name__},
        )
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row:
                previous = _stage(row, "profile")
                _set_stage(
                    row,
                    "profile",
                    StageOut(
                        status="partial",
                        last_attempt_at=clock(),
                        last_success_at=previous.last_success_at,
                        error_code="profile_build_failed",
                    ),
                )


async def _achievements(
    job: ClaimedJob,
    client: Provider,
    factory: async_sessionmaker[AsyncSession],
    clock: Callable[[], datetime],
) -> None:
    async with factory.begin() as session:
        row = await locked_job(session, job.job_id, job.lease_token, clock())
        if row is None:
            return
        owned = await current_membership(session, job.steam_id, job.auth_generation)
        if owned is None:
            return
        for app_id in sorted(owned):
            await session.execute(
                insert(AchievementSyncCoverage)
                .values(steam_id=job.steam_id, auth_generation=job.auth_generation, app_id=app_id)
                .on_conflict_do_nothing()
            )
        checkpoint = dict(cast(dict[str, Any], row.achievement_checkpoint))
        attempted = dict(checkpoint.get("attempts", {}))
        success = set(checkpoint.get("succeeded_ids", []))
        due = list(
            (
                await session.scalars(
                    select(AchievementSyncCoverage)
                    .where(
                        AchievementSyncCoverage.steam_id == job.steam_id,
                        AchievementSyncCoverage.auth_generation == job.auth_generation,
                        AchievementSyncCoverage.app_id.in_(owned),
                        (
                            AchievementSyncCoverage.next_due_at.is_(None)
                            | (AchievementSyncCoverage.next_due_at <= clock())
                        ),
                    )
                    .order_by(
                        AchievementSyncCoverage.next_due_at.asc().nulls_first(),
                        AchievementSyncCoverage.last_attempt_at.asc().nulls_first(),
                        AchievementSyncCoverage.app_id,
                    )
                )
            ).all()
        )
        eligible = set(checkpoint.get("eligible_ids", [])) | {r.app_id for r in due}
        # Retain original eligibility for accurate whole-cycle totals; untouched work wins retries.
        eligible_due = [
            r for r in due if r.app_id not in success and attempted.get(str(r.app_id), 0) < 4
        ]
        eligible_due.sort(
            key=lambda r: (
                attempted.get(str(r.app_id), 0) > 0,
                r.next_due_at or datetime.min.replace(tzinfo=UTC),
                r.last_attempt_at or datetime.min.replace(tzinfo=UTC),
                r.app_id,
            )
        )
        apps = [r.app_id for r in eligible_due[:SLICE_APPS]]
        checkpoint.update(
            eligible_ids=sorted(eligible), attempts=attempted, succeeded_ids=sorted(success)
        )
        row.achievement_checkpoint = checkpoint
    for app_id in apps:
        failure: Exception | None = None
        try:
            achievements = await client.get_player_achievements(job.steam_id, app_id)
            if any(a.steam_id != job.steam_id or a.app_id != app_id for a in achievements):
                raise SteamApiError("mismatched achievement identity")
            # No achievement schema means no public percentages either. Steam answers that
            # request for such an app with an empty HTTP 403 (live 2026-10-27), which must
            # never be read as a private profile after the app itself answered "no stats".
            percentages = await client.get_achievement_percentages(app_id) if achievements else []
        except EXPECTED as exc:
            failure = exc
            achievements, percentages = [], []
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row is None:
                return
            coverage = await session.get(
                AchievementSyncCoverage, (job.steam_id, job.auth_generation, app_id)
            )
            assert coverage is not None
            checkpoint = dict(cast(dict[str, Any], row.achievement_checkpoint))
            attempts = dict(checkpoint.get("attempts", {}))
            count = int(attempts.get(str(app_id), 0)) + 1
            attempts[str(app_id)] = count
            succeeded = set(checkpoint.get("succeeded_ids", []))
            coverage.last_attempt_at = clock()
            coverage.attempt_count = count
            # A private profile refuses every app. One refusal while this job's other apps
            # answered is about that app (playtests do this), so nothing more can be had.
            app_refused = isinstance(failure, ProviderBlocked) and bool(succeeded - {app_id})
            if app_refused:
                coverage.next_due_at = clock() + timedelta(days=7)
                coverage.last_outcome = "app_unavailable"
                succeeded.add(app_id)
            elif failure is None:
                await upsert_achievements(session, achievements, observed_at=clock())
                await upsert_achievement_pcts(session, percentages, observed_at=clock())
                coverage.last_success_at = clock()
                coverage.next_due_at = clock() + timedelta(days=7)
                coverage.last_outcome = "succeeded" if achievements else "no_schema"
                succeeded.add(app_id)
                checkpoint["pct_rows"] = int(checkpoint.get("pct_rows", 0)) + len(percentages)
                checkpoint["achievement_rows"] = int(checkpoint.get("achievement_rows", 0)) + len(
                    achievements
                )
                checkpoint["achieved_rows"] = int(checkpoint.get("achieved_rows", 0)) + sum(
                    a.achieved for a in achievements
                )
                checkpoint["timestamped_rows"] = int(checkpoint.get("timestamped_rows", 0)) + sum(
                    a.achieved and a.unlock_time is not None for a in achievements
                )
                await bump_ingestion_revision(
                    session, job.steam_id, expected_auth_generation=job.auth_generation
                )
            else:
                coverage.last_outcome = error_code(failure)
                blocked = isinstance(failure, ProviderBlocked)
                if blocked:
                    attempts[str(app_id)] = 4
                coverage.next_due_at = (
                    clock() + timedelta(days=7)
                    if count >= 4 or blocked
                    else clock() + timedelta(seconds=BACKOFF[count - 1])
                )
            checkpoint.update(
                attempts=attempts,
                succeeded_ids=sorted(succeeded),
                attempted_count=int(checkpoint.get("attempted_count", 0)) + 1,
                failed_count=int(checkpoint.get("failed_count", 0))
                + int(failure is not None and not app_refused),
            )
            row.achievement_checkpoint = checkpoint
            previous = _stage(row, "achievements")
            total = len(checkpoint["eligible_ids"])
            done = len(succeeded) == total
            # A later app's success must not wipe the reason the stage is still partial.
            stage_error = (
                error_code(failure)
                if failure is not None and not app_refused
                else None
                if done
                else previous.error_code
            )
            _set_stage(
                row,
                "achievements",
                StageOut(
                    status="succeeded" if done else "partial",
                    last_attempt_at=clock(),
                    last_success_at=clock() if done else previous.last_success_at,
                    completed_count=len(succeeded),
                    total_count=total,
                    error_code=stage_error,
                ),
            )
    # Explicit successful empty eligibility is known no-data, not unknown.
    if not apps:
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row and not row.achievement_checkpoint.get("eligible_ids"):
                _set_stage(
                    row,
                    "achievements",
                    StageOut(status="succeeded", last_attempt_at=clock(), last_success_at=clock()),
                )


async def _metadata(
    job: ClaimedJob,
    client: Provider,
    factory: async_sessionmaker[AsyncSession],
    clock: Callable[[], datetime],
) -> None:
    async with factory.begin() as session:
        row = await locked_job(session, job.job_id, job.lease_token, clock())
        if row is None:
            return
        state = dict(cast(dict[str, Any], row.stage_checkpoints.get("metadata_enrichment", {})))
        pending = list(state.get("pending_ids", []))
        attempts = dict(state.get("attempts", {}))
        retry_at = state.get("retry_at", {})
        apps = [
            app
            for app in pending
            if attempts.get(str(app), 0) < 4
            and (str(app) not in retry_at or datetime.fromisoformat(retry_at[str(app)]) <= clock())
        ][:SLICE_APPS]
    for app_id in apps:
        tags: dict[str, int] = {}
        failure: Exception | None = None
        try:
            tags = await client.get_catalog_tags(app_id)
        except EXPECTED as exc:
            failure = exc
        async with factory.begin() as session:
            row = await locked_job(session, job.job_id, job.lease_token, clock())
            if row is None:
                return
            state = dict(cast(dict[str, Any], row.stage_checkpoints.get("metadata_enrichment", {})))
            pending = list(state.get("pending_ids", []))
            attempts = dict(state.get("attempts", {}))
            attempts[str(app_id)] = int(attempts.get(str(app_id), 0)) + 1
            retry_at = dict(state.get("retry_at", {}))
            errors = dict(state.get("errors", {}))
            enriched = list(state.get("enriched_ids", []))
            no_metadata = list(state.get("no_public_metadata_ids", []))
            if failure is not None:
                # A provider error is retried; an exhausted app stays pending and visible.
                errors[str(app_id)] = error_code(failure)
                retry_at[str(app_id)] = (
                    clock() + timedelta(seconds=BACKOFF[min(attempts[str(app_id)] - 1, 2)])
                ).isoformat()
            else:
                game = await session.get(CatalogGame, app_id)
                found: dict[str, Any] = tags or (dict(game.tags) if game is not None else {})
                if game is not None and found:
                    # The same publication as enrich-minimal: real public tags make the
                    # row ready, so no later job asks for it again.
                    changes: dict[str, object] = {
                        "tags": found,
                        "metadata_status": "ready",
                        "metadata_checked_at": clock(),
                        "metadata_outcome": None,
                    }
                    if not game.cover_url:
                        changes["cover_url"] = steam_cover_url(app_id)
                    await publish_catalog_changes(session, app_id, changes)
                    enriched.append(app_id)
                elif game is not None:
                    # No provider has public metadata (betas, playtests, delisted apps).
                    # Record that fact on the row and leave its tags, cover, status and
                    # catalog version untouched; it is asked again after METADATA_RECHECK.
                    await session.execute(
                        update(CatalogGame)
                        .where(CatalogGame.app_id == app_id)
                        .values(metadata_checked_at=clock(), metadata_outcome="no_public_metadata")
                    )
                    no_metadata.append(app_id)
                pending.remove(app_id)
                retry_at.pop(str(app_id), None)
                errors.pop(str(app_id), None)
            state.update(
                pending_ids=pending,
                attempts=attempts,
                retry_at=retry_at,
                errors=errors,
                enriched_ids=sorted(enriched),
                no_public_metadata_ids=sorted(no_metadata),
            )
            row.stage_checkpoints = {**row.stage_checkpoints, "metadata_enrichment": state}
    if apps:
        # Aggregate counts only: no app IDs next to an account.
        log.info(
            "sync.metadata_enrichment",
            extra={
                "job_id": str(job.job_id),
                "attempted": len(apps),
                "enriched": len(state.get("enriched_ids", [])),
                "no_public_metadata": len(state.get("no_public_metadata_ids", [])),
                "pending": len(state.get("pending_ids", [])),
            },
        )


async def _finish(
    job: ClaimedJob, factory: async_sessionmaker[AsyncSession], clock: Callable[[], datetime]
) -> None:
    async with factory.begin() as session:
        row = await locked_job(session, job.job_id, job.lease_token, clock())
        if row is None:
            return
        stages = {stage: _stage(row, stage) for stage in STAGES}
        checkpoints = cast(dict[str, Any], row.achievement_checkpoint)
        attempts = checkpoints.get("attempts", {})
        successes = set(checkpoints.get("succeeded_ids", []))
        remaining = [
            app
            for app in checkpoints.get("eligible_ids", [])
            if app not in successes and attempts.get(str(app), 0) < 4
        ]
        next_due = await session.scalar(
            select(AchievementSyncCoverage.next_due_at)
            .where(
                AchievementSyncCoverage.steam_id == job.steam_id,
                AchievementSyncCoverage.auth_generation == job.auth_generation,
                AchievementSyncCoverage.app_id.in_(remaining),
            )
            .order_by(AchievementSyncCoverage.next_due_at.asc().nulls_first())
            .limit(1)
        )
        work = cast(dict[str, int], row.stage_checkpoints.get("work_attempts", {}))
        retry_stages = [
            stage
            for stage in ("library", "recent")
            if _stage(row, stage).status == "failed" and work.get(stage, 0) < 4
        ]
        metadata = cast(dict[str, Any], row.stage_checkpoints.get("metadata_enrichment", {}))
        metadata_retry = any(
            metadata.get("attempts", {}).get(str(app), 0) < 4
            for app in metadata.get("pending_ids", [])
        )
        if remaining or retry_stages or metadata_retry:
            row.status = "queued"
            due_times = []
            if remaining:
                due_times.append(next_due or clock())
            if retry_stages:
                retry_at = cast(dict[str, str], row.stage_checkpoints.get("work_retry_at", {}))
                due_times.extend(datetime.fromisoformat(retry_at[stage]) for stage in retry_stages)
            if metadata_retry:
                due_times.extend(
                    datetime.fromisoformat(metadata["retry_at"][str(app)])
                    if str(app) in metadata.get("retry_at", {})
                    else clock()
                    for app in metadata.get("pending_ids", [])
                    if metadata.get("attempts", {}).get(str(app), 0) < 4
                )
            row.available_at = min(due_times)
        else:
            row.status = (
                "succeeded"
                if all(s.status == "succeeded" for s in stages.values())
                and not metadata.get("pending_ids")
                else ("blocked" if stages["library"].status == "blocked" else "partial")
            )
            row.finished_at = clock()
        # An enrichment app still pending after a provider error carries that error so a
        # partial job says why; stage errors keep precedence.
        stage_error = next((s.error_code for s in stages.values() if s.error_code), None)
        metadata_errors = cast(dict[str, SyncError], metadata.get("errors", {}))
        pending_error = next(
            (
                metadata_errors[str(app)]
                for app in metadata.get("pending_ids", [])
                if str(app) in metadata_errors
            ),
            None,
        )
        row.error_code = stage_error or pending_error
        row.lease_token = None
        row.lease_until = None


async def scheduler_tick(session: AsyncSession, now: datetime) -> int:
    if not get_settings().sync_scheduler_enabled:
        return 0
    users = (
        await session.scalars(
            select(User)
            .where(User.last_active_at >= now - timedelta(days=30))
            .order_by(User.steam_id)
        )
    ).all()
    count = 0
    for user in users:
        latest = await session.scalar(
            select(SyncJob.requested_at)
            .where(
                SyncJob.steam_id == user.steam_id, SyncJob.auth_generation == user.auth_generation
            )
            .order_by(SyncJob.requested_at.desc())
            .limit(1)
        )
        if latest is not None and latest > now - timedelta(days=1):
            continue
        await enqueue_sync(
            session,
            user.steam_id,
            uuid5(NAMESPACE_URL, f"hyperion:daily:{user.auth_generation}:{now.date()}"),
            now,
            expected_auth_generation=user.auth_generation,
        )
        count += 1
    return count
