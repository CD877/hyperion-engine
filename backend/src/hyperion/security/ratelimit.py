"""Fixed-window rate limiter on Redis.

Custom implementation per D5 — ~40 lines of logic, no library. Security-
critical infra belongs in code Dennie can read in one sitting.

Key shape (SECURITY.md §4.4):
  authenticated routes   → `ratelimit:{scope}:{steam_id}:{auth_generation}`
  anonymous routes (IP)  → `ratelimit:{scope}:ip:{addr}`

The limiter fails CLOSED on Redis errors: if we can't enforce the limit,
we reject the request rather than let abuse through. Stage A runs on a
single host so Redis-down is a "everything is broken" scenario anyway.
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Annotated, Any

import structlog
from fastapi import Depends, HTTPException, Request, status
from redis.exceptions import RedisError

from hyperion import redis_client
from hyperion.auth.deps import optional_session
from hyperion.auth.session import CurrentUser

_log = structlog.get_logger("hyperion.ratelimit")


async def _check_and_increment(key: str, limit: int, window_s: int) -> None:
    """INCR the bucket; on the first hit of a window, set TTL. Raises 429
    when the request would exceed `limit`.
    """
    redis = redis_client.get_redis()
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, window_s)
        if count > limit:
            ttl = await redis.ttl(key)
            retry_after = max(1, ttl)
            _log.warning(
                "ratelimit.exceeded",
                key=key,
                count=count,
                limit=limit,
                retry_after_s=retry_after,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
                detail="rate limit exceeded",
            )
    except RedisError as e:
        # Fail closed — if we can't enforce the limit, refuse the request.
        _log.error("ratelimit.redis_error", key=key, error_type=type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="rate limiter unavailable",
        ) from e


def _identity_for(request: Request, current_user: CurrentUser | None) -> str:
    if current_user is not None:
        return f"{current_user.steam_id}:{current_user.auth_generation}"
    # request.client can be None under some ASGI transports.
    client_host = request.client.host if request.client else "unknown"
    return f"ip:{client_host}"


def rate_limit(scope: str, limit: int, window_s: int) -> Callable[..., Coroutine[Any, Any, None]]:
    """FastAPI dependency factory. Builds a dep that enforces the limit
    on every call, keyed by steam_id when the caller is authenticated
    and by IP when anonymous.

    Usage:
        @router.get("/foo", dependencies=[Depends(rate_limit("foo", 60, 60))])
    """

    async def dep(
        request: Request,
        current_user: Annotated[CurrentUser | None, Depends(optional_session)],
    ) -> None:
        identity = _identity_for(request, current_user)
        key = f"ratelimit:{scope}:{identity}"
        await _check_and_increment(key, limit, window_s)

    return dep
