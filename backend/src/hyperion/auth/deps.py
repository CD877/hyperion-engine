"""Session identity plus captured-tab context assertion. Headers never select identity."""

from __future__ import annotations

import hmac
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status

from hyperion.auth.session import CurrentUser, refresh_session
from hyperion.config import get_settings

ACCOUNT_HEADER = "X-Account-Incarnation"


def check_account_context(request: Request, user: CurrentUser, *, required: bool) -> None:
    value = request.headers.get(ACCOUNT_HEADER)
    if value is None:
        if required:
            raise HTTPException(400, detail={"code": "account_context_required"})
        return
    try:
        generation = UUID(value)
    except ValueError:
        raise HTTPException(400, detail={"code": "account_context_required"}) from None
    if generation != user.auth_generation:
        raise HTTPException(409, detail={"code": "account_context_changed"})


async def require_session(request: Request) -> CurrentUser:
    settings = get_settings()
    session_id = request.cookies.get(settings.session_cookie_name)
    if session_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED)
    user = await refresh_session(session_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED)
    check_account_context(request, user, required=False)
    return user


async def optional_session(request: Request) -> CurrentUser | None:
    session_id = request.cookies.get(get_settings().session_cookie_name)
    if session_id is None:
        return None
    user = await refresh_session(session_id)
    if user:
        check_account_context(request, user, required=False)
    return user


async def require_account_context(
    request: Request, current_user: Annotated[CurrentUser, Depends(require_session)]
) -> CurrentUser:
    check_account_context(request, current_user, required=True)
    return current_user


async def require_private_csrf(
    request: Request, current_user: Annotated[CurrentUser, Depends(require_account_context)]
) -> CurrentUser:
    from hyperion.security.csrf import mint_token

    if not hmac.compare_digest(
        mint_token(current_user.session_id).encode("ascii"),
        request.headers.get("X-CSRF-Token", "").encode("utf-8"),
    ):
        raise HTTPException(403, detail={"code": "csrf_failed"})
    return current_user
