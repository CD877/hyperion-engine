"""Long-tail catalog growth from SteamSpy's full app list.

`seed` keeps SteamSpy's popular slice. This adds the next tier: apps that clear a
review-based quality floor and are not stored yet. Each one is inserted only after
its real SteamSpy tags are in hand, so retrieval never sees a half-built row. Vectors
come from the separate `embed` step, HLTB hours from `enrich`. Nothing is invented.

Resumable by construction: stored apps are skipped, committed batches survive an
interruption, and apps with no usable tags are remembered in Redis so later runs do
not spend a request on them again.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import dataclass, replace
from typing import Protocol, cast

import httpx
from redis.asyncio import Redis
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from hyperion.catalog.schemas import SteamSpyApp
from hyperion.catalog.store import upsert_catalog_batch
from hyperion.catalog.tag_details import _is_retryable, parse_tags
from hyperion.data_versions import get_catalog_version
from hyperion.ingestion.errors import SteamApiError
from hyperion.models.catalog_game import CatalogGame
from hyperion.recommender.tag_idf import _IDF_CEILING, _IDF_FLOOR, get_tag_idf

log = logging.getLogger(__name__)

_STEAMSPY_BASE = "https://steamspy.com/api.php"
_NON_GAME_NAME = re.compile(
    r"soundtrack|\bost\b|original score|\bdemo\b|playtest|dedicated server|\bdlc\b"
    r"|art ?book|season pass|expansion pass|\bsdk\b|wallpaper|\btrailer\b",
    re.IGNORECASE,
)

TagFetcher = Callable[[int], Awaitable[dict[str, int]]]


@dataclass(frozen=True)
class GrowthFloor:
    """Minimum evidence for an app to enter discovery. Measured on SteamSpy's list."""

    min_reviews: int = 20
    min_positive_ratio: float = 0.6
    min_tags: int = 3

    def admits(self, app: SteamSpyApp) -> bool:
        reviews = app.total_reviews
        ratio = app.positive / reviews if reviews else 0.0
        return (
            bool(app.name.strip())
            and reviews >= self.min_reviews
            and ratio >= self.min_positive_ratio
            and _NON_GAME_NAME.search(app.name) is None
        )

    def admits_tags(self, tags: dict[str, int]) -> bool:
        return len(tags) >= self.min_tags


def select_candidates(
    apps: Iterable[SteamSpyApp], *, floor: GrowthFloor, known: set[int]
) -> list[SteamSpyApp]:
    """Floor-passing, unknown apps, best reviewed first (ties by app id)."""
    chosen = {a.app_id: a for a in apps if a.app_id not in known and floor.admits(a)}
    return sorted(chosen.values(), key=lambda a: (-a.total_reviews, a.app_id))


class SkipStore(Protocol):
    async def load(self) -> set[int]: ...

    async def add(self, app_ids: Iterable[int]) -> None: ...


class RedisSkipStore:
    """Apps SteamSpy has no usable tags for. Expires, so they are retried eventually."""

    KEY = "hyperion:catalog-growth:v1:no-tags"

    def __init__(self, redis: Redis, ttl_s: int = 30 * 24 * 3600) -> None:
        self._redis = redis
        self._ttl = ttl_s

    async def load(self) -> set[int]:
        # redis-py types its set commands as `Awaitable[T] | T` for both clients.
        members = await cast("Awaitable[set[str]]", self._redis.smembers(self.KEY))
        return {int(value) for value in members}

    async def add(self, app_ids: Iterable[int]) -> None:
        ids = list(app_ids)
        if not ids:
            return
        await cast("Awaitable[int]", self._redis.sadd(self.KEY, *ids))
        await self._redis.expire(self.KEY, self._ttl)


def make_steamspy_tag_fetcher(
    client: httpx.AsyncClient,
    *,
    delay_s: float = 1.1,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> TagFetcher:
    """One paced SteamSpy appdetails call per app (SteamSpy asks for <= 1 request/s)."""

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        reraise=True,
    )
    async def fetch(app_id: int) -> dict[str, int]:
        if app_id <= 0:
            raise ValueError("Steam app ID must be positive")
        await sleep(delay_s)
        resp = await client.get(_STEAMSPY_BASE, params={"request": "appdetails", "appid": app_id})
        resp.raise_for_status()
        try:
            data = resp.json()
        except ValueError:
            raise SteamApiError("malformed public app metadata") from None
        if not isinstance(data, dict) or "tags" not in data:
            raise SteamApiError("missing public app tags")
        return parse_tags(data["tags"])

    return fetch


