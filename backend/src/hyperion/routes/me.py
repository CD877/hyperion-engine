"""Authenticated identity endpoint.

SECURITY.md §4.4: `steam_id` is read from the session via
`require_session`, never from request input.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from hyperion.auth.deps import require_session
from hyperion.auth.session import CurrentUser
from hyperion.private_api_contract import IdentityOut

router = APIRouter(tags=["me"])


@router.get("/me", response_model=IdentityOut)
async def me(
    current_user: Annotated[CurrentUser, Depends(require_session)],
) -> dict[str, str]:
    return {
        "steam_id": str(current_user.steam_id),
        "account_incarnation": str(current_user.auth_generation),
    }
