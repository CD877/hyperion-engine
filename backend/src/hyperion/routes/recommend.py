"""Legacy recommendation adapter; saved SQL success is the sole refresh charge."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["recommend"])


class RecommendRequest(BaseModel):
    mode: Literal["similar", "playstyle", "mood"]
    limit: int = Field(default=10, ge=1, le=20)


class NarrateRequest(BaseModel):
    """Legacy request accepted only to return explicit unavailable; facts are never trusted."""

    mode: Literal["similar", "playstyle", "mood"]
    game_name: str = Field(min_length=1, max_length=200)
    score: float = Field(ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list, max_length=10)
    explanation: dict[str, Any]


@router.post(
    "/recommend",
    dependencies=[Depends(rate_limit("recommend", limit=60, window_s=60))],
)
async def recommend(
    body: RecommendRequest,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    from uuid import uuid4

    from hyperion import db
    from hyperion.recommendation_runs.application import save_run, saved_content
    from hyperion.recommendation_runs.compatibility import recommendations
    from hyperion.recommendation_runs.schemas import RunCreate

    _, envelope = await save_run(
        db.get_sessionmaker(),
        current_user,
        RunCreate(request_id=uuid4(), mode=body.mode, force_refresh=True),
    )
    stored = await saved_content(session, current_user, envelope.run.run_id)
    return {
        "steam_id": str(current_user.steam_id),
        "mode": body.mode,
        "recommendations": await recommendations(session, stored, limit=body.limit),
    }


@router.post(
    "/recommend/narrate",
    # Tighter limit than /recommend — every call hits the Anthropic API.
    # 10/min lets a user click through ~all visible picks once but caps
    # runaway clients. Per-user quota work belongs in the entitlements layer.
    dependencies=[Depends(rate_limit("recommend_narrate", limit=10, window_s=60))],
)
async def recommend_narrate(
    body: NarrateRequest,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    """Disabled until authenticated saved run/impression facts are loaded server-side."""
    raise HTTPException(503, detail={"code": "narration_unavailable"})
