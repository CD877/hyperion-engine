from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class PlaytimeSnapshot(Base):
    __tablename__ = "playtime_snapshots"
    __table_args__ = (
        UniqueConstraint("steam_id", "app_id", "snapshot_at"),
        Index("idx_snapshots_steam_app_time", "steam_id", "app_id", "snapshot_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    steam_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    app_id: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    playtime_forever: Mapped[int] = mapped_column(Integer, nullable=False)
    playtime_2weeks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rtime_last_played: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
