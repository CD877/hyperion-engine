"""Profile endpoint — surfaces the computed PlayerProfile for the UI (DNA card).

SECURITY.md §4.4: `steam_id` comes from the session via `require_session`;
GET so CSRF isn't required. Rate limit is loose — the endpoint is read-only
and frontend caches the result, but we still want a ceiling on reload-spam.

The embedding fields are deliberately omitted from the response: they're
large (1536 floats each), confer no UI value, and exposing user taste
vectors is a privacy smell. If a future feature needs them, add a dedicated
endpoint rather than leaking by default.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_session
from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.profile.builder import build_profile
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["profile"])


@router.get(
    "/profile",
    dependencies=[Depends(rate_limit("profile", limit=30, window_s=60))],
)
async def profile(
    current_user: Annotated[CurrentUser, Depends(require_session)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    p = await build_profile(session, current_user.steam_id)
    return {
        "steam_id": p.steam_id,
        "computed_at": p.computed_at.isoformat(),
        "games_owned": p.games_owned,
        "total_playtime_minutes": p.total_playtime_minutes,
        "completionist": p.completionist,
        "avg_session_hours": p.avg_session_hours,
        "stickiness": p.stickiness,
        "recency_drift": p.recency_drift,
        "difficulty_seeker": p.difficulty_seeker,
        "genre_fingerprint": p.genre_fingerprint,
        "session_profile": p.session_profile,
        "recent_session_profile": p.recent_session_profile,
        "inferred_total_sessions": p.inferred_total_sessions,
        "inferred_median_session_hours": p.inferred_median_session_hours,
        "inferred_p90_session_hours": p.inferred_p90_session_hours,
        "binge_coefficient": p.binge_coefficient,
        "achievement_velocity": p.achievement_velocity,
        "weekday_distribution": p.weekday_distribution,
        "hour_distribution": p.hour_distribution,
        "dominant_curve_shape": p.dominant_curve_shape,
    }
