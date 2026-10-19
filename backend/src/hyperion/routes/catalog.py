"""Authenticated, read-only resolver for Hyperion-owned catalog identities."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context
from hyperion.catalog.identities import parse_game_id, resolve_catalog_identity
from hyperion.catalog.identity_contracts import CatalogIdentityOut
from hyperion.db import get_session


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/catalog",
    tags=["catalog"],
    dependencies=[Depends(require_account_context), Depends(no_store)],
)


@router.get("/games/{hyperion_game_id}")
async def resolve_game(
    hyperion_game_id: str, session: Annotated[AsyncSession, Depends(get_session)]
) -> CatalogIdentityOut:
    try:
        game = parse_game_id(hyperion_game_id)
    except ValueError:
        # Never echo the rejected value; account-scoped source IDs are not catalog games.
        raise HTTPException(400, detail={"code": "invalid_hyperion_game_id"}) from None
    identity = await resolve_catalog_identity(session, game)
    if identity is None:
        raise HTTPException(404, detail={"code": "unknown_hyperion_game"})
    return identity
