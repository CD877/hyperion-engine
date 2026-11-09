"""Provenance for the PlayStation labels and native rows the IGDB catalog command writes.

One row per catalog row ``python -m hyperion.catalog playstation-catalog`` has checked.
Holds public IGDB facts only: no account, owner, minutes or dates, so it is outside the
privacy export/erasure maps (like ``console_title_metadata``).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base

ORIGINS = ("steam_flag", "igdb_native")
RESOLUTIONS = (
    "flagged",
    "not_on_playstation",
    "no_match",
    "ambiguous",
    "shared_release",
    "registry_owned",
    "native_owned",
    "published",
    "withdrawn",
)
WITHDRAWN_REASONS = ("now_on_steam", "registry_owned", "ambiguous", "no_longer_on_playstation")


def _in_list(values: tuple[str, ...]) -> str:
    return ",".join(f"'{value}'" for value in values)


class CatalogIgdbPlatform(Base):
    __tablename__ = "catalog_igdb_platforms"
    __table_args__ = (
        CheckConstraint(f"origin IN ({_in_list(ORIGINS)})", name="ck_catalog_igdb_origin"),
        CheckConstraint(
            f"resolution IN ({_in_list(RESOLUTIONS)})", name="ck_catalog_igdb_resolution"
        ),
        CheckConstraint(
            f"withdrawn_reason IS NULL OR withdrawn_reason IN ({_in_list(WITHDRAWN_REASONS)})",
            name="ck_catalog_igdb_withdrawn_reason",
        ),
        Index("idx_catalog_igdb_platforms_game", "igdb_game_id"),
    )

    app_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("catalog_games.app_id", name="fk_catalog_igdb_platforms_app"),
        primary_key=True,
    )
    origin: Mapped[str] = mapped_column(Text, nullable=False)
    resolution: Mapped[str] = mapped_column(Text, nullable=False)
    igdb_game_id: Mapped[int | None] = mapped_column(BigInteger)
    igdb_parent_game_id: Mapped[int | None] = mapped_column(BigInteger)
    igdb_url: Mapped[str | None] = mapped_column(Text)
    igdb_game_type: Mapped[int | None] = mapped_column(SmallInteger)
    igdb_platforms: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), nullable=False, server_default=text("'{}'")
    )
    added_platforms: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'")
    )
    playstation_store_url: Mapped[str | None] = mapped_column(Text)
    tag_map_version: Mapped[str | None] = mapped_column(Text)
    withdrawn_reason: Mapped[str | None] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
