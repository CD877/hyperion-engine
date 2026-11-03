"""Catalog-generation keyed IDF. Transaction-local publications never poison shared cache."""

from __future__ import annotations

import math
from asyncio import Lock

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.data_versions import get_catalog_version
from hyperion.models.catalog_game import CatalogGame

_cache: dict[str, dict[str, float]] = {}
_cache_lock = Lock()
# Clip bounds of the catalog IDF; the ceiling is also the specificity a curated
# subgenre facet ranks at when a reason chooses which shared property to name.
IDF_FLOOR = 0.3
IDF_CEILING = 3.0
_IDF_FLOOR = IDF_FLOOR
_IDF_CEILING = IDF_CEILING


async def get_tag_idf(session: AsyncSession) -> dict[str, float]:
    version = await get_catalog_version(session)
    local = session.info.get("catalog_changed", False)
    if not local and version in _cache:
        return dict(_cache[version])
    async with _cache_lock:
        if not local and version in _cache:
            return dict(_cache[version])
        total = (
            await session.scalar(
                select(func.count()).select_from(CatalogGame).where(CatalogGame.tags != {})
            )
            or 0
        )
        result = {}
        if total:
            rows = await session.execute(
                text(
                    "SELECT k AS tag, COUNT(*) AS doc_count FROM catalog_games, "
                    "jsonb_object_keys(tags) AS k WHERE tags != '{}' GROUP BY k"
                )
            )
            result = {
                row.tag: max(
                    _IDF_FLOOR,
                    min(_IDF_CEILING, math.log(float(total) / max(1.0, float(row.doc_count)))),
                )
                for row in rows
            }
        if not local:
            if len(_cache) >= 4:
                del _cache[next(iter(_cache))]
            _cache[version] = result
        return dict(result)


def reset_cache() -> None:
    _cache.clear()
