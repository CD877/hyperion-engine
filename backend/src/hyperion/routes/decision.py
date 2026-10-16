# Legacy /recommend/feedback retains unverified client-supplied historical values.
# New attributable events use /recommend/runs/{run_id}/events. Never promote legacy
# played/wishlisted rows into verified outcomes or invent saved-run provenance.
"""Legacy saved-report adapter and generation-fenced unverified feedback writer."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.decision.schemas import (
    DecisionReport,
)
from hyperion.models.recommendation_feedback import (
    FEEDBACK_MODES,
    FEEDBACK_REASONS,
    USER_ACTIONS,
    RecommendationFeedback,
)
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["decision"])


# ---------------------------------------------------------------------------
# POST /recommend/decision-report
# ---------------------------------------------------------------------------


class DecisionReportRequest(BaseModel):
    mode: Literal["similar", "playstyle", "mood"] = "playstyle"
    # 1..10 items per section. Default 5 = comfortable mobile-grid card count
    # for each of the four+1 buckets.
    limit_per_section: int = Field(default=5, ge=1, le=10)


@router.post(
    "/recommend/decision-report",
    response_model=DecisionReport,
    dependencies=[Depends(rate_limit("decision_report", limit=60, window_s=60))],
)
async def decision_report(
    body: DecisionReportRequest,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DecisionReport:
    """Project a successfully saved run; legacy calls explicitly request a refresh."""
    from uuid import uuid4

    from hyperion import db
    from hyperion.recommendation_runs.application import save_run, saved_content
    from hyperion.recommendation_runs.compatibility import decision_report as project_report
    from hyperion.recommendation_runs.schemas import RunCreate

    _, envelope = await save_run(
        db.get_sessionmaker(),
        current_user,
        RunCreate(request_id=uuid4(), mode=body.mode, force_refresh=True),
    )
    stored = await saved_content(session, current_user, envelope.run.run_id)
    return await project_report(
        session, current_user.steam_id, stored, limit_per_section=body.limit_per_section
    )


# ---------------------------------------------------------------------------
# POST /recommend/feedback
# ---------------------------------------------------------------------------


class FeedbackRequest(BaseModel):
    """Body of a feedback submission. `app_id` or `igdb_game_id` (or both)
    must be provided — enforced both here and by a DB CHECK constraint."""

    app_id: int | None = None
    igdb_game_id: int | None = None
    mode: str
    rank: int = Field(ge=0)
    score: float
    verdict: str
    shown_reason: str
    user_action: str
    feedback_note: str | None = None
    # Optional "why" qualifier (Taste Model v2). Validated against
    # FEEDBACK_REASONS below; backend accepts null to stay backward-compatible
    # with the v1 UI that doesn't surface this field.
    feedback_reason: str | None = None


class FeedbackResponse(BaseModel):
    id: int
    created_at: str


@router.post(
    "/recommend/feedback",
    response_model=FeedbackResponse,
    dependencies=[Depends(rate_limit("decision_feedback", limit=60, window_s=60))],
)
async def submit_feedback(
    body: FeedbackRequest,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> FeedbackResponse:
    """Persist one feedback row. No quota consumed — feedback is always free."""
    if body.app_id is None and body.igdb_game_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="app_id or igdb_game_id is required",
        )
    if body.user_action not in USER_ACTIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"user_action must be one of {sorted(USER_ACTIONS)}",
        )
    if body.mode not in FEEDBACK_MODES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"mode must be one of {sorted(FEEDBACK_MODES)}",
        )
    if body.feedback_reason is not None and body.feedback_reason not in FEEDBACK_REASONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"feedback_reason must be one of {sorted(FEEDBACK_REASONS)} or null",
        )

    row = RecommendationFeedback(
        user_steam_id=current_user.steam_id,
        app_id=body.app_id,
        igdb_game_id=body.igdb_game_id,
        mode=body.mode,
        rank=body.rank,
        score=body.score,
        verdict=body.verdict,
        shown_reason=body.shown_reason,
        user_action=body.user_action,
        feedback_note=body.feedback_note,
        feedback_reason=body.feedback_reason,
    )
    from hyperion.data_versions import AccountChanged, lock_account

    try:
        await lock_account(session, current_user.steam_id, current_user.auth_generation)
    except AccountChanged:
        raise HTTPException(401, detail={"code": "account_changed"}) from None
    session.add(row)
    await session.commit()
    await session.refresh(row)

    return FeedbackResponse(id=row.id, created_at=row.created_at.isoformat())
