"""Caller-owned transactions; account lock serializes reports and revisions."""

import hashlib
import json
from contextlib import suppress
from datetime import UTC, datetime, timedelta, tzinfo
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.data_versions import get_data_versions, lock_account, record_app_activity
from hyperion.models.recommendation_event import (
    ActivityObservation,
    RecommendationEvent,
    RecommendationObservationLink,
)
from hyperion.models.recommendation_run import RecommendationImpression, RecommendationRun
from hyperion.preferences.service import get_preferences
from hyperion.recommendation_events.schemas import (
    ActiveDismissals,
    EventCreate,
    EventOut,
    EventReceipt,
    EventResult,
)
from hyperion.recommendation_runs.service import get_owned_impression, get_run

INTERACTIONS = frozenset({"impression_visible", "why_opened", "store_opened", "dismissed"})


def _hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def _utc(now: datetime) -> datetime:
    if now.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return now.astimezone(UTC)


def next_midnight(now: datetime, timezone: str | None) -> datetime:
    zone: tzinfo = UTC
    if timezone:
        with suppress(ZoneInfoNotFoundError, ValueError):
            zone = ZoneInfo(timezone)
    tomorrow = _utc(now).astimezone(zone).date() + timedelta(days=1)
    return datetime.combine(tomorrow, datetime.min.time(), tzinfo=zone).astimezone(UTC)


async def record_event(
    session: AsyncSession,
    steam_id: int,
    run_id: UUID,
    event_request: EventCreate,
    now: datetime,
    *,
    expected_auth_generation: UUID,
) -> EventResult:
    await lock_account(session, steam_id, expected_auth_generation)
    impression = await get_owned_impression(
        session,
        steam_id,
        run_id,
        event_request.impression_id,
        expected_auth_generation=expected_auth_generation,
    )
    if impression is None:
        raise HTTPException(404, detail={"code": "no_saved_impression"})
    now = _utc(now)
    payload = {"run_id": str(run_id), **event_request.model_dump(mode="json", exclude={"event_id"})}
    digest = _hash(payload)
    existing = await session.get(RecommendationEvent, (steam_id, event_request.event_id))
    if existing is not None:
        if existing.payload_hash != digest:
            raise HTTPException(409, detail={"code": "event_conflict"})
        return EventResult(
            EventReceipt(
                event_id=existing.event_id,
                recorded_at=existing.recorded_at,
                expires_at=existing.expires_at,
            ),
            False,
        )
    expiry = None
    if event_request.scope == "until_tomorrow":
        preferences = await get_preferences(
            session, steam_id, expected_auth_generation=expected_auth_generation
        )
        expiry = next_midnight(now, preferences.timezone)
    source = "client_interaction" if event_request.kind in INTERACTIONS else "user_report"
    created = await session.scalar(
        insert(RecommendationEvent)
        .values(
            steam_id=steam_id,
            auth_generation=expected_auth_generation,
            event_id=event_request.event_id,
            run_id=run_id,
            impression_id=impression.id,
            kind=event_request.kind,
            source=source,
            payload_hash=digest,
            note=event_request.note,
            reason=event_request.reason,
            scope=event_request.scope,
            recorded_at=now,
            expires_at=expiry,
        )
        .on_conflict_do_nothing(index_elements=["steam_id", "event_id"])
        .returning(RecommendationEvent.event_id)
    )
    if created is None:
        # Account locking serializes legitimate writers; retain a conditional SQL
        # insert so database uniqueness remains the final replay boundary.
        existing = await session.get(
            RecommendationEvent, (steam_id, event_request.event_id), populate_existing=True
        )
        if existing is None or existing.payload_hash != digest:
            raise HTTPException(409, detail={"code": "event_conflict"})
        return EventResult(
            EventReceipt(
                event_id=existing.event_id,
                recorded_at=existing.recorded_at,
                expires_at=existing.expires_at,
            ),
            False,
        )
    versions = await get_data_versions(
        session, steam_id, expected_auth_generation=expected_auth_generation
    )
    if source == "user_report":
        versions.feedback_revision += 1
    if event_request.scope == "until_tomorrow":
        versions.state_revision += 1
    await record_app_activity(
        session, steam_id, now, expected_auth_generation=expected_auth_generation
    )
    await session.flush()
    return EventResult(
        EventReceipt(event_id=event_request.event_id, recorded_at=now, expires_at=expiry), True
    )


