"""Backfill IGDB canonical IDs onto catalog_games rows.

Idempotent + resumable: skips rows where `igdb_game_id` is already set or
explicitly marked as "no IGDB match" (see `_NO_MATCH_SENTINEL` below). Designed
to mirror the rest of the catalog module (`enrich.py`, `tag_details.py`):
streams unmatched rows, batches lookups against IGDB's /external_games
endpoint, writes back per-game.

Cold start (~19k catalog rows, all unmapped): ~80 IGDB batches, <60s wall.
Subsequent runs: O(new rows).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.catalog.igdb import IGDBClient
from hyperion.catalog.store import publish_catalog_changes
from hyperion.models.catalog_game import CatalogGame

log = logging.getLogger(__name__)

# Sentinel written into `igdb_external_game_id` to mark "we looked, no match
# in IGDB." Lets re-runs skip these rows instead of re-querying every time.
# 0 is safe — real external_game IDs are always positive.
_NO_MATCH_SENTINEL = 0


@dataclass
class CanonicalIdsResult:
    total_processed: int
    total_matched: int
    total_unmatched: int
    elapsed_s: float


async def backfill_canonical_ids(
    sessionmaker: async_sessionmaker[AsyncSession],
    client: IGDBClient,
    batch_size: int = 250,
    limit: int | None = None,
) -> CanonicalIdsResult:
    """Populate igdb_game_id + igdb_external_game_id on unmapped catalog rows.

    Rows already mapped (igdb_game_id IS NOT NULL) and rows already known to
    have no IGDB match (igdb_external_game_id = 0) are skipped.

    `batch_size` controls how many app_ids are submitted per IGDB request;
    250 keeps us well under the 500-result cap even when UIDs occasionally
    return duplicate external_games rows.
    """
    t0 = time.monotonic()

    async with sessionmaker() as read_session:
        stmt = select(CatalogGame.app_id).where(
            CatalogGame.app_id > 0,
            CatalogGame.igdb_game_id.is_(None),
            or_(
                CatalogGame.igdb_external_game_id.is_(None),
                CatalogGame.igdb_external_game_id != _NO_MATCH_SENTINEL,
            ),
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        app_ids = [int(r.app_id) for r in (await read_session.execute(stmt)).fetchall()]

    log.info("backfilling IGDB canonical IDs for %d catalog rows", len(app_ids))

    total_matched = 0
    total_unmatched = 0

    for chunk_start in range(0, len(app_ids), batch_size):
        chunk = app_ids[chunk_start : chunk_start + batch_size]
        matches = await client.lookup_steam_app_ids(chunk)

        # Per-app_id resolved values for the bulk UPDATE.
        # CASE WHEN matched THEN (game_id, ext_id) ELSE (NULL, 0_sentinel) END
        async with sessionmaker() as write_session, write_session.begin():
            # Matched rows: real igdb_game_id + igdb_external_game_id
            for app_id, m in matches.items():
                await publish_catalog_changes(
                    write_session,
                    app_id,
                    {
                        "igdb_game_id": m.igdb_game_id,
                        "igdb_external_game_id": m.igdb_external_game_id,
                    },
                )
            # Unmatched rows in this chunk: mark with sentinel so we don't
            # re-query on the next run.
            unmatched_ids = [a for a in chunk if a not in matches]
            if unmatched_ids:
                await write_session.execute(
                    update(CatalogGame)
                    .where(CatalogGame.app_id.in_(unmatched_ids))
                    .values(igdb_external_game_id=_NO_MATCH_SENTINEL)
                )

        total_matched += len(matches)
        total_unmatched += len(chunk) - len(matches)
        log.info(
            "canonical-ids progress: matched=%d unmatched=%d processed=%d/%d",
            total_matched,
            total_unmatched,
            min(chunk_start + batch_size, len(app_ids)),
            len(app_ids),
        )

    return CanonicalIdsResult(
        total_processed=len(app_ids),
        total_matched=total_matched,
        total_unmatched=total_unmatched,
        elapsed_s=time.monotonic() - t0,
    )


# Re-export the sentinel for tests + the CLI to assert against.
NO_MATCH_SENTINEL = _NO_MATCH_SENTINEL
__all__ = ["CanonicalIdsResult", "backfill_canonical_ids", "NO_MATCH_SENTINEL"]
