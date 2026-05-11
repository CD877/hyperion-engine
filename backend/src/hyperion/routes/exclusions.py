"""Cross-platform "already played" exclusions.

Steam can't see PS5 / Xbox / Switch / Nintendo Online / GFN plays, so the
recommender will cheerfully suggest games the user finished elsewhere.
This route surface lets the user maintain their own blocklist.

Routes:
  GET    /exclusions             list all of the caller's exclusions
  POST   /exclusions             add one; upserts {platform, notes} on conflict
  DELETE /exclusions/{app_id}    remove one

All session-auth. POST and DELETE go through `require_csrf` (state-mutating).
The `app_id` must reference a real catalog row — we 404 on unknown ones to
keep the table tied to playable Steam IDs rather than arbitrary integers.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_session
from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.excluded_game import ExcludedGame
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["exclusions"])


class ExclusionIn(BaseModel):
    app_id: int = Field(ge=1)
    # Free text — we don't enumerate platforms. Cap length to avoid abuse.
    platform: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=500)


@router.get(
    "/exclusions",
    dependencies=[Depends(rate_limit("exclusions_list", limit=60, window_s=60))],
)
async def list_exclusions(
    current_user: Annotated[CurrentUser, Depends(require_session)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    """Return the caller's exclusion list, joined with catalog `name`+`cover_url`
    so the UI can render entries without a second roundtrip.
    """
    stmt = (
        select(
            ExcludedGame.app_id,
            ExcludedGame.platform,
            ExcludedGame.notes,
            ExcludedGame.created_at,
            CatalogGame.name,
            CatalogGame.cover_url,
        )
        .join(CatalogGame, CatalogGame.app_id == ExcludedGame.app_id, isouter=True)
        .where(ExcludedGame.steam_id == current_user.steam_id)
        .order_by(ExcludedGame.created_at.desc())
    )
    rows = (await session.execute(stmt)).all()
    return {
        "exclusions": [
            {
                "app_id": r.app_id,
                "name": r.name,
                "cover_url": r.cover_url,
                "platform": r.platform,
                "notes": r.notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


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
    """Add an exclusion. Upserts on (steam_id, app_id) so a second POST
    with new platform/notes overwrites in place — avoids the user needing
    to DELETE-then-POST to correct a typo.
    """
    # Verify the app_id exists in our catalog. Without this, users could
    # store arbitrary integers and `list_exclusions` would silently return
    # rows with null `name`.
    exists = await session.scalar(
        select(CatalogGame.app_id).where(CatalogGame.app_id == body.app_id)
    )
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"app_id {body.app_id} not in catalog",
        )

    stmt = pg_insert(ExcludedGame).values(
        steam_id=current_user.steam_id,
        app_id=body.app_id,
        platform=body.platform,
        notes=body.notes,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["steam_id", "app_id"],
        set_={"platform": stmt.excluded.platform, "notes": stmt.excluded.notes},
    )
    await session.execute(stmt)
    await session.commit()

    return {
        "app_id": body.app_id,
        "platform": body.platform,
        "notes": body.notes,
    }


@router.delete(
    "/exclusions/{app_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("exclusions_write", limit=60, window_s=60))],
)
async def remove_exclusion(
    app_id: int,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """Remove an exclusion. Idempotent: removing a row that doesn't exist
    still returns 204 — keeps the client logic simple and matches REST
    "the resource is absent" semantics either way.
    """
    from sqlalchemy import delete

    await session.execute(
        delete(ExcludedGame).where(
            ExcludedGame.steam_id == current_user.steam_id,
            ExcludedGame.app_id == app_id,
        )
    )
    await session.commit()
