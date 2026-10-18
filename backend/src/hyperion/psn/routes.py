"""Existing Hyperion session owns all PSN operations; never accept an owner ID."""

import json
import re
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.data_versions import AccountChanged
from hyperion.db import get_session
from hyperion.psn import service
from hyperion.psn.client import Data, PsnClient, PsnError
from hyperion.security.ratelimit import rate_limit


def no_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/connections/playstation", tags=["playstation"], dependencies=[Depends(no_cache)]
)
User = Annotated[CurrentUser, Depends(require_account_context)]
Writer = Annotated[CurrentUser, Depends(require_private_csrf)]
Session = Annotated[AsyncSession, Depends(get_session)]


def failure(error: AccountChanged | PsnError) -> HTTPException:
    code = "account_context_changed" if isinstance(error, AccountChanged) else error.code
    status = (
        409
        if code
        in (
            "account_context_changed",
            "connection_changed",
            "different_psn_account",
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
    except (AccountChanged, PsnError) as error:
        raise failure(error) from None


@router.post(
    "", status_code=202, dependencies=[Depends(rate_limit("psn_connect", limit=5, window_s=60))]
)
async def connect(request: Request, user: Writer, session: Session) -> dict[str, bool]:
    # Manual bounded parsing avoids FastAPI's 422 input echo for a credential body.
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 2048:
            raise HTTPException(400, detail={"code": "invalid_npsso"})
    try:
        payload = json.loads(raw)
        npsso = payload.get("npsso") if isinstance(payload, dict) else None
        if not isinstance(npsso, str) or not re.fullmatch(r"[A-Za-z0-9_-]{64}", npsso):
            raise ValueError
    except (ValueError, UnicodeError):
        raise HTTPException(400, detail={"code": "invalid_npsso"}) from None
    del payload, raw
    connection_id = attempt = None
    try:
        connection_id, attempt = await service.reserve(session, user.steam_id, user.auth_generation)
        await session.commit()
        async with httpx.AsyncClient() as http:
            client = PsnClient(http)
            tokens = await client.authenticate(npsso)
            del npsso
            identity = await client.identity(tokens["access_token"])
        await service.connect_verified(
            session, user.steam_id, user.auth_generation, identity, tokens, connection_id, attempt
        )
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, PsnError) as error:
        await session.rollback()
        raise failure(error) from None
    finally:
        if connection_id is not None:
            try:
                connection = await service.owned(
                    session, user.steam_id, user.auth_generation, lock=True
                )
                if (
                    connection
                    and connection.id == connection_id
                    and connection.connect_attempt == attempt
                ):
                    connection.connect_attempt = None
                    connection.lease_until = None
                    await session.commit()
            except AccountChanged:
                await session.rollback()


@router.post(
    "/sync", status_code=202, dependencies=[Depends(rate_limit("psn_sync", limit=5, window_s=60))]
)
async def sync(user: Writer, session: Session) -> dict[str, bool]:
    try:
        connection = await service.owned(session, user.steam_id, user.auth_generation, lock=True)
        if connection is None or connection.credentials is None:
            raise PsnError("reauth_required")
        await service.queue(session, connection)
        await session.commit()
        return {"accepted": True}
    except (AccountChanged, PsnError) as error:
        raise failure(error) from None


@router.delete("", status_code=204)
async def remove(user: Writer, session: Session) -> None:
    try:
        await service.disconnect(session, user.steam_id, user.auth_generation)
        await session.commit()
    except (AccountChanged, PsnError) as error:
        raise failure(error) from None


@router.get("/evidence")
async def evidence(
    user: User,
    session: Session,
    kind: Literal["game", "title", "definition", "earning", "timepoint"],
    after: Annotated[str, Query(max_length=240)] = "",
) -> Data:
    try:
        return await service.evidence_page(
            session, user.steam_id, user.auth_generation, kind, after
        )
    except (AccountChanged, PsnError) as error:
        raise failure(error) from None
