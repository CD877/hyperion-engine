"""Authenticated identity endpoint.

SECURITY.md §4.4: `steam_id` is read from the session via
`require_session`, never from request input.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from hyperion.auth.deps import require_session
from hyperion.auth.session import CurrentUser

router = APIRouter(tags=["me"])


@router.get("/me")
async def me(
    current_user: Annotated[CurrentUser, Depends(require_session)],
) -> dict[str, int]:
    return {"steam_id": current_user.steam_id}
