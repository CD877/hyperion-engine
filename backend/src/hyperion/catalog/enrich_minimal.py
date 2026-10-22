"""Real public Steam metadata for owned games that only have a minimal catalog identity.

Library ingestion admits an owned app missing from the SteamSpy seed as a name-only
'minimal' row (no tags, name-only vector). This operator command gives those rows the
metadata the seed would have: SteamSpy per-game tags or, when SteamSpy has none, the Steam
store's genres and play-mode categories. A row becomes 'ready' only when a provider returned
real tags (or the row already held some); a provider miss leaves it minimal and untouched,
and a provider error is retried by the next run. Nothing is invented.

Re-embedding stays with `python -m hyperion.catalog embed`: publish_catalog_changes clears
the vector of a row whose encoder input changed, and embed rebuilds exactly those rows.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx
from sqlalchemy import Select, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from hyperion.catalog.schemas import steam_cover_url
from hyperion.catalog.store import publish_catalog_changes
from hyperion.catalog.tag_details import NoPublicTags, _fetch_tags, _is_retryable
from hyperion.ingestion.client import retry_after
from hyperion.ingestion.errors import ProviderUnavailable, SteamApiError
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.sync.budget import ProviderBudget

log = logging.getLogger(__name__)

_STORE_APPDETAILS = "https://store.steampowered.com/api/appdetails"
# Store categories that name a play mode, spelled like the SteamSpy tags the catalog uses.
# Every other category (achievements, cloud saves, controller support...) is not taste.
_MODE_CATEGORIES = {
    "Single-player": "Singleplayer",
    "Multi-player": "Multiplayer",
    "Co-op": "Co-op",
    "Online Co-op": "Online Co-Op",
    "PvP": "PvP",
    "Online PvP": "Online PvP",
}
_PROGRESS_EVERY = 25


@dataclass
class EnrichMinimalResult:
    eligible: int
    enriched: int
    missed: int
    failed: int
    elapsed_s: float


def _descriptions(data: dict[str, object], key: str) -> list[str]:
    items = data.get(key, [])
    if not isinstance(items, list):
        raise SteamApiError("malformed public store metadata")
    names = []
    for item in items:
        description = item.get("description") if isinstance(item, dict) else None
        if not isinstance(description, str):
            raise SteamApiError("malformed public store metadata")
        names.append(description.strip())
    return names


def parse_store_tags(payload: object, app_id: int) -> dict[str, int]:
    """Genres plus play-mode categories from one appdetails response; {} when the store has none.

    Store entries carry no vote counts, so each tag gets 1, as the curated PlayStation
    registry does.
    """
    entry = payload.get(str(app_id)) if isinstance(payload, dict) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("success"), bool):
        raise SteamApiError("malformed public store metadata")
    if not entry["success"]:
        return {}
    data = entry.get("data")
    if not isinstance(data, dict):
        raise SteamApiError("malformed public store metadata")
    tags = {genre: 1 for genre in _descriptions(data, "genres") if genre}
    for category in _descriptions(data, "categories"):
        if category in _MODE_CATEGORIES:
            tags[_MODE_CATEGORIES[category]] = 1
    return tags


@retry(
    retry=retry_if_exception(_is_retryable),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    reraise=True,
)
async def _fetch_store_tags(client: httpx.AsyncClient, app_id: int) -> dict[str, int]:
    if app_id <= 0:
        raise ValueError("Steam app ID must be positive")
    budget = ProviderBudget()
    await budget.acquire()
    resp = await client.get(_STORE_APPDETAILS, params={"appids": app_id, "l": "english"})
    if resp.status_code == 429:
        await budget.cooldown(retry_after(resp.headers.get("Retry-After")))
    resp.raise_for_status()
    try:
        payload = resp.json()
    except ValueError:
        raise SteamApiError("malformed public store metadata") from None
    return parse_store_tags(payload, app_id)


def _minimal_owned_ids() -> Select[tuple[int]]:
    """Steam apps some account owns whose catalog row is still a name-only identity."""
    return (
        select(CatalogGame.app_id)
        .where(
            CatalogGame.metadata_status == "minimal",
            CatalogGame.app_id > 0,
            exists().where(OwnedGame.app_id == CatalogGame.app_id),
        )
        .order_by(CatalogGame.app_id)
    )


async def minimal_report(session: AsyncSession) -> dict[str, int]:
    """Aggregate counts only: no names, app IDs or account identifiers."""
    owned = await session.scalar(select(func.count()).select_from(_minimal_owned_ids().subquery()))
    total = await session.scalar(
        select(func.count()).where(CatalogGame.metadata_status == "minimal")
    )
    return {"minimal_owned": owned or 0, "minimal_total": total or 0}


async def _enrich_one(
    sessionmaker: async_sessionmaker[AsyncSession], client: httpx.AsyncClient, app_id: int
) -> bool:
    """True when the row became ready; False when no provider has metadata for it."""
    async with sessionmaker() as session:
        game = await session.get(CatalogGame, app_id)
    if game is None:
        return False
    try:
        tags = await _fetch_tags(client, app_id)
    except NoPublicTags:
        tags = {}
    # Keep what earlier enrichment stored before reaching for the thinner store vocabulary.
    tags = tags or dict(game.tags)
    if not tags:
        tags = await _fetch_store_tags(client, app_id)
    if not tags:
        return False
    changes: dict[str, object] = {"tags": tags, "metadata_status": "ready"}
    if not game.cover_url:
        changes["cover_url"] = steam_cover_url(app_id)
    async with sessionmaker() as session, session.begin():
        await publish_catalog_changes(session, app_id, changes)
    return True


async def enrich_minimal_owned(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    limit: int | None = None,
    _transport: httpx.AsyncBaseTransport | None = None,
) -> EnrichMinimalResult:
    """Enrich owned minimal rows one at a time under the shared provider budget.

    Idempotent and resumable: each row commits on its own, and a row that became ready is no
    longer selected. Misses and provider errors leave the row minimal for a later run. An
    unavailable shared budget aborts the run rather than failing every remaining row.
    """
    started = time.monotonic()
    stmt = _minimal_owned_ids()
    if limit is not None:
        stmt = stmt.limit(limit)
    async with sessionmaker() as session:
        app_ids = list((await session.scalars(stmt)).all())
    log.info("enriching %d owned minimal catalog rows", len(app_ids))

    enriched = missed = failed = 0
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(30.0),
        headers={"Accept": "application/json"},
        transport=_transport,
    ) as client:
        for done, app_id in enumerate(app_ids, start=1):
            try:
                if await _enrich_one(sessionmaker, client, app_id):
                    enriched += 1
                else:
                    missed += 1
            except ProviderUnavailable:
                raise
            except (httpx.HTTPError, SteamApiError) as exc:
                # Class name only: an app ID next to "owned" would leak library membership.
                log.debug("owned minimal enrichment failed: %s", type(exc).__name__)
                failed += 1
            if done % _PROGRESS_EVERY == 0:
                log.info("enrich-minimal progress: processed=%d/%d", done, len(app_ids))

    return EnrichMinimalResult(
        eligible=len(app_ids),
        enriched=enriched,
        missed=missed,
        failed=failed,
        elapsed_s=time.monotonic() - started,
    )
