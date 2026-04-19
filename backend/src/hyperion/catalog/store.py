"""Persist catalog data to Postgres.

All SQL uses parameterized SQLAlchemy — no f-string SQL.
"""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.schemas import SteamSpyApp
from hyperion.models.catalog_game import CatalogGame


async def upsert_catalog_batch(
    session: AsyncSession, apps: list[SteamSpyApp]
) -> int:
    """Upsert a batch of SteamSpyApps. Returns the row count inserted/updated."""
    if not apps:
        return 0

    values = [
        {
            "app_id": a.app_id,
            "name": a.name,
            "tags": a.tags,
            "positive": a.positive,
            "negative": a.negative,
            "owners_min": a.owners_min,
            "avg_playtime_forever": a.avg_playtime_forever,
            "cover_url": a.cover_url,
            "updated_at": func.now(),
        }
        for a in apps
    ]

    stmt = pg_insert(CatalogGame).values(values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["app_id"],
        set_={
            "name": stmt.excluded.name,
            "tags": stmt.excluded.tags,
            "positive": stmt.excluded.positive,
            "negative": stmt.excluded.negative,
            "owners_min": stmt.excluded.owners_min,
            "avg_playtime_forever": stmt.excluded.avg_playtime_forever,
            "cover_url": stmt.excluded.cover_url,
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)
    return len(apps)
