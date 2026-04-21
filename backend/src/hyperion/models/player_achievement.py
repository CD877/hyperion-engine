from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Index, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class PlayerAchievement(Base):
    __tablename__ = "player_achievements"
    __table_args__ = (Index("idx_pa_steam_app", "steam_id", "app_id"),)

    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    api_name: Mapped[str] = mapped_column(Text, primary_key=True)
    achieved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    unlock_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
