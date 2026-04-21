from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Index, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class GameAchievementPct(Base):
    __tablename__ = "game_achievement_pcts"
    __table_args__ = (Index("idx_gap_app_id", "app_id"),)

    app_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    api_name: Mapped[str] = mapped_column(Text, primary_key=True)
    percent: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
