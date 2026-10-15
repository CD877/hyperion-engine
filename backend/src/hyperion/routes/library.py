"""User testimony about a verified catalog identity, separate from Steam imports."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.preferences.contracts import UserGameState
from hyperion.preferences.schemas import GameStateReplace
from hyperion.preferences.service import (
    AccountContextChanged,
    RevisionConflict,
    UnknownCatalogGame,
    get_game_state,
    replace_game_state,
)
from hyperion.routes.preferences import CorrectionRoute, correction_error

router = APIRouter(tags=["library"], route_class=CorrectionRoute)


@router.get("/library/games/{app_id}/state")
async def read_game_state(
    app_id: Annotated[int, Path(ge=1)],
    current_user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UserGameState:
    try:
        return await get_game_state(
            session,
            current_user.steam_id,
            app_id,
            expected_auth_generation=current_user.auth_generation,
        )
    except (AccountContextChanged, UnknownCatalogGame) as error:
        raise correction_error(error) from None


@router.patch("/library/games/{app_id}/state")
async def save_game_state(
    app_id: Annotated[int, Path(ge=1)],
    body: GameStateReplace,
    current_user: Annotated[CurrentUser, Depends(require_private_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UserGameState:
    try:
        state = UserGameState(app_id=app_id, **body.model_dump(exclude={"expected_revision"}))
        result = await replace_game_state(
            session,
            current_user.steam_id,
            app_id,
            body.expected_revision,
            state,
            expected_auth_generation=current_user.auth_generation,
        )
        await session.commit()
        return result
    except (RevisionConflict, AccountContextChanged, UnknownCatalogGame) as error:
        raise correction_error(error) from None
