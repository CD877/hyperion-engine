import time
from dataclasses import dataclass
from datetime import UTC, datetime

from hyperion.db import get_sessionmaker
from hyperion.ingestion.client import SteamApiClient
from hyperion.ingestion.store import write_ingestion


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
