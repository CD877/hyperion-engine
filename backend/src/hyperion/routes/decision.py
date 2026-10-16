# Legacy /recommend/feedback retains unverified client-supplied historical values.
# New attributable events use /recommend/runs/{run_id}/events. Never promote legacy
# played/wishlisted rows into verified outcomes or invent saved-run provenance.
"""Decision Report v1 routes — `POST /recommend/decision-report` + `POST /recommend/feedback`.

SECURITY.md §4.4 + §4.7 invariants:
  - steam_id is read from the session via `require_csrf`; never from client input.
  - X-CSRF-Token header required on both endpoints.
  - Rate-limited per steam_id (anonymous calls don't pass require_csrf anyway).
  - Free-tier daily quota consumed on the report endpoint (it does scoring work);
    feedback submission does NOT consume quota — telling us "good_pick" is free.

Both routes live in one file because they share Pydantic input shapes and the
frontend treats them as a unit. The route bodies stay thin — heavy lifting in
`hyperion.decision.service` (report build) and the ORM (feedback insert).
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.decision.schemas import (
    DecisionReport,
    DecisionSectionOut,
    to_out,
)
from hyperion.decision.service import build_decision_report
from hyperion.entitlements import quota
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
    """Build a grouped decision report for the authenticated user.

    Consumes one daily refresh quota slot per call — the underlying work
    (kNN, scoring two pools, normalisation) is the same shape as POST
    /recommend, so the same entitlement gating applies.
    """
    await quota.consume_refresh(current_user.steam_id)

    sections, items, notes, source_mode = await build_decision_report(
        session=session,
        steam_id=current_user.steam_id,
        mode=body.mode,
        limit_per_section=body.limit_per_section,
    )

    return DecisionReport(
        steam_id=current_user.steam_id,
        source_mode=source_mode,
        sections=[
            DecisionSectionOut(
                verdict=s.verdict,
                label=s.label,
                description=s.description,
                items=[to_out(i) for i in s.items],
            )
            for s in sections
        ],
        items=[to_out(i) for i in items],
        notes=notes,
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
