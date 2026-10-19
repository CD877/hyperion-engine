"""Existing Hyperion session owns all GOG operations; never accept an owner ID.

Connecting takes only a GOG username: the server resolves the numeric user id from the
public profile, proves the games stats page is public, and stores no credential.
Usernames are validated against a strict pattern before any network call and are
never logged.
"""

import json
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.data_versions import AccountChanged
from hyperion.db import get_session
from hyperion.gog import service
from hyperion.gog.client import USERNAME, Data, GogClient, GogError
from hyperion.security.ratelimit import rate_limit


def no_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/connections/gog", tags=["gog"], dependencies=[Depends(no_cache)])
User = Annotated[CurrentUser, Depends(require_account_context)]
Writer = Annotated[CurrentUser, Depends(require_private_csrf)]
Session = Annotated[AsyncSession, Depends(get_session)]


def failure(error: AccountChanged | GogError) -> HTTPException:
    code = "account_context_changed" if isinstance(error, AccountChanged) else error.code
    status = (
        409
        if code
        in (
            "account_context_changed",
            "connection_changed",
            "different_gog_account",
            "connection_busy",
        )
        else 400
    )
    if code in ("provider_unavailable", "provider_rate_limited", "connector_not_configured"):
        status = 503
    return HTTPException(status, detail={"code": code})


@router.get("")
async def get_status(user: User, session: Session) -> Data:
    try:
        return await service.status(session, user.steam_id, user.auth_generation)
    except (AccountChanged, GogError) as error:
        raise failure(error) from None


@router.post(
    "", status_code=202, dependencies=[Depends(rate_limit("gog_connect", limit=5, window_s=60))]
)
async def connect(request: Request, user: Writer, session: Session) -> dict[str, bool]:
    # Manual bounded parsing avoids FastAPI's 422 input echo for the submitted username.
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 2048:
            raise HTTPException(400, detail={"code": "invalid_username"})
    try:
        payload = json.loads(raw)
        username = payload.get("username") if isinstance(payload, dict) else None
        if not isinstance(username, str) or not USERNAME.fullmatch(username):
            raise ValueError
    except (ValueError, UnicodeError):
        raise HTTPException(400, detail={"code": "invalid_username"}) from None
    del payload, raw
    connection_id = attempt = None
    try:
        connection_id, attempt = await service.reserve(session, user.steam_id, user.auth_generation)
        await session.commit()
        async with httpx.AsyncClient() as http:
            identity = await GogClient(http).profile(username)
        await service.connect_verified(
            session, user.steam_id, user.auth_generation, identity, connection_id, attempt
        )
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, GogError) as error:
        await session.rollback()
        raise failure(error) from None
    finally:
        if connection_id is not None and attempt is not None:
            try:
                await service.release_attempt(
                    session, user.steam_id, user.auth_generation, connection_id, attempt
                )
                await session.commit()
            except AccountChanged:
                await session.rollback()


@router.post(
    "/sync", status_code=202, dependencies=[Depends(rate_limit("gog_sync", limit=5, window_s=60))]
)
async def sync(user: Writer, session: Session) -> dict[str, bool]:
    try:
        connection = await service.owned(session, user.steam_id, user.auth_generation, lock=True)
        if not service.linked(connection):
            raise GogError("not_connected")
        assert connection is not None
        await service.queue(session, connection)
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, GogError) as error:
        raise failure(error) from None


@router.delete("", status_code=204)
async def remove(user: Writer, session: Session) -> None:
    try:
        await service.disconnect(session, user.steam_id, user.auth_generation)
        await session.commit()
    except (AccountChanged, GogError) as error:
        raise failure(error) from None


@router.get("/evidence")
async def evidence(
    user: User,
    session: Session,
    kind: Literal["game", "achievement", "timepoint"],
    after: Annotated[str, Query(max_length=240)] = "",
) -> Data:
    try:
        return await service.evidence_page(
            session, user.steam_id, user.auth_generation, kind, after
        )
    except (AccountChanged, GogError) as error:
        raise failure(error) from None
