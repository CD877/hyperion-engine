from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class CatalogFeature(Base):
    "Immutable PUBLIC metadata only. Personal observations/weights belong in source/trace rows."

    __tablename__ = "catalog_features"
    __table_args__ = (
        UniqueConstraint("feature_hash", "app_id", name="uq_feature_app"),
        CheckConstraint("feature_hash ~ '^[0-9a-f]{64}$'", name="ck_feature_hash"),
    )
    feature_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id", ondelete="RESTRICT")
    )
    catalog_id: Mapped[str | None] = mapped_column(Text)
    platforms: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]")
    store_links: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    cover_url: Mapped[str | None] = mapped_column(Text)
    schema_version: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    tags: Mapped[dict[str, object]] = mapped_column(JSONB)
    facets: Mapped[list[str]] = mapped_column(ARRAY(Text))
    reviews: Mapped[int] = mapped_column(Integer)
    positive_ratio: Mapped[float | None] = mapped_column(Float)
    hltb_main_hours: Mapped[float | None] = mapped_column(Float)
    embedding: Mapped[list[float] | None] = mapped_column(ARRAY(Float))
    canonical_input_hash: Mapped[str | None] = mapped_column(Text)
    embedding_input_hash: Mapped[str | None] = mapped_column(Text)
    embedding_encoder_version: Mapped[str | None] = mapped_column(Text)
    encoder_input: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
