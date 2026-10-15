"""Server-side session state (SECURITY.md §4.8).

Redis stores `{steam_id, auth_generation, created_at}` under `session:{random}`. The cookie
is opaque (just the session id). All session lifecycle — creation,
rotation (future), invalidation, idle and absolute timeouts — lives here.
`auth/deps.py` and `auth/routes.py` call into this module but never own
lifecycle state themselves.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, TypedDict
from uuid import UUID

from sqlalchemy import select

from hyperion import redis_client
from hyperion.auth.models import User
from hyperion.config import get_settings
from hyperion.db import get_sessionmaker


@dataclass(frozen=True)
class CurrentUser:
    steam_id: int
    session_id: str
    auth_generation: UUID


class SessionCookieAttrs(TypedDict):
    key: str
    value: str
    max_age: int
    httponly: bool
    samesite: Literal["lax", "strict", "none"]
    secure: bool
    path: str


def _cookie_attrs(session_id: str) -> SessionCookieAttrs:
    s = get_settings()
    return SessionCookieAttrs(
        key=s.session_cookie_name,
        value=session_id,
        max_age=s.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=s.session_cookie_secure,
        path="/",
    )


async def create_session(steam_id: int, *, auth_generation: UUID) -> SessionCookieAttrs:
    """Issue a new session. Writes to Redis, returns cookie attrs the caller
    applies to its response. Any pre-existing session cookie is overwritten
    — fixation mitigation by construction (the new random session id has no
    relation to any prior value).
    """
    settings = get_settings()
    session_id = secrets.token_urlsafe(32)
    payload = {
        "steam_id": steam_id,
        "auth_generation": str(auth_generation),
        "created_at": datetime.now(UTC).isoformat(),
    }
    await redis_client.get_redis().set(
        f"session:{session_id}",
        json.dumps(payload),
        ex=settings.session_ttl_seconds,
    )
    return _cookie_attrs(session_id)


async def refresh_session(session_id: str) -> CurrentUser | None:
    """Read and refresh a session. Returns `None` if the session is missing,
    tampered, or past the absolute cap. Over-cap sessions are destroyed
    in-flight.
    """
    settings = get_settings()
    redis = redis_client.get_redis()
    raw = await redis.get(f"session:{session_id}")
    if raw is None:
        return None
    try:
        payload = json.loads(raw)
        steam_id = int(payload["steam_id"])
        created_at = datetime.fromisoformat(payload["created_at"])
        if not isinstance(payload["auth_generation"], str):
            return None
        auth_generation = UUID(payload["auth_generation"])
        if created_at.utcoffset() is None:
            return None
    except (ValueError, KeyError, TypeError):
        return None

    now = datetime.now(UTC)
    if (now - created_at).total_seconds() > settings.session_absolute_ttl_seconds:
        await redis.delete(f"session:{session_id}")
        return None

    async with get_sessionmaker()() as db:
        generation = await db.scalar(select(User.auth_generation).where(User.steam_id == steam_id))
    if generation != auth_generation:
        return None

    # Idle timer resets only for a currently authorized incarnation.
    await redis.expire(f"session:{session_id}", settings.session_ttl_seconds)
    return CurrentUser(steam_id=steam_id, session_id=session_id, auth_generation=auth_generation)


async def destroy_session(session_id: str) -> None:
    """Server-side revocation. Deletes the Redis record. Callers are
    responsible for clearing the cookie via `Set-Cookie: ...; Max-Age=0`.
    """
    await redis_client.get_redis().delete(f"session:{session_id}")
