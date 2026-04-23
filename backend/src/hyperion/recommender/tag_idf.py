"""Inverse-document-frequency weights for catalog tags.

Generic tags ("Singleplayer", "Multiplayer") appear on nearly every game and
drown out distinctive signals (Strategy, Roguelike) when used raw inside the
Playstyle scorer's tag-overlap component. Weighting by standard log IDF makes
rare tags count more per occurrence.

The IDF map is cached in module state for the process lifetime. The catalog
changes infrequently (periodic `tag-details` backfills) and a stale cache just
means "slightly off weights" — never correctness. Restart the backend to
recompute; no invalidation logic worth the complexity at Stage A.
"""

from __future__ import annotations

import logging
import math
from asyncio import Lock

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.catalog_game import CatalogGame

log = logging.getLogger(__name__)

_cache: dict[str, float] | None = None
_cache_lock = Lock()

# Floor/ceiling keep a single runaway tag from dominating score math. Rare
# tags (doc_count=1 over 19k docs) otherwise get IDF ~10, swamping the
# profile×strength product.
_IDF_FLOOR = 0.3
_IDF_CEILING = 3.0


async def get_tag_idf(session: AsyncSession) -> dict[str, float]:
    """Return {tag: idf_weight} across the catalog. Cached after first call."""
    global _cache
    if _cache is not None:
        return _cache

    async with _cache_lock:
        if _cache is not None:  # double-check after waiting on the lock
            return _cache

        total_with_tags = (
            await session.execute(
                select(func.count())
                .select_from(CatalogGame)
                .where(CatalogGame.tags != {})
            )
        ).scalar() or 0

        if total_with_tags == 0:
            log.warning("tag_idf: no tagged catalog rows — returning empty map")
            _cache = {}
            return _cache

        # jsonb_object_keys expands JSONB keys as rows; group by tag → doc count.
        # Parameterized via bindparam-less literal SQL is fine here — no user input.
        rows = (
            await session.execute(
                text(
                    "SELECT k AS tag, COUNT(*) AS doc_count "
                    "FROM catalog_games, jsonb_object_keys(tags) AS k "
                    "WHERE tags != '{}' "
                    "GROUP BY k"
                )
            )
        ).fetchall()

        idf: dict[str, float] = {}
        n = float(total_with_tags)
        for row in rows:
            doc_count = max(1.0, float(row.doc_count))
            # Standard log IDF: log(N / df). Goes to 0 for tags present in every
            # game (log(1) = 0) — the floor reins those in so the component stays
            # in a usable range; the ceiling protects against ultra-rare tags
            # creating outsized score swings when they happen to match.
            weight = math.log(n / doc_count)
            idf[row.tag] = max(_IDF_FLOOR, min(_IDF_CEILING, weight))

        log.info(
            "tag_idf: cached %d tags (N=%d). sample: singleplayer=%.2f, strategy=%.2f",
            len(idf),
            total_with_tags,
            idf.get("Singleplayer", float("nan")),
            idf.get("Strategy", float("nan")),
        )
        _cache = idf
        return _cache


def reset_cache() -> None:
    """Clear the IDF cache. Tests use this; production relies on process restart."""
    global _cache
    _cache = None
