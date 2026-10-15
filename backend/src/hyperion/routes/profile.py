"""Observed evidence profile plus explicit history coverage."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context
from hyperion.auth.session import CurrentUser
from hyperion.data_versions import AccountChanged, record_app_activity
from hyperion.db import get_session
from hyperion.models.playtime_snapshot import PlaytimeSnapshot
from hyperion.private_api_contract import ProfileOut
from hyperion.profile.evidence import profile_evidence_out
from hyperion.profile.service import (
    InputsChanged,
    get_last_profile_snapshot,
    get_profile_affinity,
    get_profile_snapshot,
)
from hyperion.profile.snapshots import coverage_weeks, fetch_snapshots
from hyperion.security.ratelimit import rate_limit
from hyperion.sync.service import get_sync_status

router = APIRouter(tags=["profile"])


@router.get(
    "/profile",
    response_model=ProfileOut,
    dependencies=[Depends(rate_limit("profile", limit=30, window_s=60))],
)
async def profile(
    current_user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProfileOut:
    now = datetime.now(UTC)
    failed = False
    try:
        snapshot = await get_profile_snapshot(
            session,
            current_user.steam_id,
            now,
            expected_auth_generation=current_user.auth_generation,
        )
        status = await get_sync_status(
            session,
            current_user.steam_id,
            now,
            expected_auth_generation=current_user.auth_generation,
        )
        await session.commit()
    except AccountChanged:
        await session.rollback()
        raise HTTPException(409, detail={"code": "account_context_changed"}) from None
    except InputsChanged:
        await session.rollback()
        raise HTTPException(409, detail={"code": "inputs_changed", "retry_after": 1}) from None
    except Exception:
        await session.rollback()
        last_good = await get_last_profile_snapshot(
            session, current_user.steam_id, expected_auth_generation=current_user.auth_generation
        )
        if last_good is None:
            raise HTTPException(
                503, detail={"code": "profile_build_failed", "retry_after": 1}
            ) from None
        status = await get_sync_status(
            session,
            current_user.steam_id,
            now,
            expected_auth_generation=current_user.auth_generation,
        )
        snapshot = last_good
        failed = True
    try:
        affinity = await get_profile_affinity(
            session,
            current_user.steam_id,
            snapshot,
            expected_auth_generation=current_user.auth_generation,
        )
        await record_app_activity(
            session,
            current_user.steam_id,
            now,
            expected_auth_generation=current_user.auth_generation,
        )
        await session.commit()
    except AccountChanged:
        await session.rollback()
        raise HTTPException(409, detail={"code": "account_context_changed"}) from None
    return ProfileOut(
        steam_id=str(current_user.steam_id),
        computed_at=snapshot.profile.computed_at,
        profile_version=snapshot.profile_version,
        freshness="partial" if failed else status.freshness,
        evidence=profile_evidence_out(
            snapshot.profile, snapshot.profile_version, affinity=affinity
        ),
    )


@router.get(
    "/profile/snapshots/status",
    dependencies=[Depends(rate_limit("profile_snapshots", limit=30, window_s=60))],
)
async def snapshots_status(
    current_user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    rows = await fetch_snapshots(session, current_user.steam_id)
    count = await session.scalar(
        select(func.count())
        .select_from(PlaytimeSnapshot)
        .where(PlaytimeSnapshot.steam_id == current_user.steam_id)
    )
    return {"snapshot_count": count or 0, "coverage_weeks": coverage_weeks(rows)}
