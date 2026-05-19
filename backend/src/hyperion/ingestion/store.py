"""Write a complete ingestion run to the database in a single transaction.

The caller owns the transaction (session.begin()). This function never
commits. All SQL uses parameterized SQLAlchemy — no f-string SQL (SR6).
"""

from datetime import datetime

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.ingestion.parsers import (
    AchievementPctRow,
    AchievementRow,
    OwnedGameRow,
    PlayerSummaryRow,
)
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_summary import PlayerSummary
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.models.playtime_snapshot import PlaytimeSnapshot


async def write_ingestion(
    session: AsyncSession,
    snapshot_at: datetime,
    owned: list[OwnedGameRow],
    recent: dict[int, int],
    summary: PlayerSummaryRow,
) -> None:
    # 1. Upsert player_summary
    stmt = pg_insert(PlayerSummary).values(
        steam_id=summary.steam_id,
        persona_name=summary.persona_name,
        avatar_url=summary.avatar_url,
        profile_url=summary.profile_url,
        last_logoff=summary.last_logoff,
        updated_at=func.now(),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["steam_id"],
        set_={
            "persona_name": stmt.excluded.persona_name,
            "avatar_url": stmt.excluded.avatar_url,
            "profile_url": stmt.excluded.profile_url,
            "last_logoff": stmt.excluded.last_logoff,
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)

    # 2. Upsert owned_games (merge 2-week playtime)
    if owned:
        game_values = [
            {
                "steam_id": g.steam_id,
                "app_id": g.app_id,
                "playtime_forever": g.playtime_forever,
                "playtime_windows_forever": g.playtime_windows_forever,
                "playtime_mac_forever": g.playtime_mac_forever,
                "playtime_linux_forever": g.playtime_linux_forever,
                "playtime_deck_forever": g.playtime_deck_forever,
                "playtime_2weeks": recent.get(g.app_id),
                "rtime_last_played": g.rtime_last_played,
                "updated_at": func.now(),
            }
            for g in owned
        ]
        game_stmt = pg_insert(OwnedGame).values(game_values)
        game_stmt = game_stmt.on_conflict_do_update(
            index_elements=["steam_id", "app_id"],
            set_={
                "playtime_forever": game_stmt.excluded.playtime_forever,
                "playtime_windows_forever": game_stmt.excluded.playtime_windows_forever,
                "playtime_mac_forever": game_stmt.excluded.playtime_mac_forever,
                "playtime_linux_forever": game_stmt.excluded.playtime_linux_forever,
                "playtime_deck_forever": game_stmt.excluded.playtime_deck_forever,
                "playtime_2weeks": game_stmt.excluded.playtime_2weeks,
                "rtime_last_played": game_stmt.excluded.rtime_last_played,
                "updated_at": func.now(),
            },
        )
        await session.execute(game_stmt)

    # 3. Bulk insert playtime_snapshots (unique constraint handles duplicates)
    if owned:
        snapshot_values = [
            {
                "steam_id": g.steam_id,
                "app_id": g.app_id,
                "snapshot_at": snapshot_at,
                "playtime_forever": g.playtime_forever,
                "playtime_2weeks": recent.get(g.app_id),
                "rtime_last_played": g.rtime_last_played,
            }
            for g in owned
        ]
        snap_stmt = pg_insert(PlaytimeSnapshot).values(snapshot_values)
        snap_stmt = snap_stmt.on_conflict_do_nothing()
        await session.execute(snap_stmt)


async def upsert_achievements(session: AsyncSession, rows: list[AchievementRow]) -> int:
    """Write Steam unlocks into `player_unlocks` (source='steam').

    Cross-platform note: this writer hardcodes source='steam'. PSN / Xbox /
    GOG ingestion (Stage A workstream steps 3-5) will write into the same
    table with their own `source` value, `source_game_key` set to the
    native platform game ID, and `igdb_game_id` populated at write time
    from a separate IGDB lookup (catalog_games only covers Steam).
    """
    if not rows:
        return 0
    values = [
        {
            "steam_id": r.steam_id,
            "source": "steam",
            "source_game_key": str(r.app_id),
            "api_name": r.api_name,
            "achieved": r.achieved,
            "unlock_time": r.unlock_time,
            "updated_at": func.now(),
        }
        for r in rows
    ]
    stmt = pg_insert(PlayerUnlock).values(values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["steam_id", "source", "source_game_key", "api_name"],
        set_={
            "achieved": stmt.excluded.achieved,
            "unlock_time": stmt.excluded.unlock_time,
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)
    return len(rows)


async def upsert_achievement_pcts(session: AsyncSession, rows: list[AchievementPctRow]) -> int:
    if not rows:
        return 0
    values = [
        {
            "app_id": r.app_id,
            "api_name": r.api_name,
            "percent": r.percent,
            "updated_at": func.now(),
        }
        for r in rows
    ]
    stmt = pg_insert(GameAchievementPct).values(values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["app_id", "api_name"],
        set_={
            "percent": stmt.excluded.percent,
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)
    return len(rows)
