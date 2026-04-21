import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime

from hyperion.db import get_sessionmaker
from hyperion.ingestion.client import SteamApiClient
from hyperion.ingestion.store import upsert_achievement_pcts, upsert_achievements, write_ingestion

log = logging.getLogger(__name__)


@dataclass
class IngestionReport:
    snapshot_at: datetime
    game_count: int
    recent_count: int
    elapsed_ms: int

    def __str__(self) -> str:
        return (
            f"snapshot_at={self.snapshot_at.isoformat()} "
            f"games={self.game_count} recent={self.recent_count} "
            f"elapsed_ms={self.elapsed_ms}"
        )


async def ingest_once(steam_id: int) -> IngestionReport:
    start = time.monotonic()
    snapshot_at = datetime.now(UTC)

    async with SteamApiClient() as client:
        owned = await client.get_owned_games(steam_id)
        recent = await client.get_recently_played(steam_id)
        summary = await client.get_player_summary(steam_id)

    async with get_sessionmaker()() as session, session.begin():
        await write_ingestion(session, snapshot_at, owned, recent, summary)

    return IngestionReport(
        snapshot_at=snapshot_at,
        game_count=len(owned),
        recent_count=len(recent),
        elapsed_ms=int((time.monotonic() - start) * 1000),
    )


@dataclass
class AchievementReport:
    games_processed: int
    achievement_rows: int
    pct_rows: int
    elapsed_ms: int

    def __str__(self) -> str:
        return (
            f"games={self.games_processed} achievements={self.achievement_rows} "
            f"pcts={self.pct_rows} elapsed_ms={self.elapsed_ms}"
        )


async def ingest_achievements(steam_id: int, top_n: int = 50) -> AchievementReport:
    """Fetch achievement data for the top_n most-played games and upsert into DB."""
    start = time.monotonic()

    async with get_sessionmaker()() as session:
        from sqlalchemy import select

        from hyperion.models.owned_game import OwnedGame

        result = await session.execute(
            select(OwnedGame.app_id)
            .where(OwnedGame.steam_id == steam_id)
            .order_by(OwnedGame.playtime_forever.desc())
            .limit(top_n)
        )
        app_ids = [row[0] for row in result]

    if not app_ids:
        return AchievementReport(0, 0, 0, int((time.monotonic() - start) * 1000))

    all_achievements = []
    all_pcts = []

    async with SteamApiClient() as client:
        for app_id in app_ids:
            try:
                achievements = await client.get_player_achievements(steam_id, app_id)
                pcts = await client.get_achievement_percentages(app_id)
                all_achievements.extend(achievements)
                all_pcts.extend(pcts)
            except Exception:
                log.warning("achievement fetch failed", extra={"app_id": app_id})
            await asyncio.sleep(0.5)

    async with get_sessionmaker()() as session, session.begin():
        ach_count = await upsert_achievements(session, all_achievements)
        pct_count = await upsert_achievement_pcts(session, all_pcts)

    return AchievementReport(
        games_processed=len(app_ids),
        achievement_rows=ach_count,
        pct_rows=pct_count,
        elapsed_ms=int((time.monotonic() - start) * 1000),
    )
