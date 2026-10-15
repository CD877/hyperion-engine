from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Integer,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class UserDataVersion(AccountOwned, Base):
    __tablename__ = "user_data_versions"
    __table_args__ = (
        account_fk("fk_versions_account"),
        CheckConstraint(
            (
                "ingestion_revision >= 0 AND state_revision >= 0 AND feedback_revision "
                ">= 0 AND ownership_revision >= 0"
            ),
            name="ck_versions_nonnegative",
        ),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ingestion_revision: Mapped[int] = mapped_column(Integer, server_default="0")
    state_revision: Mapped[int] = mapped_column(Integer, server_default="0")
    feedback_revision: Mapped[int] = mapped_column(Integer, server_default="0")
    ownership_revision: Mapped[int] = mapped_column(Integer, server_default="0")


class CatalogVersion(Base):
    __tablename__ = "catalog_versions"
    __table_args__ = (CheckConstraint("id = 1 AND generation >= 1", name="ck_catalog_singleton"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, server_default="1")
    generation: Mapped[int] = mapped_column(BigInteger, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
