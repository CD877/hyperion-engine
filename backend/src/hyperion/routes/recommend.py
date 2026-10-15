"""Recommendation endpoint.

SECURITY.md §4.4: `steam_id` is read from the session via `require_csrf`;
the endpoint takes no `steam_id` parameter from the client.
Rate-limited per steam_id. Free-tier quota consumed server-side.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.entitlements import quota
from hyperion.narrator import NarratorError, NarratorUnavailableError, narrate
from hyperion.narrator.caller import NarrateInput
from hyperion.profile.service import get_profile_snapshot
from hyperion.recommender.engine import run_recommendation
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["recommend"])


class RecommendRequest(BaseModel):
    mode: Literal["similar", "playstyle", "mood"]
    limit: int = Field(default=10, ge=1, le=20)


class NarrateRequest(BaseModel):
    """Pro-tier narration request.

    Client passes the full recommendation payload (mode + name + score +
    reasons + explanation) that it received from /recommend. Re-running
    the recommender server-side would be more secure but adds ~3s of
    latency for no real win — the narrator's output is just prose and
    nothing privileged flows through it. Rate limits cap the abuse
    surface; cost-per-call ceilings live in the quota layer.
    """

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
        "steam_id": str(current_user.steam_id),
        "mode": body.mode,
        "recommendations": results,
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
    """Turn a single recommendation + its explanation into prose.

    The frontend already has the structured explanation (returned by
    POST /recommend), so the client re-sends it here rather than us
    re-running the recommender. Cheaper, faster, and the narrator's
    output isn't security-sensitive.
    """
    observed = await get_profile_snapshot(
        session,
        current_user.steam_id,
        datetime.now(UTC),
        expected_auth_generation=current_user.auth_generation,
    )
    await session.commit()
    profile = observed.profile
    if not profile.taste_embedding:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not computed yet. Sync your Steam data first.",
        )

    payload = NarrateInput(
        mode=body.mode,
        game_name=body.game_name,
        score=body.score,
        reasons=body.reasons,
        explanation=body.explanation,
    )

    try:
        prose = await narrate(profile, payload)
    except NarratorUnavailableError as exc:
        # ANTHROPIC_API_KEY isn't set in this environment. Distinct from
        # 500 — the deployment is intentionally narrator-free.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Narrator is not configured on this deployment.",
        ) from exc
    except NarratorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Narrator failed: {exc}",
        ) from exc

    return {
        "mode": body.mode,
        "game_name": body.game_name,
        "narrative": prose,
    }
