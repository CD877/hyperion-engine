"""Strict account-bound preference corrections."""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.preferences.contracts import PreferencesOut
from hyperion.preferences.schemas import PreferencesReplace
from hyperion.preferences.service import (
    AccountContextChanged,
    RevisionConflict,
    UnknownCatalogGame,
    get_preferences,
    replace_preferences,
)


class CorrectionRoute(APIRoute):
    """Keep validation errors JSON-safe, including raw NaN/Infinity input."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def validated(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as error:
                # FastAPI's default handler echoes raw input; a non-finite float
                # makes its own JSON encoder fail. Only safe error metadata belongs
                # in the response, never the caller's arbitrary nested value.
                detail = [
                    {key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()
                ]
                raise HTTPException(422, detail=detail) from None

        return validated


router = APIRouter(tags=["preferences"], route_class=CorrectionRoute)


def correction_error(
    error: AccountContextChanged | RevisionConflict | UnknownCatalogGame,
) -> HTTPException:
    if isinstance(error, RevisionConflict):
        return HTTPException(
            409, detail={"code": "revision_conflict", "current_revision": error.current_revision}
        )
    if isinstance(error, UnknownCatalogGame):
        return HTTPException(404, detail={"code": "unknown_catalog_game"})
    return HTTPException(409, detail={"code": "account_context_changed"})


@router.get("/preferences")
async def read_preferences(
    current_user: Annotated[CurrentUser, Depends(require_account_context)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PreferencesOut:
    try:
        return await get_preferences(
            session, current_user.steam_id, expected_auth_generation=current_user.auth_generation
        )
    except AccountContextChanged as error:
        raise correction_error(error) from None


@router.patch("/preferences")
async def save_preferences(
    body: PreferencesReplace,
    current_user: Annotated[CurrentUser, Depends(require_private_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PreferencesOut:
    try:
        result = await replace_preferences(
            session,
            current_user.steam_id,
            body.expected_revision,
            body.facet_weights,
            timezone=body.timezone,
            typical_available_minutes=body.typical_available_minutes,
            expected_auth_generation=current_user.auth_generation,
        )
        await session.commit()
        return result
    except (RevisionConflict, AccountContextChanged) as error:
        raise correction_error(error) from None
