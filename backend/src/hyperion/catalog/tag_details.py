"""Per-game tag fetching from SteamSpy's ?request=appdetails endpoint.

SteamSpy's bulk ?request=all endpoint does not include tags, so they must be
fetched one HTTP call per app_id. Designed to be safely interrupted and resumed;
rows that already have non-empty tags are skipped on re-run.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from hyperion.catalog.store import publish_catalog_changes
from hyperion.ingestion.errors import SteamApiError
from hyperion.models.catalog_game import CatalogGame
from hyperion.sync.budget import ProviderBudget

log = logging.getLogger(__name__)

_STEAMSPY_BASE = "https://steamspy.com/api.php"
_CONCURRENCY = 2  # parallel requests (SteamSpy tolerates ~1 req/s per client)
_REQUEST_DELAY_S = 1.1  # per-worker spacing


class NoPublicTags(SteamApiError):
    """SteamSpy holds no tags for the app (it answers with an empty list, not a map)."""


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429,) or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


def parse_tags(raw_tags: object) -> dict[str, int]:
    """Validate the `tags` member of a SteamSpy appdetails body. SteamSpy sends 0 or [] for none."""
    if raw_tags == 0:
        raw_tags = {}
    if raw_tags == []:
        # Still a failed unit for the bulk tag-details run (it keeps last-good tags); callers
        # that can act on "no public tags" (enrich-minimal, the sync worker's catalog fetch)
        # catch the subclass.
        raise NoPublicTags("public app has no tags")
    if not isinstance(raw_tags, dict):
        raise SteamApiError("malformed public app tags")
    tags: dict[str, int] = {}
    for tag, count in raw_tags.items():
        if not isinstance(tag, str) or not tag or isinstance(count, bool):
            raise SteamApiError("malformed public tag entry")
        try:
            value = int(count)
        except (TypeError, ValueError, OverflowError):
            raise SteamApiError("malformed public tag count") from None
        if value < 0:
            raise SteamApiError("malformed public tag count")
        tags[tag] = value
    return tags


@dataclass
class TagDetailsResult:
    total_processed: int
    total_updated: int
    total_empty: int
    elapsed_s: float


@retry(
    retry=retry_if_exception(_is_retryable),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    reraise=True,
)
async def _fetch_tags(client: httpx.AsyncClient, app_id: int) -> dict[str, int]:
    """Return tags dict for a single app, or {} if none."""
    if app_id <= 0:
        raise ValueError("Steam app ID must be positive")
    budget = ProviderBudget()
    await budget.acquire()
    resp = await client.get(
        _STEAMSPY_BASE,
        params={"request": "appdetails", "appid": app_id},
    )
    if resp.status_code == 429:
        from hyperion.ingestion.client import retry_after

        await budget.cooldown(retry_after(resp.headers.get("Retry-After")))
    resp.raise_for_status()
    try:
        data = resp.json()
    except ValueError:
        raise SteamApiError("malformed public app metadata") from None
    if not isinstance(data, dict) or "tags" not in data:
        raise SteamApiError("missing public app tags")
    return parse_tags(data["tags"])


async def fetch_tag_details(
    sessionmaker: async_sessionmaker[AsyncSession],
    batch_size: int = 200,
    limit: int | None = None,
) -> TagDetailsResult:
    """Populate tags column for catalog rows where tags is empty.

    Idempotent: skips rows with non-empty JSONB tags. Each concurrent worker
    gets its own session — SQLAlchemy async sessions are not safe for
    concurrent use across coroutines.
    """
    t0 = time.monotonic()

    async with sessionmaker() as read_session:
        stmt = select(CatalogGame.app_id, CatalogGame.name).where(
            CatalogGame.tags == {}, CatalogGame.app_id > 0
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        rows = list((await read_session.execute(stmt)).fetchall())

    log.info(
        "fetching tag details for %d games (concurrency=%d, delay=%.2fs)",
        len(rows),
        _CONCURRENCY,
        _REQUEST_DELAY_S,
    )

    sem = asyncio.Semaphore(_CONCURRENCY)
    total_updated = 0
    total_empty = 0

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(30.0),
        headers={"Accept": "application/json"},
    ) as client:

        async def _process(app_id: int, name: str) -> None:
            nonlocal total_updated, total_empty
            async with sem:
                try:
                    tags = await _fetch_tags(client, app_id)
                except Exception as exc:
                    log.debug("tag fetch failed for %d (%s): %s", app_id, name, exc)
                    tags = {}
                await asyncio.sleep(_REQUEST_DELAY_S)

            if not tags:
                total_empty += 1
                return

            async with sessionmaker() as write_session, write_session.begin():
                await publish_catalog_changes(write_session, app_id, {"tags": tags})
            total_updated += 1

        for chunk_start in range(0, len(rows), batch_size):
            chunk = rows[chunk_start : chunk_start + batch_size]
            tasks = [_process(int(r.app_id), str(r.name)) for r in chunk]
            await asyncio.gather(*tasks)
            log.info(
                "tag-details progress: updated=%d empty=%d processed=%d/%d",
                total_updated,
                total_empty,
                min(chunk_start + batch_size, len(rows)),
                len(rows),
            )

    return TagDetailsResult(
        total_processed=len(rows),
        total_updated=total_updated,
        total_empty=total_empty,
        elapsed_s=time.monotonic() - t0,
    )
