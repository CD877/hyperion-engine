from __future__ import annotations

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector  # type: ignore[import-untyped]
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    Text,
    column,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class CatalogGame(Base):
    __tablename__ = "catalog_games"
    __table_args__ = (
        CheckConstraint(
            "metadata_status IN ('minimal','ready','withdrawn')",
            name="ck_catalog_metadata_status",
        ),
        Index(
            "ix_catalog_tag_keys_gin",
            func.public.hyperion_catalog_tag_keys(column("tags")),
            postgresql_using="gin",
        ),
        Index("idx_catalog_positive", "positive"),
        Index("idx_catalog_igdb_game_id", "igdb_game_id"),
    )

    app_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    catalog_id: Mapped[str | None] = mapped_column(Text)
    platforms: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]")
    store_links: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    playstation_catalog_id: Mapped[str | None] = mapped_column(Text, unique=True)
    canonical_input_hash: Mapped[str | None] = mapped_column(Text)
    embedding_input_hash: Mapped[str | None] = mapped_column(Text)
    embedding_encoder_version: Mapped[str | None] = mapped_column(Text)
    # 'minimal' (identity only), 'ready' (public metadata), or 'withdrawn': a native
    # PlayStation row the IGDB catalog command invalidated. Withdrawn rows keep their key,
    # vector, identities and joins for lineage but are ineligible in every retrieval scope.
    metadata_status: Mapped[str] = mapped_column(Text, server_default="minimal")
    # The sync worker's last completed public-metadata check (hit or miss), and why the row
    # is still minimal: 'no_public_metadata' when no provider had any. NULL = not yet checked.
    metadata_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")
    positive: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    negative: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    owners_min: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    avg_playtime_forever: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cover_url: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    hltb_main_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    hltb_extra_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    hltb_completionist_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)
    # IGDB canonical IDs — populated by `python -m hyperion.catalog canonical-ids`.
    # `igdb_game_id` is the join key for cross-platform dedupe (PSN / Xbox / GOG
    # records pointing at the same canonical game). `igdb_external_game_id` is
    # the underlying external_games row, retained for debugging stale mappings.
    igdb_game_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    igdb_external_game_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    seeded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
