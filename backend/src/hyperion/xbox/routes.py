"""Existing Hyperion session owns all Xbox operations; never accept an owner ID.

Connecting is a Microsoft OAuth round trip: ``POST`` reserves the connection and returns
the sign-in URL carrying a signed, one-time, session-bound ``state``; Microsoft redirects
to ``GET /callback`` where the state is consumed, the code exchanged server-side, and the
browser sent back to the profile page. Codes and states are never logged.
"""

import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, TimestampSigner
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion import db as _db
from hyperion import redis_client
from hyperion.auth.deps import optional_session, require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.config import get_settings
from hyperion.data_versions import AccountChanged
from hyperion.db import get_session
from hyperion.security.ratelimit import rate_limit
from hyperion.xbox import service
from hyperion.xbox.client import GAMERTAG, Data, XboxClient, XboxError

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
        409 if code in ("account_context_changed", "connection_changed", "connection_busy") else 400
    )
    if code in (
        "provider_unavailable",
        "provider_rate_limited",
        "connector_not_configured",
        "reader_not_configured",
        "reader_reauth_required",
    ):
        status = 503
    if code == "operator_required":
        status = 403
    if code == "connection_not_found":
        status = 404
    return HTTPException(status, detail={"code": code})


def identity_id(raw: str) -> UUID:
    """A path segment naming one of the caller's identities; anything else is not found."""
    if len(raw) > 36:
        raise XboxError("connection_not_found")
    try:
        return UUID(raw)
    except ValueError:
        raise XboxError("connection_not_found") from None


def require_operator(user: CurrentUser) -> None:
    """Only the configured operator may sign Hyperion's reader account in or out."""
    operator = get_settings().xbox_reader_operator_steam_id
    if operator is None or operator != user.steam_id:
        raise XboxError("operator_required")


@dataclass(frozen=True)
class BoundState:
    kind: str  # "link": the owner's own connection; "reader": Hyperion's reader account.
    owner: int
    generation: UUID
    connection_id: UUID
    attempt: UUID


def _signer() -> TimestampSigner:
    return TimestampSigner(get_settings().nonce_secret.get_secret_value(), salt="hyperion.xbox")


async def issue_state(
    user: CurrentUser, connection_id: UUID, attempt: UUID, kind: str = "link"
) -> str:
    nonce = secrets.token_urlsafe(32)
    await redis_client.get_redis().set(
        f"xbox:oauth:{nonce}",
        f"{kind}:{user.steam_id}:{user.auth_generation}:{connection_id}:{attempt}",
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
        kind, owner, generation, connection_id, attempt = (
            value.decode("utf-8") if isinstance(value, bytes) else str(value)
        ).split(":")
        if kind not in ("link", "reader"):
            raise ValueError
        bound = BoundState(kind, int(owner), UUID(generation), UUID(connection_id), UUID(attempt))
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
    if bound.kind == "reader":
        return await _complete_reader(session, user, code, outcome)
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


async def _complete_reader(
    session: AsyncSession, user: CurrentUser, code: str, outcome: str | None
) -> RedirectResponse:
    try:
        require_operator(user)
        if outcome is None:
            async with httpx.AsyncClient() as http:
                tokens, identity = await XboxClient(http).exchange(code)
            del code
            await service.store_reader(session, identity, tokens)
            await session.commit()
            return _landing(xbox_reader="connected")
    except XboxError as error:
        await session.rollback()
        outcome = error.code
    return _landing(xbox_reader_error=outcome or "reauth_required")


@router.post(
    "/reader",
    status_code=202,
    dependencies=[Depends(rate_limit("xbox_connect", limit=5, window_s=60))],
)
async def reader_sign_in(user: Writer) -> dict[str, str]:
    """Operator-only: start the sign-in of Hyperion's own reader account."""
    try:
        require_operator(user)
        XboxClient.authorize_url("probe")
    except XboxError as error:
        raise failure(error) from None
    state = await issue_state(user, uuid4(), uuid4(), kind="reader")
    return {"authorize_url": XboxClient.authorize_url(state)}


@router.delete("/reader", status_code=204)
async def reader_remove(user: Writer, session: Session) -> None:
    try:
        require_operator(user)
        await service.remove_reader(session)
        await session.commit()
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None


@router.post(
    "/gamertag",
    status_code=202,
    dependencies=[Depends(rate_limit("xbox_connect", limit=5, window_s=60))],
)
async def link_gamertag(request: Request, user: Writer, session: Session) -> dict[str, bool]:
    """Link a public gamertag's history, read with Hyperion's reader account."""
    # Manual bounded parsing keeps FastAPI's 422 input echo out of the response.
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 512:
            raise HTTPException(400, detail={"code": "invalid_gamertag"})
    try:
        payload = json.loads(raw)
        gamertag = payload.get("gamertag") if isinstance(payload, dict) else None
        if not isinstance(gamertag, str) or not GAMERTAG.fullmatch(gamertag.strip()):
            raise ValueError
        gamertag = gamertag.strip()
    except (ValueError, UnicodeError):
        raise HTTPException(400, detail={"code": "invalid_gamertag"}) from None
    try:
        async with httpx.AsyncClient() as http:
            client = XboxClient(http)
            tokens = await service.reader_tokens(_db.get_sessionmaker(), client, datetime.now(UTC))
            identity = await client.gamertag(tokens["access_token"], gamertag)
        await service.connect_gamertag(session, user.steam_id, user.auth_generation, identity)
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, XboxError) as error:
        await session.rollback()
        raise failure(error) from None


@router.post(
    "/sync", status_code=202, dependencies=[Depends(rate_limit("xbox_sync", limit=5, window_s=60))]
)
async def sync(user: Writer, session: Session) -> dict[str, bool]:
    """Queue every linked identity."""
    try:
        await service.queue_all(session, user.steam_id, user.auth_generation)
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None


@router.post(
    "/{connection_id}/sync",
    status_code=202,
    dependencies=[Depends(rate_limit("xbox_sync", limit=5, window_s=60))],
)
async def sync_one(connection_id: str, user: Writer, session: Session) -> dict[str, bool]:
    try:
        await service.queue_one(
            session, user.steam_id, user.auth_generation, identity_id(connection_id)
        )
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None


@router.delete("", status_code=204)
async def remove(user: Writer, session: Session) -> None:
    """Remove every identity and all imported Xbox data."""
    try:
        await service.disconnect(session, user.steam_id, user.auth_generation)
        await session.commit()
    except (AccountChanged, XboxError) as error:
        raise failure(error) from None


@router.delete("/{connection_id}", status_code=204)
async def remove_one(connection_id: str, user: Writer, session: Session) -> None:
    try:
        await service.disconnect(
            session, user.steam_id, user.auth_generation, identity_id(connection_id)
        )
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
