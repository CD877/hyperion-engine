"""Shared candidate retrieval for all recommendation modes.

Runs a pgvector kNN query against the catalog, then applies four filters:
  1. Owned games (already in the user's library).
  2. Abandoned games (>2hrs playtime, no activity in 90+ days).
  3. User-excluded games (cross-platform "already played" blocklist).
  4. Low-review games (<50 total reviews).

Returns at most `pool_size` CatalogGame rows for the scorer to rank.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.excluded_game import ExcludedGame
from hyperion.models.owned_game import OwnedGame

_POOL_SIZE = 200
_MIN_REVIEWS = 50
_ABANDONED_PLAYTIME_MINUTES = 120  # >2hrs
_ABANDONED_INACTIVE_DAYS = 90


async def fetch_candidates(
    session: AsyncSession,
    steam_id: int,
    taste_embedding: list[float],
    pool_size: int = _POOL_SIZE,
) -> list[CatalogGame]:
    """Return up to pool_size catalog games closest to taste_embedding,
    excluding owned, abandoned, and low-review titles.
    """
    # 1. Owned app_ids
    owned_result = await session.execute(
        select(OwnedGame.app_id).where(OwnedGame.steam_id == steam_id)
    )
    owned_app_ids = {row[0] for row in owned_result}

    # 2. Abandoned app_ids: owned with >2hrs playtime AND no playtime in 90 days
    abandoned_cutoff = datetime.now(UTC) - timedelta(days=_ABANDONED_INACTIVE_DAYS)
    abandoned_result = await session.execute(
        select(OwnedGame.app_id).where(
            OwnedGame.steam_id == steam_id,
            OwnedGame.playtime_forever > _ABANDONED_PLAYTIME_MINUTES,
            (OwnedGame.rtime_last_played == None)  # noqa: E711
            | (OwnedGame.rtime_last_played < abandoned_cutoff),
        )
    )
    abandoned_app_ids = {row[0] for row in abandoned_result}

    # 3. User-excluded app_ids: cross-platform "already played" blocklist.
    # Steam API can't see PS5 / Xbox / Switch plays, so we let users mark
    # those games manually. Composite PK on excluded_games means the
    # lookup is a simple steam_id-filtered scan.
    excluded_result = await session.execute(
        select(ExcludedGame.app_id).where(ExcludedGame.steam_id == steam_id)
    )
    user_excluded_app_ids = {row[0] for row in excluded_result}
    excluded_ids = owned_app_ids | abandoned_app_ids | user_excluded_app_ids

    # 4. pgvector kNN — fetch a larger pool to absorb filter losses
    fetch_n = pool_size + len(excluded_ids) + 50
    knn_result = await session.execute(
        select(CatalogGame)
        .where(
            CatalogGame.embedding.isnot(None),
            CatalogGame.app_id.not_in(excluded_ids) if excluded_ids else True,  # type: ignore[arg-type]
            (CatalogGame.positive + CatalogGame.negative) >= _MIN_REVIEWS,
        )
        .order_by(CatalogGame.embedding.cosine_distance(taste_embedding))
        .limit(fetch_n)
    )
    candidates = list(knn_result.scalars())
    return candidates[:pool_size]
