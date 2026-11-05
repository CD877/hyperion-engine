"""Strict private saved-run HTTP routes with live envelopes on every success."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion import db
from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.recommendation_runs.application import envelope_for, save_run
from hyperion.recommendation_runs.schemas import RunCreate, RunEnvelope
from hyperion.recommendation_runs.service import get_current_run, get_run
from hyperion.routes.preferences import CorrectionRoute
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["recommendation-runs"], route_class=CorrectionRoute)


@router.post(
    "/recommend/runs",
    status_code=201,
    response_model=RunEnvelope,
    dependencies=[Depends(rate_limit("saved_runs_create", limit=60, window_s=60))],
)
async def create_run(
    body: RunCreate, response: Response, user: Annotated[CurrentUser, Depends(require_private_csrf)]
) -> RunEnvelope:
    result, envelope = await save_run(db.get_sessionmaker(), user, body)
    response.status_code = 201 if result.created else 200
    return envelope


@router.get(
    "/recommend/runs/current",
    response_model=RunEnvelope,
    dependencies=[Depends(rate_limit("saved_runs_read", limit=60, window_s=60))],
)
async def current_run(
    user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(db.get_session)],
) -> RunEnvelope:
    run = await get_current_run(
        session, user.steam_id, expected_auth_generation=user.auth_generation
    )
    if run is None:
        raise HTTPException(404, detail={"code": "no_saved_run"})
    return await envelope_for(session, user, run)


@router.get(
    "/recommend/runs/{run_id}",
    response_model=RunEnvelope,
    dependencies=[Depends(rate_limit("saved_runs_read", limit=60, window_s=60))],
)
async def historical_run(
    run_id: UUID,
    user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(db.get_session)],
) -> RunEnvelope:
    run = await get_run(
        session, user.steam_id, run_id, expected_auth_generation=user.auth_generation
    )
    if run is None:
        raise HTTPException(404, detail={"code": "no_saved_run"})
    return await envelope_for(session, user, run, quick_check=False)
