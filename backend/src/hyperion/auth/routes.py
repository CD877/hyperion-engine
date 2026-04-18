"""Auth HTTP routes: /auth/steam/login, /auth/steam/callback, /auth/logout.

Error-path posture (SECURITY.md §4.1): any failure in the callback
pipeline redirects the user to `/?error=auth_failed`. The route never
leaks internal detail — which specific check failed, what Steam returned,
etc. The server-side `logging` records those.

CSRF on /auth/logout is scoped to deliverable 5. At this commit the
endpoint is POST-only; the `require_csrf` dep will be layered on without
changing behaviour. Between commits, SameSite=Lax on the session cookie
blocks naive cross-origin form posts.
"""

from __future__ import annotations

from typing import Annotated

import httpx
import structlog
from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth import nonce, session, steam
from hyperion.auth.models import User
from hyperion.auth.session import CurrentUser
from hyperion.config import get_settings
from hyperion.db import get_sessionmaker
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])
_log = structlog.get_logger("hyperion.auth")


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


_AUTH_FAILED_REDIRECT = "/?error=auth_failed"


@router.get(
    "/steam/login",
    dependencies=[Depends(rate_limit("login", limit=30, window_s=60))],
)
async def steam_login() -> RedirectResponse:
    settings = get_settings()
    issued = await nonce.issue()
    return_to = f"{settings.steam_openid_return_to}?nonce={issued.nonce}"
    url = steam.build_login_url(settings.steam_openid_realm, return_to)
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        key=settings.nonce_cookie_name,
        value=issued.cookie_value,
        max_age=settings.nonce_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    return response


async def _upsert_user(db: AsyncSession, steam_id: int) -> None:
    stmt = (
        pg_insert(User)
        .values(steam_id=steam_id)
        .on_conflict_do_update(
            index_elements=[User.steam_id],
            set_={"last_login_at": func.now()},
        )
    )
    await db.execute(stmt)


@router.get("/steam/callback")
async def steam_callback(request: Request) -> RedirectResponse:
    settings = get_settings()
    params = dict(request.query_params)
    client = _client_ip(request)

    cookie_value = request.cookies.get(settings.nonce_cookie_name)
    if not cookie_value:
        _log.warning("auth.login.failure", reason="missing_nonce_cookie", client=client)
        return RedirectResponse(_AUTH_FAILED_REDIRECT, status_code=status.HTTP_302_FOUND)

    try:
        nonce_value = nonce.decode_cookie(cookie_value)
    except nonce.InvalidNonceCookie:
        _log.warning("auth.login.failure", reason="invalid_nonce_cookie", client=client)
        return RedirectResponse(_AUTH_FAILED_REDIRECT, status_code=status.HTTP_302_FOUND)

    http_client: httpx.AsyncClient = request.app.state.http_client
    try:
        steam_id = await steam.verify_callback(params, nonce_value, http_client)
    except steam.InvalidOpenIdCallback:
        _log.warning("auth.login.failure", reason="openid_verify_failed", client=client)
        return RedirectResponse(_AUTH_FAILED_REDIRECT, status_code=status.HTTP_302_FOUND)

    try:
        await nonce.consume(nonce_value)
    except nonce.NonceAlreadyConsumed:
        _log.warning(
            "auth.login.failure",
            reason="nonce_replay",
            client=client,
            steam_id=steam_id,
        )
        return RedirectResponse(_AUTH_FAILED_REDIRECT, status_code=status.HTTP_302_FOUND)

    async with get_sessionmaker()() as db, db.begin():
        await _upsert_user(db, steam_id)

    cookie_attrs = await session.create_session(steam_id)
    _log.info("auth.login.success", steam_id=steam_id, client=client)
    response = RedirectResponse("/", status_code=status.HTTP_302_FOUND)
    response.set_cookie(**cookie_attrs)
    response.delete_cookie(key=settings.nonce_cookie_name, path="/")
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
) -> Response:
    await session.destroy_session(current_user.session_id)
    _log.info(
        "auth.logout",
        steam_id=current_user.steam_id,
        client=_client_ip(request),
    )
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    settings = get_settings()
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return response
