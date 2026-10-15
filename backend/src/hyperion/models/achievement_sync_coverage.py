from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class AchievementSyncCoverage(AccountOwned, Base):
    __tablename__ = "achievement_sync_coverage"
    __table_args__ = (
        account_fk("fk_coverage_account"),
        CheckConstraint("attempt_count >= 0", name="ck_coverage_attempts"),
        Index(
            "ix_coverage_due",
            "steam_id",
            "auth_generation",
            "next_due_at",
            "last_attempt_at",
            "app_id",
        ),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    auth_generation: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id"), primary_key=True
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_outcome: Mapped[str | None] = mapped_column(Text)
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="0")
