"""Declared favourites over strict private routes (spec §7.4).

Reads carry the account incarnation; mutations also carry CSRF. A PUT or DELETE that
changes nothing is still 200 with ``changed: false``, so a retry is safe.
"""

from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.favourites import service
from hyperion.favourites.contracts import PROMPT_KEYS, SHELF_KEYS
from hyperion.preferences.service import AccountContextChanged, UnknownCatalogGame
from hyperion.routes.preferences import CorrectionRoute, correction_error
from hyperion.security.ratelimit import rate_limit

router = APIRouter(prefix="/favourites", tags=["favourites"], route_class=CorrectionRoute)

CatalogKey = Annotated[int, Path(ge=-(2**31 - 1), le=2**31 - 1)]
Reader = Annotated[CurrentUser, Depends(require_account_context)]
Writer = Annotated[CurrentUser, Depends(require_private_csrf)]
Session = Annotated[AsyncSession, Depends(get_session)]

_READ = Depends(rate_limit("favourites", limit=120, window_s=60))
_WRITE = Depends(rate_limit("favourites_write", limit=60, window_s=60))
_SEARCH = Depends(rate_limit("favourites_search", limit=60, window_s=60))


def _prompt(prompt_key: str) -> str:
    if prompt_key not in PROMPT_KEYS:
        raise HTTPException(422, detail={"code": "unknown_prompt_key"})
    return prompt_key


def _shelf(prompt_key: str) -> str:
    """The top five is never skipped, so only the ten shelf keys pass."""
    if prompt_key not in SHELF_KEYS:
        raise HTTPException(422, detail={"code": "unknown_prompt_key"})
    return prompt_key


class DuelBody(BaseModel):
    """One this-or-that answer: the game chosen (``low`` or ``high``) or ``neither``."""

    model_config = ConfigDict(extra="forbid")

    choice: Literal["low", "high", "neither"]


def _error(
    error: AccountContextChanged
    | UnknownCatalogGame
    | service.FavouriteNotForMe
    | service.TopFiveFull,
) -> HTTPException:
    if isinstance(error, service.FavouriteNotForMe):
        return HTTPException(409, detail={"code": "favourite_not_for_me"})
    if isinstance(error, service.TopFiveFull):
        return HTTPException(409, detail={"code": "top_five_full"})
    return correction_error(error)


def _written(result: service.FavouriteWrite) -> dict[str, object]:
    return {
        "changed": result.changed,
        "consequence": asdict(result.consequence) if result.consequence else None,
    }


@router.get("", dependencies=[_READ])
async def list_favourites(user: Reader, session: Session) -> dict[str, object]:
    try:
        entries = await service.list_favourites(
            session, user.steam_id, expected_auth_generation=user.auth_generation
        )
    except AccountContextChanged as error:
        raise _error(error) from None
    return {"favourites": [asdict(entry) for entry in entries]}


@router.get("/guesses", dependencies=[_READ])
async def guesses(user: Reader, session: Session) -> dict[str, object]:
    try:
        result = await service.guesses(
            session, user.steam_id, expected_auth_generation=user.auth_generation
        )
    except AccountContextChanged as error:
        raise _error(error) from None
    return {
        "guesses": [asdict(guess) for guess in result.guesses],
        "has_history": result.has_history,
    }


@router.get("/shelves", dependencies=[_READ])
async def shelves(user: Reader, session: Session) -> dict[str, object]:
    try:
        result = await service.shelves(
            session, user.steam_id, expected_auth_generation=user.auth_generation
        )
    except AccountContextChanged as error:
        raise _error(error) from None
    return asdict(result)


@router.get("/duels", dependencies=[_READ])
async def duels(user: Reader, session: Session) -> dict[str, object]:
    try:
        result = await service.list_duels(
            session, user.steam_id, expected_auth_generation=user.auth_generation
        )
    except AccountContextChanged as error:
        raise _error(error) from None
    return asdict(result)


