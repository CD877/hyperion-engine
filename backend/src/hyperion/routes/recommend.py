"""Recommendation endpoint — skeleton only.

Real recommender lands across the ingestion → profile → recommender
deliverables. This route exists now to lock in the security shape:

  - `steam_id` is read from the session via `require_session`; the
    endpoint takes no `steam_id` parameter from the client (SECURITY.md
    §4.4). Any such parameter is silently ignored.
  - Rate-limited by steam_id via `security.ratelimit.rate_limit`.
  - Free-tier refresh quota is a server-side counter in
    `entitlements.quota`. The client cannot bypass by manipulating a
    "is_pro" flag.
  - CSRF required because this is a mutating endpoint from the client's
    perspective (it consumes a free-tier refresh).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from hyperion.auth.session import CurrentUser
from hyperion.config import get_settings
from hyperion.entitlements import quota
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["recommend"])


@router.post(
    "/recommend",
    dependencies=[Depends(rate_limit("recommend", limit=60, window_s=60))],
)
async def recommend(
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
) -> dict[str, object]:
    await quota.consume_refresh(current_user.steam_id)
    settings = get_settings()
    return {
        "steam_id": current_user.steam_id,
        "mode": "similar",
        "recommendations": [],
        "note": (
            "skeleton — real recommender implemented in later Stage A deliverables. "
            "Free-tier daily limit: "
            f"{settings.free_tier_refresh_limit_per_day}."
        ),
    }
