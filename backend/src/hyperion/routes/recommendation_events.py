"""Strict session/incarnation-bound recommendation event endpoints."""

import logging
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.data_versions import AccountChanged, record_app_activity
from hyperion.db import get_session
from hyperion.observability.logging import operation_fields
from hyperion.recommendation_events.read_model import summarize_outcomes
from hyperion.recommendation_events.schemas import EventCreate, EventReceipt, RunOutcomeSummary
from hyperion.recommendation_events.service import record_event
from hyperion.routes.preferences import CorrectionRoute

router = APIRouter(tags=["recommendation-events"], route_class=CorrectionRoute)


@router.post("/recommend/runs/{run_id}/events", status_code=201)
async def create_event(
    run_id: UUID,
    body: EventCreate,
    response: Response,
    user: Annotated[CurrentUser, Depends(require_private_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> EventReceipt:
    try:
        result = await record_event(
            session,
            user.steam_id,
            run_id,
            body,
            datetime.now(UTC),
            expected_auth_generation=user.auth_generation,
        )
        await session.commit()
        logging.getLogger(__name__).info(
            "event.complete",
            extra=operation_fields(
                steam_id=user.steam_id,
                operation_id=str(body.event_id),
                run_id=str(run_id),
                event_replay=not result.created,
                terminal_status="succeeded",
            ),
        )
        response.status_code = 201 if result.created else 200
        return result.receipt
    except AccountChanged:
        raise HTTPException(409, detail={"code": "account_context_changed"}) from None


@router.get("/recommend/runs/{run_id}/events")
async def read_events(
    run_id: UUID,
    user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RunOutcomeSummary:
    try:
        result = await summarize_outcomes(
            session, user.steam_id, run_id, expected_auth_generation=user.auth_generation
        )
        await record_app_activity(
            session, user.steam_id, datetime.now(UTC), expected_auth_generation=user.auth_generation
        )
        await session.commit()
        return result
    except AccountChanged:
        raise HTTPException(409, detail={"code": "account_context_changed"}) from None