@router.get("/search", dependencies=[_SEARCH])
async def search(
    user: Reader,
    session: Session,
    q: Annotated[str, Query(min_length=service.SEARCH_MIN_LENGTH, max_length=100)],
) -> dict[str, object]:
    if len(q.strip()) < service.SEARCH_MIN_LENGTH:
        raise HTTPException(422, detail={"code": "query_too_short"})
    hits = await service.search(session, q)
    return {"hits": [asdict(hit) for hit in hits]}


@router.put("/declared/{prompt_key}/{app_id}", dependencies=[_WRITE])
async def declare(
    prompt_key: str, app_id: CatalogKey, user: Writer, session: Session
) -> dict[str, object]:
    try:
        result = await service.declare(
            session,
            user.steam_id,
            _prompt(prompt_key),
            app_id,
            expected_auth_generation=user.auth_generation,
        )
        await session.commit()
    except (
        AccountContextChanged,
        UnknownCatalogGame,
        service.FavouriteNotForMe,
        service.TopFiveFull,
    ) as error:
        raise _error(error) from None
    return _written(result)


@router.delete("/declared/{prompt_key}/{app_id}", dependencies=[_WRITE])
async def undeclare(
    prompt_key: str, app_id: CatalogKey, user: Writer, session: Session
) -> dict[str, object]:
    try:
        result = await service.remove(
            session,
            user.steam_id,
            _prompt(prompt_key),
            app_id,
            expected_auth_generation=user.auth_generation,
        )
        await session.commit()
    except AccountContextChanged as error:
        raise _error(error) from None
    return _written(result)


@router.put("/shelf-skips/{prompt_key}", dependencies=[_WRITE])
async def skip_shelf(prompt_key: str, user: Writer, session: Session) -> dict[str, object]:
    try:
        result = await service.set_shelf_skip(
            session,
            user.steam_id,
            _shelf(prompt_key),
            expected_auth_generation=user.auth_generation,
        )
        await session.commit()
    except AccountContextChanged as error:
        raise _error(error) from None
    return _written(result)


@router.delete("/shelf-skips/{prompt_key}", dependencies=[_WRITE])
async def unskip_shelf(prompt_key: str, user: Writer, session: Session) -> dict[str, object]:
    try:
        result = await service.clear_shelf_skip(
            session,
            user.steam_id,
            _shelf(prompt_key),
            expected_auth_generation=user.auth_generation,
        )
        await session.commit()
    except AccountContextChanged as error:
        raise _error(error) from None
    return _written(result)


@router.put("/duels/{low_app_id}/{high_app_id}", dependencies=[_WRITE])
async def answer_duel(
    low_app_id: CatalogKey,
    high_app_id: CatalogKey,
    body: DuelBody,
    user: Writer,
    session: Session,
) -> dict[str, object]:
    """Store or replace one answer. It never moves ``state_revision``."""
    if low_app_id >= high_app_id:
        raise HTTPException(422, detail={"code": "duel_order"})
    try:
        result = await service.answer_duel(
            session,
            user.steam_id,
            low_app_id,
            high_app_id,
            body.choice,
            expected_auth_generation=user.auth_generation,
        )
        await session.commit()
    except (AccountContextChanged, UnknownCatalogGame) as error:
        raise _error(error) from None
    return _written(result)


@router.put("/passes/{app_id}", dependencies=[_WRITE])
async def pass_game(app_id: CatalogKey, user: Writer, session: Session) -> dict[str, object]:
    try:
        result = await service.set_pass(
            session, user.steam_id, app_id, expected_auth_generation=user.auth_generation
        )
        await session.commit()
    except (AccountContextChanged, UnknownCatalogGame) as error:
        raise _error(error) from None
    return _written(result)


@router.delete("/passes/{app_id}", dependencies=[_WRITE])
async def unpass_game(app_id: CatalogKey, user: Writer, session: Session) -> dict[str, object]:
    try:
        result = await service.clear_pass(
            session, user.steam_id, app_id, expected_auth_generation=user.auth_generation
        )
        await session.commit()
    except AccountContextChanged as error:
        raise _error(error) from None
    return _written(result)
