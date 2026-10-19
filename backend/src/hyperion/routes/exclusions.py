"""Legacy exclusions compatibility adapter over explicit game-state testimony.

Headerless callers retain legacy session/CSRF compatibility under A10; a supplied
account assertion is always checked. New correction routes remain strict.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_session
from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.user_game_state import UserGameStateRow
from hyperion.preferences.service import (
    AccountContextChanged,
    RevisionConflict,
    UnknownCatalogGame,
    list_game_states,
    set_exclusion,
)
from hyperion.routes.preferences import CorrectionRoute, correction_error
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["exclusions"], route_class=CorrectionRoute)


class ExclusionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    app_id: int
    platform: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("app_id")
    @classmethod
    def nonzero_catalog_key(cls, value: int) -> int:
        if value == 0 or not -(2**31 - 1) <= value <= 2**31 - 1:
            raise ValueError("Catalog key must be a nonzero signed integer")
        return value


@router.get(
    "/exclusions", dependencies=[Depends(rate_limit("exclusions_list", limit=60, window_s=60))]
)
async def list_exclusions(
    current_user: Annotated[CurrentUser, Depends(require_session)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    try:
        # The service takes the current-generation read fence through this transaction.
        await list_game_states(
            session, current_user.steam_id, expected_auth_generation=current_user.auth_generation
        )
        rows = (
            await session.execute(
                select(
                    UserGameStateRow.app_id,
                    UserGameStateRow.platform,
                    UserGameStateRow.note,
                    UserGameStateRow.updated_at,
                    CatalogGame.name,
                    CatalogGame.cover_url,
                )
                .join(CatalogGame, CatalogGame.app_id == UserGameStateRow.app_id)
                .where(
                    UserGameStateRow.steam_id == current_user.steam_id,
                    UserGameStateRow.auth_generation == current_user.auth_generation,
                    UserGameStateRow.excluded.is_(True),
                )
                .order_by(UserGameStateRow.updated_at.desc())
            )
        ).all()
        return {
            "exclusions": [
                {
                    "app_id": r.app_id,
                    "name": r.name,
                    "cover_url": r.cover_url,
                    "platform": r.platform,
                    "notes": r.note,
                    "created_at": r.updated_at.isoformat(),
                }
                for r in rows
            ]
        }
    except AccountContextChanged as error:
        raise correction_error(error) from None


@router.post(
    "/exclusions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("exclusions_write", limit=60, window_s=60))],
)
async def add_exclusion(
    body: ExclusionIn,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    try:
        await set_exclusion(
            session,
            current_user.steam_id,
            body.app_id,
            excluded=True,
            platform=body.platform,
            note=body.notes,
            expected_auth_generation=current_user.auth_generation,
        )
        await session.commit()
        return {"app_id": body.app_id, "platform": body.platform, "notes": body.notes}
    except (AccountContextChanged, UnknownCatalogGame, RevisionConflict) as error:
        raise correction_error(error) from None


@router.delete(
    "/exclusions/{app_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("exclusions_write", limit=60, window_s=60))],
)
async def remove_exclusion(
    app_id: Annotated[int, Path()],
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    try:
        await set_exclusion(
            session,
            current_user.steam_id,
            app_id,
            excluded=False,
            expected_auth_generation=current_user.auth_generation,
        )
        await session.commit()
    except (AccountContextChanged, UnknownCatalogGame, RevisionConflict) as error:
        raise correction_error(error) from None
