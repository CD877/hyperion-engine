"""Shared public metadata for console titles that stay native in a connected history.

One row per (platform family, projection title key). Holds provider title names and
public IGDB game metadata only: no account, owner, minutes or dates. It is outside the
privacy export/erasure maps for that reason (like ``game_achievement_pcts``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class ConsoleTitleMetadata(Base):
    __tablename__ = "console_title_metadata"
    __table_args__ = (
        CheckConstraint(
            "platform_family IN ('xbox','playstation')", name="ck_console_title_family"
        ),
        CheckConstraint(
            "resolution IN ('matched','aliased','ambiguous','no_match')",
            name="ck_console_title_resolution",
        ),
        Index("idx_console_title_igdb_game", "igdb_game_id"),
    )

    platform_family: Mapped[str] = mapped_column(Text, primary_key=True)
    title_key: Mapped[str] = mapped_column(Text, primary_key=True)
    provider_name: Mapped[str] = mapped_column(Text, nullable=False)
    resolution: Mapped[str] = mapped_column(Text, nullable=False)
    match_basis: Mapped[str | None] = mapped_column(Text)
    igdb_game_id: Mapped[int | None] = mapped_column(BigInteger)
    igdb_name: Mapped[str | None] = mapped_column(Text)
    igdb_url: Mapped[str | None] = mapped_column(Text)
    igdb_game_type: Mapped[int | None] = mapped_column(SmallInteger)
    igdb_platforms: Mapped[list[int]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    first_release_year: Mapped[int | None] = mapped_column(Integer)
    steam_app_ids: Mapped[list[int]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    provider_platform_ids: Mapped[list[int]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    tags: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    raw_attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    mapping_version: Mapped[str | None] = mapped_column(Text)
    alias_version: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
