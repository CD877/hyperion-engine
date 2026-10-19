"""Per-user entitlement counters.

SECURITY.md §4.4: the free-tier "3 refreshes per day" is a server-side
counter in this module, not a client flag. Separate from the rate limiter
(which throttles by the minute) — this tracks daily entitlements.

Key shape: `quota:{steam_id}:{YYYY-MM-DD}` (UTC day). User-keyed
namespace retained for at most48hours during legacy adapter transition.
Never asynchronously delete this bare-ID key after a replacement login.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion import redis_client
from hyperion.config import get_settings
from hyperion.models.recommendation_run import RecommendationRun


class QuotaExceeded(HTTPException):
    def __init__(self, retry_after: int) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="daily refresh quota exceeded",
            headers={"Retry-After": str(retry_after)},
        )


def _day_key_for(steam_id: int, now: datetime | None = None) -> str:
    current = now or datetime.now(UTC)
    return f"quota:{steam_id}:{current.strftime('%Y-%m-%d')}"


async def consume_refresh(steam_id: int, limit: int | None = None) -> int:
    """Atomically increment the per-user daily refresh counter. Raises
    `QuotaExceeded` (HTTP 429 with Retry-After) when the call would go
    over `limit`. Returns the post-increment count.

    `limit` defaults to `Settings.free_tier_refresh_limit_per_day` —
    Stage B can pass a higher limit for Pro users.
    """
    settings = get_settings()
    effective_limit = limit if limit is not None else settings.free_tier_refresh_limit_per_day
    key = _day_key_for(steam_id)
    redis = redis_client.get_redis()
    count = await redis.incr(key)
    if count == 1:
        # First hit today — set TTL to 48h so yesterday's keys expire naturally.
        await redis.expire(key, 60 * 60 * 48)
    if not settings.testing_unlimited_refreshes and count > effective_limit:
        ttl = await redis.ttl(key)
        raise QuotaExceeded(retry_after=max(1, ttl))
    return int(count)


async def count_successful_forced_runs(session: AsyncSession, steam_id: int, utc_day: date) -> int:
    """Only committed successful persisted runs count; caller serializes writes on User.

    Kept alongside the legacy Redis API until D3 activates compatibility routes.
    New saved-run services must never precharge consume_refresh().
    """
    start = datetime.combine(utc_day, time.min, tzinfo=UTC)
    end = start + timedelta(days=1)
    return int(
        await session.scalar(
            select(func.count())
            .select_from(RecommendationRun)
            .where(
                RecommendationRun.steam_id == steam_id,
                RecommendationRun.force_refresh.is_(True),
                RecommendationRun.created_at >= start,
                RecommendationRun.created_at < end,
            )
        )
        or 0
    )
