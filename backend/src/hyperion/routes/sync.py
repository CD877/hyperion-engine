"""Session-owned durable sync API; captured context precedes CSRF."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.data_versions import AccountChanged, record_app_activity
from hyperion.db import get_session
from hyperion.private_api_contract import SyncAccepted, SyncCreate, SyncStatusOut
from hyperion.security.ratelimit import rate_limit
from hyperion.sync.service import enqueue_sync, get_sync_status

router = APIRouter(tags=["sync"])


@router.get(
    "/sync/status",
    response_model=SyncStatusOut,
    dependencies=[Depends(rate_limit("sync_status", limit=60, window_s=60))],
)
async def sync_status(
    current_user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SyncStatusOut:
    try:
        return await get_sync_status(
            session,
            current_user.steam_id,
            datetime.now(UTC),
            expected_auth_generation=current_user.auth_generation,
        )
    except AccountChanged:
        raise HTTPException(409, detail={"code": "account_context_changed"}) from None


@router.post(
    "/sync",
    status_code=202,
    response_model=SyncAccepted,
    dependencies=[Depends(rate_limit("sync_create", limit=10, window_s=60))],
)
async def sync_create(
    body: SyncCreate,
    current_user: Annotated[CurrentUser, Depends(require_private_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SyncAccepted:
    now = datetime.now(UTC)
    try:
        result = await enqueue_sync(
            session,
            current_user.steam_id,
            body.request_id,
            now,
            expected_auth_generation=current_user.auth_generation,
        )
        await record_app_activity(
            session,
            current_user.steam_id,
            now,
            expected_auth_generation=current_user.auth_generation,
        )
        await session.commit()
        return result
    except AccountChanged:
        await session.rollback()
        raise HTTPException(409, detail={"code": "account_context_changed"}) from None
