"""HLTB enrichment: fills hltb_* columns on existing catalog_games rows.

Run separately after seeding — this is slow (one web request per game,
rate-limited). Designed to be safely interrupted and re-run; already-
enriched rows are skipped.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

from howlongtobeatpy import HowLongToBeat  # type: ignore[import-untyped]
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.catalog.store import publish_catalog_changes
from hyperion.models.catalog_game import CatalogGame

log = logging.getLogger(__name__)

_CONCURRENCY = 3  # parallel HLTB requests
_REQUEST_DELAY_S = 0.5  # delay between requests per worker


@dataclass
class EnrichResult:
    total_processed: int
    total_enriched: int
    total_not_found: int
    elapsed_s: float


async def _lookup_hltb(
    name: str,
) -> tuple[float | None, float | None, float | None]:
    """Return (main, extra, completionist) hours, or (None, None, None) if not found."""
    try:
        results = await HowLongToBeat().async_search(name)
    except Exception as exc:
        log.debug("hltb lookup failed for %r: %s", name, exc)
        return None, None, None

    if not results:
        return None, None, None

    best = max(results, key=lambda r: r.similarity)
    if best.similarity < 0.7:
        return None, None, None

    def _hours(val: object) -> float | None:
        try:
            return float(val) if val and float(val) > 0 else None  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    return (
        _hours(best.main_story),
        _hours(best.main_extra),
        _hours(best.completionist),
    )


async def enrich_hltb(
    sessionmaker: async_sessionmaker[AsyncSession],
    batch_size: int = 200,
) -> EnrichResult:
    """Enrich catalog_games rows that have NULL hltb_main_hours.

    Each concurrent worker gets its own session — SQLAlchemy async sessions
    are not safe for concurrent use across coroutines.
    """
    t0 = time.monotonic()

    # Fetch app_ids + names for unenriched rows on a single read session
    async with sessionmaker() as read_session:
        stmt = select(CatalogGame.app_id, CatalogGame.name).where(
            CatalogGame.hltb_main_hours.is_(None)
        )
        rows = list((await read_session.execute(stmt)).fetchall())
    log.info("enriching %d games with HLTB data (batch_size=%d)", len(rows), batch_size)

    sem = asyncio.Semaphore(_CONCURRENCY)
    total_enriched = 0
    total_not_found = 0

    async def _process(app_id: int, name: str) -> None:
        nonlocal total_enriched, total_not_found
        async with sem:
            main, extra, comp = await _lookup_hltb(name)
            await asyncio.sleep(_REQUEST_DELAY_S)

        if main is None and extra is None and comp is None:
            total_not_found += 1
            return

        async with sessionmaker() as write_session, write_session.begin():
            await publish_catalog_changes(
                write_session,
                app_id,
                {
                    "hltb_main_hours": main,
                    "hltb_extra_hours": extra,
                    "hltb_completionist_hours": comp,
                },
            )
        total_enriched += 1

    for chunk_start in range(0, len(rows), batch_size):
        chunk = rows[chunk_start : chunk_start + batch_size]
        tasks = [_process(int(r.app_id), str(r.name)) for r in chunk]
        await asyncio.gather(*tasks)
        log.info(
            "enriched %d / %d (not found: %d)",
            total_enriched,
            len(rows),
            total_not_found,
        )

    return EnrichResult(
        total_processed=len(rows),
        total_enriched=total_enriched,
        total_not_found=total_not_found,
        elapsed_s=time.monotonic() - t0,
    )
