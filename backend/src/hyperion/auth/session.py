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
    from fastapi import HTTPException

    from hyperion.privacy.journal import check_generation

    settings = get_settings()
    session_id = secrets.token_urlsafe(32)
    async with get_sessionmaker().begin() as db:
        generation = await db.scalar(
            select(User.auth_generation).where(User.steam_id == steam_id).with_for_update()
        )
        if generation != auth_generation:
            raise HTTPException(401, detail={"code": "account_changed"})
        await check_generation(auth_generation)
        payload = {
            "steam_id": steam_id,
            "auth_generation": str(auth_generation),
            "created_at": datetime.now(UTC).isoformat(),
        }
        async with redis_client.get_redis().pipeline(transaction=True) as pipe:
            pipe.set(f"session:{session_id}", json.dumps(payload), ex=settings.session_ttl_seconds)
            pipe.sadd(f"user_sessions:{steam_id}:{auth_generation}", session_id)
            pipe.expire(
                f"user_sessions:{steam_id}:{auth_generation}", settings.session_absolute_ttl_seconds
            )
            await pipe.execute()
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

    from fastapi import HTTPException

    from hyperion.privacy.journal import check_generation

    try:
        await check_generation(auth_generation)
    except HTTPException as exc:
        if exc.status_code == 401:
            return None
        raise
    # Idle timer resets only for a currently authorized incarnation.
    await redis.expire(f"session:{session_id}", settings.session_ttl_seconds)
    return CurrentUser(steam_id=steam_id, session_id=session_id, auth_generation=auth_generation)


async def destroy_session(session_id: str) -> None:
    """Server-side revocation; never clear a newer login's ambient cookie."""
    await redis_client.get_redis().delete(f"session:{session_id}")


async def destroy_user_sessions(
    steam_id: int, *, expected_auth_generation: UUID, redis: object | None = None
) -> None:
    from typing import Any, cast

    client = cast(Any, redis if redis is not None else redis_client.get_redis())
    index = f"user_sessions:{steam_id}:{expected_auth_generation}"

    async def revoke(key: object) -> None:
        raw = await client.get(key)
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            return
        if not isinstance(payload, dict):
            return
        if str(payload.get("steam_id")) == str(steam_id) and payload.get("auth_generation") == str(
            expected_auth_generation
        ):
            await client.delete(key)

    async for session_id in client.sscan_iter(index, count=100):
        value = session_id.decode() if isinstance(session_id, bytes) else session_id
        await revoke(f"session:{value}")
    # SCAN handles transitional sessions absent from the index without KEYS or
    # deleting an entire replacement generation's namespace.
    async for key in client.scan_iter(match="session:*", count=100):
        await revoke(key)
    await client.delete(index)
    async for key in client.scan_iter(
        match=f"ratelimit:*:{steam_id}:{expected_auth_generation}", count=100
    ):
        await client.delete(key)


async def prune_stale_sessions() -> None:
    from fastapi import HTTPException

    from hyperion.privacy.journal import check_generation

    redis = redis_client.get_redis()
    # A bounded scan per tick; persisted Redis SCAN cursor contains no identity.
    cursor = int(await redis.get("privacy:session_cleanup_cursor") or 0)
    cursor, keys = await redis.scan(cursor, match="session:*", count=100)
    for key in keys:
        raw = await redis.get(key)
        try:
            payload = json.loads(raw)
            generation = UUID(payload["auth_generation"])
            steam_id = int(payload["steam_id"])
        except (ValueError, TypeError, KeyError):
            await redis.delete(key)
            continue
        async with get_sessionmaker()() as db:
            current = await db.scalar(select(User.auth_generation).where(User.steam_id == steam_id))
        revoked = current != generation
        if not revoked:
            try:
                await check_generation(generation)
            except HTTPException as exc:
                if exc.status_code != 401:
                    raise
                revoked = True
        if revoked:
            await redis.delete(key)
            await redis.delete(f"user_sessions:{steam_id}:{generation}")
    await redis.set("privacy:session_cleanup_cursor", cursor)