@dataclass
class GrowthResult:
    pages: int = 0
    scanned: int = 0  # distinct apps in SteamSpy's listing
    eligible: int = 0  # ... that clear the floor
    candidates: int = 0  # ... and are neither stored nor skip-listed
    attempted: int = 0  # tag requests spent this run
    inserted: int = 0
    no_tags: int = 0
    failed: int = 0
    aborted: bool = False
    elapsed_s: float = 0.0


async def grow_catalog(
    sessionmaker: async_sessionmaker[AsyncSession],
    pages: AsyncIterator[tuple[int, list[SteamSpyApp]]],
    fetch_tags: TagFetcher,
    skip: SkipStore,
    *,
    floor: GrowthFloor,
    limit: int,
    commit_every: int = 250,
    max_consecutive_failures: int = 20,
    dry_run: bool = False,
) -> GrowthResult:
    """Insert up to `limit` best-reviewed floor-passing apps, tags first, committed in batches.

    A batch commit is one catalog-version bump, which invalidates saved recommendation
    runs, so batches are large. An unexpected error propagates; committed batches stay.
    """
    t0 = time.monotonic()
    result = GrowthResult()
    listing: dict[int, SteamSpyApp] = {}
    async for _, apps in pages:
        result.pages += 1
        for listed in apps:
            listing.setdefault(listed.app_id, listed)
    result.scanned = len(listing)
    result.eligible = sum(1 for a in listing.values() if floor.admits(a))

    async with sessionmaker() as session:
        known = set(await session.scalars(select(CatalogGame.app_id)))
    known |= await skip.load()
    candidates = select_candidates(listing.values(), floor=floor, known=known)
    result.candidates = len(candidates)
    log.info(
        "listing: %d apps, %d clear the floor, %d are new (dry_run=%s)",
        result.scanned,
        result.eligible,
        result.candidates,
        dry_run,
    )
    if dry_run:
        result.elapsed_s = time.monotonic() - t0
        return result

    pending: list[SteamSpyApp] = []
    no_tags_ids: list[int] = []
    streak = 0

    async def flush() -> None:
        if not pending:
            return
        async with sessionmaker() as session, session.begin():
            await upsert_catalog_batch(session, pending)
        result.inserted += len(pending)
        pending.clear()
        log.info(
            "grow progress: inserted=%d no_tags=%d failed=%d attempted=%d/%d",
            result.inserted,
            result.no_tags,
            result.failed,
            result.attempted,
            min(limit, result.candidates),
        )

    try:
        for candidate in candidates[:limit]:
            result.attempted += 1
            try:
                tags = await fetch_tags(candidate.app_id)
            except httpx.HTTPError as exc:
                log.debug("tag fetch failed for %d: %s", candidate.app_id, exc)
                result.failed += 1
                streak += 1
                if streak >= max_consecutive_failures:
                    log.warning("aborting after %d consecutive tag-fetch failures", streak)
                    result.aborted = True
                    break
                continue
            except SteamApiError:
                tags = {}
            streak = 0
            if not floor.admits_tags(tags):
                result.no_tags += 1
                no_tags_ids.append(candidate.app_id)
                continue
            pending.append(replace(candidate, tags=tags))
            if len(pending) >= commit_every:
                await flush()
        await flush()
    finally:
        await skip.add(no_tags_ids)
    result.elapsed_s = time.monotonic() - t0
    return result


async def refresh_catalog_index(session: AsyncSession) -> dict[str, int | str]:
    """Refresh planner statistics and recompute IDF for the current catalog generation.

    The API keys its IDF cache on the catalog version, which every insert already bumped,
    so no API restart is needed. Aggregate counts only.
    """
    await session.execute(text("ANALYZE catalog_games"))
    idf = await get_tag_idf(session)
    counts = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(CatalogGame.tags != {}),
                func.count(CatalogGame.embedding),
            ).select_from(CatalogGame)
        )
    ).one()
    return {
        "catalog_rows": int(counts[0]),
        "tagged_rows": int(counts[1]),
        "embedded_rows": int(counts[2]),
        "distinct_tags": len(idf),
        "idf_at_floor": sum(1 for v in idf.values() if v <= _IDF_FLOOR),
        "idf_at_ceiling": sum(1 for v in idf.values() if v >= _IDF_CEILING),
        "catalog_version": await get_catalog_version(session),
    }
