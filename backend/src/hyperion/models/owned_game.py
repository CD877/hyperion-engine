from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class OwnedGame(Base):
    __tablename__ = "owned_games"
    __table_args__ = (Index("idx_owned_games_steam_id", "steam_id"),)

    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    playtime_forever: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    playtime_windows_forever: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    playtime_mac_forever: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    playtime_linux_forever: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    playtime_deck_forever: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    playtime_2weeks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rtime_last_played: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
