"""Recommendation endpoint.

SECURITY.md §4.4: `steam_id` is read from the session via `require_csrf`;
the endpoint takes no `steam_id` parameter from the client.
Rate-limited per steam_id. Free-tier quota consumed server-side.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.entitlements import quota
from hyperion.recommender.engine import run_recommendation
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["recommend"])


class RecommendRequest(BaseModel):
    mode: Literal["similar", "playstyle", "mood"]
    limit: int = Field(default=10, ge=1, le=20)


@router.post(
    "/recommend",
    dependencies=[Depends(rate_limit("recommend", limit=60, window_s=60))],
)
async def recommend(
    body: RecommendRequest,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    await quota.consume_refresh(current_user.steam_id)

    results = await run_recommendation(
        session=session,
        steam_id=current_user.steam_id,
        mode=body.mode,
        limit=body.limit,
    )

    if results is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not computed yet. Sync your Steam data first.",
        )

    return {
        "steam_id": current_user.steam_id,
        "mode": body.mode,
        "recommendations": results,
    }
