from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class PlayerUnlock(Base):
    """A single stamped unlock event for a player on a specific game.

    Renamed from `PlayerAchievement` in migration 0007 to cover Steam
    achievements *and* PSN trophies, Xbox achievements, GOG achievements.
    The `source` column discriminates; `source_game_key` holds the
    per-platform game identifier (Steam app_id as text, PSN concept ID,
    Xbox TitleId, GOG game ID).

    `igdb_game_id` is the denormalised cross-platform canonical ID. Steam
    rows populate it via join on `catalog_games.igdb_game_id` (set in
    the 0007 migration; kept fresh by `python -m hyperion.catalog
    canonical-ids`). PSN / Xbox / GOG ingestion sets it directly at
    write time since `catalog_games` only holds Steam rows.
    """

    __tablename__ = "player_unlocks"
    __table_args__ = (
        Index("idx_pu_steam_source", "steam_id", "source"),
        Index("idx_pu_igdb_game", "igdb_game_id"),
        CheckConstraint(
            "source IN ('steam', 'psn', 'xbox', 'gog')",
            name="chk_pu_source",
        ),
    )

    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source: Mapped[str] = mapped_column(Text, primary_key=True, server_default="steam")
    source_game_key: Mapped[str] = mapped_column(Text, primary_key=True)
    api_name: Mapped[str] = mapped_column(Text, primary_key=True)
    igdb_game_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    achieved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    unlock_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Provider text (migration 0021). NULL means not yet observed by a sync, never "no text".
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
