"""Catalog seeding orchestrator.

Pulls all SteamSpy pages, sorts by total reviews, keeps the top N,
and upserts in batches. Designed to run once (or on demand to refresh).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.client import SteamSpyClient
from hyperion.catalog.schemas import SteamSpyApp
from hyperion.catalog.store import upsert_catalog_batch

log = logging.getLogger(__name__)

_BATCH_SIZE = 500


@dataclass
class SeedResult:
    pages_fetched: int
    total_raw: int
    total_upserted: int
    elapsed_s: float


async def seed_catalog(
    session: AsyncSession,
    limit: int = 20_000,
    request_delay_s: float = 1.1,
    max_pages: int = 100,
) -> SeedResult:
    """Fetch SteamSpy catalog, take top `limit` by review count, upsert."""
    t0 = time.monotonic()

    all_apps: list[SteamSpyApp] = []
    pages_fetched = 0

    async with SteamSpyClient(request_delay_s=request_delay_s) as client:
        async for page, apps in client.stream_pages(max_pages=max_pages):
            all_apps.extend(apps)
            pages_fetched += 1
            log.info("page %d fetched — running total: %d apps", page, len(all_apps))

    log.info("all pages done (%d pages, %d raw apps)", pages_fetched, len(all_apps))

    # Sort by review count descending, take top N
    all_apps.sort(key=lambda a: a.total_reviews, reverse=True)
    selected = all_apps[:limit]

    log.info("seeding top %d apps (of %d fetched)", len(selected), len(all_apps))

    total_upserted = 0
    for i in range(0, len(selected), _BATCH_SIZE):
        batch = selected[i : i + _BATCH_SIZE]
        async with session.begin():
            upserted = await upsert_catalog_batch(session, batch)
        total_upserted += upserted
        log.info(
            "batch %d–%d upserted (%d rows)",
            i + 1,
            min(i + _BATCH_SIZE, len(selected)),
            upserted,
        )

    return SeedResult(
        pages_fetched=pages_fetched,
        total_raw=len(all_apps),
        total_upserted=total_upserted,
        elapsed_s=time.monotonic() - t0,
    )
