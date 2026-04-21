"""FastAPI dependency injecting the current authenticated user.

SECURITY.md §4.4: every non-public route uses this dep so `steam_id`
is always sourced from the server-side session, never from client
input (query params, body, headers). No `?steam_id=` on any endpoint,
ever.

Lifecycle logic lives in `session.py`; this module is a thin adapter
from request cookie → `CurrentUser` or 401.
"""

from __future__ import annotations

from fastapi import HTTPException, Request, status

from hyperion.auth.session import CurrentUser, refresh_session
from hyperion.config import get_settings


async def require_session(request: Request) -> CurrentUser:
    settings = get_settings()
    session_id = request.cookies.get(settings.session_cookie_name)
    if session_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    user = await refresh_session(session_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user


async def optional_session(request: Request) -> CurrentUser | None:
    """Like `require_session` but returns None instead of raising when the
    caller is anonymous. Used by the rate limiter so anonymous routes can
    fall back to IP-keyed buckets.
    """
    settings = get_settings()
    session_id = request.cookies.get(settings.session_cookie_name)
    if session_id is None:
        return None
    return await refresh_session(session_id)
