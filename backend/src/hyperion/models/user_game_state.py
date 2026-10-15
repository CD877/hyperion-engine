from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class UserGameStateRow(AccountOwned, Base):
    __tablename__ = "user_game_states"
    __table_args__ = (
        account_fk("fk_state_account"),
        CheckConstraint("revision >= 1", name="ck_state_revision"),
        CheckConstraint(
            (
                "status IN "
                "('unknown','unplayed','playing','paused','completed','dropped','played_elsewhere')"
            ),
            name="ck_state_status",
        ),
        CheckConstraint(
            "enjoyment IS NULL OR enjoyment IN ('enjoyed','not_for_me')", name="ck_state_enjoyment"
        ),
        CheckConstraint(
            "char_length(note) <= 500 AND char_length(platform) <= 40", name="ck_state_lengths"
        ),
        CheckConstraint("source = 'user_report'", name="ck_state_source"),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    status: Mapped[str] = mapped_column(Text, server_default="unknown")
    excluded: Mapped[bool] = mapped_column(Boolean, server_default="false")
    enjoyment: Mapped[str | None] = mapped_column(Text)
    platform: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, server_default="user_report")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
