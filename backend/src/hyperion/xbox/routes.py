"""Existing Hyperion session owns all Xbox operations; never accept an owner ID.

Connecting is a Microsoft OAuth round trip: ``POST`` reserves the connection and returns
the sign-in URL carrying a signed, one-time, session-bound ``state``; Microsoft redirects
to ``GET /callback`` where the state is consumed, the code exchanged server-side, and the
browser sent back to the profile page. Codes and states are never logged.
"""

import secrets
from dataclasses import dataclass
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, TimestampSigner
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion import redis_client
from hyperion.auth.deps import optional_session, require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.config import get_settings
from hyperion.data_versions import AccountChanged
from hyperion.db import get_session
from hyperion.security.ratelimit import rate_limit
from hyperion.xbox import service
from hyperion.xbox.client import Data, XboxClient, XboxError

STATE_TTL = 600  # Matches service.CONNECT_WINDOW.
RETURN_PATH = "/dna"


def no_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/connections/xbox", tags=["xbox"], dependencies=[Depends(no_cache)])
User = Annotated[CurrentUser, Depends(require_account_context)]
Writer = Annotated[CurrentUser, Depends(require_private_csrf)]
Session = Annotated[AsyncSession, Depends(get_session)]


def failure(error: AccountChanged | XboxError) -> HTTPException:
    code = "account_context_changed" if isinstance(error, AccountChanged) else error.code
    status = (
        409
        if code
        in (
            "account_context_changed",
            "connection_changed",
            "different_xbox_account",
            "connection_busy",
        )
        else 400
    )
    if code in ("provider_unavailable", "provider_rate_limited", "connector_not_configured"):
        status = 503
    return HTTPException(status, detail={"code": code})


@dataclass(frozen=True)
class BoundState:
    owner: int
    generation: UUID
    connection_id: UUID
    attempt: UUID


def _signer() -> TimestampSigner:
    return TimestampSigner(get_settings().nonce_secret.get_secret_value(), salt="hyperion.xbox")


async def issue_state(user: CurrentUser, connection_id: UUID, attempt: UUID) -> str:
    nonce = secrets.token_urlsafe(32)
    await redis_client.get_redis().set(
        f"xbox:oauth:{nonce}",
        f"{user.steam_id}:{user.auth_generation}:{connection_id}:{attempt}",
        ex=STATE_TTL,
    )
    return _signer().sign(nonce).decode("utf-8")


async def consume_state(state: str, user: CurrentUser) -> BoundState | None:
    """Unsign, verify the state belongs to this session, then delete it exactly once.

    A foreign session presenting someone else's state neither completes nor burns it;
    a replay of a consumed state yields None.
    """
    if not state or len(state) > 512:
        return None
    try:
        nonce = _signer().unsign(state, max_age=STATE_TTL).decode("utf-8")
    except BadSignature:
        return None
    redis = redis_client.get_redis()
    value = await redis.get(f"xbox:oauth:{nonce}")
    if value is None:
        return None
    try:
        owner, generation, connection_id, attempt = (
            value.decode("utf-8") if isinstance(value, bytes) else str(value)
        ).split(":")
        bound = BoundState(int(owner), UUID(generation), UUID(connection_id), UUID(attempt))
    except ValueError:
        return None
    if bound.owner != user.steam_id or bound.generation != user.auth_generation:
        return None
    if await redis.delete(f"xbox:oauth:{nonce}") == 0:
        return None
    return bound


def _landing(**query: str) -> RedirectResponse:
    # Absolute against frontend_url: the callback lives on the backend origin.
    return RedirectResponse(
        f"{get_settings().frontend_url}{RETURN_PATH}?{urlencode(query)}", status_code=302
    )


@router.get("")
async def get_status(user: User, session: Session) -> Data:
    try:
        return await service.status(session, user.steam_id, user.auth_generation)
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None


@router.post(
    "", status_code=202, dependencies=[Depends(rate_limit("xbox_connect", limit=5, window_s=60))]
)
async def connect(user: Writer, session: Session) -> dict[str, str]:
    try:
        XboxClient.authorize_url("probe")  # Fail before reserving when the app is unregistered.
        connection_id, attempt = await service.reserve(session, user.steam_id, user.auth_generation)
        await session.commit()
    except (AccountChanged, XboxError) as error:
        await session.rollback()
        raise failure(error) from None
    state = await issue_state(user, connection_id, attempt)
    return {"authorize_url": XboxClient.authorize_url(state)}


@router.get("/callback", dependencies=[Depends(rate_limit("xbox_callback", limit=10, window_s=60))])
async def callback(
    request: Request,
    session: Session,
    user: Annotated[CurrentUser | None, Depends(optional_session)],
) -> RedirectResponse:
    if user is None:
        return _landing(xbox_error="session_required")
    params = request.query_params
    bound = await consume_state(params.get("state", ""), user)
    if bound is None:
        return _landing(xbox_error="connection_changed")
    code = params.get("code", "")
    outcome = "reauth_required" if params.get("error") or not code or len(code) > 4096 else None
    if outcome is None:
        try:
            async with httpx.AsyncClient() as http:
                tokens, identity = await XboxClient(http).exchange(code)
            del code
            await service.connect_verified(
                session,
                user.steam_id,
                user.auth_generation,
                identity,
                tokens,
                bound.connection_id,
                bound.attempt,
            )
            await session.commit()
            return _landing(xbox="connected")
        except AccountChanged:
            await session.rollback()
            return _landing(xbox_error="account_context_changed")
        except XboxError as error:
            await session.rollback()
            outcome = error.code
    try:
        await service.release_attempt(
            session, user.steam_id, user.auth_generation, bound.connection_id, bound.attempt
        )
        await session.commit()
    except AccountChanged:
        await session.rollback()
    return _landing(xbox_error=outcome)


@router.post(
    "/sync", status_code=202, dependencies=[Depends(rate_limit("xbox_sync", limit=5, window_s=60))]
)
async def sync(user: Writer, session: Session) -> dict[str, bool]:
    try:
        connection = await service.owned(session, user.steam_id, user.auth_generation, lock=True)
        if connection is None or connection.credentials is None:
            raise XboxError("reauth_required")
        await service.queue(session, connection)
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None


@router.delete("", status_code=204)
async def remove(user: Writer, session: Session) -> None:
    try:
        await service.disconnect(session, user.steam_id, user.auth_generation)
        await session.commit()
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None


@router.get("/evidence")
async def evidence(
    user: User,
    session: Session,
    kind: Literal["title", "achievement", "stat", "timepoint"],
    after: Annotated[str, Query(max_length=240)] = "",
) -> Data:
    try:
        return await service.evidence_page(
            session, user.steam_id, user.auth_generation, kind, after
        )
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None
