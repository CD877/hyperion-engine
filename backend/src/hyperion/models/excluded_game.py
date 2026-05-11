"""User-maintained exclusion list for cross-platform play.

Steam API has zero visibility into PS5 / Xbox / Switch / Nintendo Online /
GeForce Now plays. Without this table, recommendations cheerfully suggest
RE2 even though the user played it to death on PS5.

The user owns the data: rows live and die by their own action. There's no
automatic seeding from third-party APIs (those need OAuth, are Stage B+);
this is the manual-but-effective floor.

Composite PK on (steam_id, app_id) — a user can't exclude the same game
twice; re-adding overwrites optional platform/notes via upsert semantics
in the route layer.
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, PrimaryKeyConstraint, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class ExcludedGame(Base):
    __tablename__ = "excluded_games"
    __table_args__ = (
        PrimaryKeyConstraint("steam_id", "app_id", name="pk_excluded_games"),
        Index("idx_excluded_games_steam", "steam_id"),
    )

    steam_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    app_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Free-text label so the user can record where they played it without
    # us pretending to know the full universe of platforms. e.g. "PS5",
    # "Switch", "borrowed", "watched a friend play it". Optional.
    platform: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
