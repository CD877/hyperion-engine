"""Authenticated identity endpoint.

SECURITY.md §4.4: `steam_id` is read from the session via
`require_session`, never from request input.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from hyperion.auth.deps import require_account_context, require_private_csrf, require_session
from hyperion.auth.session import CurrentUser
from hyperion.db import get_sessionmaker
from hyperion.private_api_contract import IdentityOut
from hyperion.redis_client import get_redis

router = APIRouter(tags=["me"])


@router.get("/me", response_model=IdentityOut)
async def me(
    current_user: Annotated[CurrentUser, Depends(require_session)],
) -> dict[str, str]:
    return {
        "steam_id": str(current_user.steam_id),
        "account_incarnation": str(current_user.auth_generation),
    }


class OwnerExportResponse(StreamingResponse):
    def __init__(self, user: CurrentUser) -> None:
        self.user = user
        super().__init__(
            iter(()),
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="hyperion-owner-export.json"',
                "Cache-Control": "no-store",
            },
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        from hyperion.privacy.service import export_user_data

        async with export_user_data(
            get_sessionmaker(),
            self.user.steam_id,
            expected_auth_generation=self.user.auth_generation,
        ) as stream:
            self.body_iterator = stream
            await super().__call__(scope, receive, send)


@router.get("/me/export", response_class=StreamingResponse)
async def export_me(
    current_user: Annotated[CurrentUser, Depends(require_account_context)],
) -> StreamingResponse:
    return OwnerExportResponse(current_user)


@router.delete("/me", status_code=204)
async def delete_me(
    current_user: Annotated[CurrentUser, Depends(require_private_csrf)],
) -> Response:
    from hyperion.privacy.service import erase_user_data

    await erase_user_data(
        get_sessionmaker(),
        get_redis(),
        current_user.steam_id,
        expected_auth_generation=current_user.auth_generation,
    )
    # Revocation is server-side. A delayed fixed-name Set-Cookie deletion could
    # erase a newer login; the opaque old cookie expires or is replaced normally.
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
