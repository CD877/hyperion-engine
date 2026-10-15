from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class ProfileSnapshotRow(AccountOwned, Base):
    __tablename__ = "profile_snapshots"
    __table_args__ = (
        account_fk("fk_profile_account"),
        UniqueConstraint("steam_id", "profile_version", name="uq_profile_version"),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_profile_owner_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    profile_version: Mapped[str] = mapped_column(Text)
    builder_version: Mapped[str] = mapped_column(Text)
    ingestion_revision: Mapped[int] = mapped_column(Integer)
    catalog_version: Mapped[str] = mapped_column(Text)
    declared_input_revision: Mapped[int] = mapped_column(Integer, server_default="0")
    confirmed_timezone: Mapped[str | None] = mapped_column(Text)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    profile: Mapped[dict[str, object]] = mapped_column(JSONB)
    provenance: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProfileSourceFeature(AccountOwned, Base):
    __tablename__ = "profile_source_features"
    __table_args__ = (
        account_fk("fk_source_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "snapshot_id"],
            [
                "profile_snapshots.steam_id",
                "profile_snapshots.auth_generation",
                "profile_snapshots.id",
            ],
            ondelete="CASCADE",
            name="fk_source_snapshot",
        ),
        ForeignKeyConstraint(
            ["feature_hash", "app_id"],
            ["catalog_features.feature_hash", "catalog_features.app_id"],
            ondelete="RESTRICT",
            name="fk_source_feature",
        ),
        CheckConstraint(
            "base_weight >= 0 AND base_weight < 'Infinity'::float "
            "AND recent_weight >= 0 AND recent_weight < 'Infinity'::float",
            name="ck_source_weight",
        ),
        Index("ix_source_feature", "feature_hash"),
    )
    snapshot_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    app_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    feature_hash: Mapped[str] = mapped_column(Text)
    base_weight: Mapped[float] = mapped_column(Float)
    recent_weight: Mapped[float] = mapped_column(Float, server_default="0")
    tag_contributions: Mapped[dict[str, float]] = mapped_column(JSONB)
    facet_contributions: Mapped[dict[str, float]] = mapped_column(JSONB)