async def require_run(session: AsyncSession, steam_id: int, run_id: UUID, generation: UUID) -> None:
    await lock_account(session, steam_id, generation)
    if await get_run(session, steam_id, run_id, expected_auth_generation=generation) is None:
        raise HTTPException(404, detail={"code": "no_saved_run"})


async def list_run_events(
    session: AsyncSession, steam_id: int, run_id: UUID, *, expected_auth_generation: UUID
) -> list[EventOut]:
    await require_run(session, steam_id, run_id, expected_auth_generation)
    rows = await session.execute(
        select(RecommendationEvent, RecommendationImpression.app_id)
        .join(
            RecommendationImpression,
            RecommendationImpression.id == RecommendationEvent.impression_id,
        )
        .where(
            RecommendationEvent.steam_id == steam_id,
            RecommendationEvent.auth_generation == expected_auth_generation,
            RecommendationEvent.run_id == run_id,
        )
        .order_by(RecommendationEvent.recorded_at, RecommendationEvent.event_id)
    )
    return [
        EventOut.model_validate(
            {
                "app_id": app_id,
                **{key: getattr(event, key) for key in EventOut.model_fields if key != "app_id"},
            }
        )
        for event, app_id in rows
    ]


async def get_active_dismissals(
    session: AsyncSession,
    steam_id: int,
    now: datetime,
    *,
    expected_auth_generation: UUID,
    read: bool = False,
) -> ActiveDismissals:
    await lock_account(session, steam_id, expected_auth_generation, read=read)
    rows = list(
        (
            await session.execute(
                select(
                    RecommendationImpression.app_id,
                    RecommendationEvent.expires_at,
                    RecommendationEvent.event_id,
                )
                .join(
                    RecommendationEvent,
                    RecommendationEvent.impression_id == RecommendationImpression.id,
                )
                .where(
                    RecommendationEvent.steam_id == steam_id,
                    RecommendationEvent.auth_generation == expected_auth_generation,
                    RecommendationEvent.scope == "until_tomorrow",
                    RecommendationEvent.expires_at > _utc(now),
                )
            )
        ).all()
    )
    # Canonical compact JSON sorted triples; expiry is UTC ISO8601. Empty is SHA256("[]").
    tuples = sorted((app, _utc(expiry).isoformat(), str(eid)) for app, expiry, eid in rows)
    return ActiveDismissals(frozenset(app for app, _, _ in rows), _hash(tuples))


async def record_sync_observations(
    session: AsyncSession, steam_id: int, job_id: UUID, *, expected_auth_generation: UUID
) -> int:
    """Link already flushed producer rows; never write or reinterpret an observation."""
    await lock_account(session, steam_id, expected_auth_generation)
    observations = (
        await session.scalars(
            select(ActivityObservation)
            .where(
                ActivityObservation.steam_id == steam_id,
                ActivityObservation.auth_generation == expected_auth_generation,
                ActivityObservation.source_job_id == job_id,
            )
            .order_by(ActivityObservation.id)
        )
    ).all()
    linked = 0
    for observation in observations:
        # Any existing presentation link makes same-job processing a no-op.
        if (
            await session.scalar(
                select(RecommendationObservationLink.observation_id)
                .where(RecommendationObservationLink.observation_id == observation.id)
                .limit(1)
            )
            is not None
        ):
            continue
        impression = await session.scalar(
            select(RecommendationImpression)
            .join(RecommendationRun, RecommendationRun.id == RecommendationImpression.run_id)
            .where(
                RecommendationImpression.steam_id == steam_id,
                RecommendationImpression.auth_generation == expected_auth_generation,
                RecommendationImpression.app_id == observation.app_id,
                RecommendationRun.created_at < observation.observed_at,
                RecommendationRun.created_at >= observation.observed_at - timedelta(days=30),
            )
            .order_by(
                RecommendationRun.created_at.desc(),
                RecommendationRun.id.desc(),
                RecommendationImpression.id.desc(),
            )
            .limit(1)
        )
        if impression is None:
            continue
        inserted = await session.scalar(
            insert(RecommendationObservationLink)
            .values(
                steam_id=steam_id,
                auth_generation=expected_auth_generation,
                observation_id=observation.id,
                impression_id=impression.id,
                app_id=observation.app_id,
                attribution_kind="temporal_association",
            )
            .on_conflict_do_nothing()
            .returning(RecommendationObservationLink.observation_id)
        )
        linked += int(inserted is not None)
    return linked
