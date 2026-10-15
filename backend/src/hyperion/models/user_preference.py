from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class UserPreference(AccountOwned, Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        account_fk("fk_preferences_account"),
        CheckConstraint(
            "revision >= 1 AND declared_input_revision >= 0", name="ck_preferences_revision"
        ),
        CheckConstraint(
            "typical_available_minutes IS NULL OR typical_available_minutes IN (15,30,60,120)",
            name="ck_preferences_minutes",
        ),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    declared_input_revision: Mapped[int] = mapped_column(Integer, server_default="0")
    facet_weights: Mapped[dict[str, float]] = mapped_column(JSONB, server_default="{}")
    timezone: Mapped[str | None] = mapped_column(Text)
    typical_available_minutes: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
