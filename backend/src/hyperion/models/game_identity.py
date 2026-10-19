"""Hyperion-owned public game/release identities over legacy catalog keys.

A game is an opaque permanent anchor. Each catalog row maps to exactly one game;
releases are per catalog row and platform; provider references are typed facts.
Rows here are never deleted or re-keyed. Names are attributes, never identity.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base

PLATFORMS = ("PC", "PS4", "PS5")
REFERENCE_RULES = (
    "(provider = 'steam' AND namespace = 'app_id' AND external_id ~ '^[1-9][0-9]{0,9}$')"
    " OR (provider = 'playstation' AND namespace = 'hyperion_catalog_alias'"
    " AND external_id ~ '^playstation:[a-z0-9]+(-[a-z0-9]+)*$')"
    " OR (provider = 'playstation' AND namespace = 'product_id'"
    " AND external_id ~ '^[A-Z]{2}[0-9]{4}-(CUSA|PPSA)[0-9]{5}_[0-9]{2}-[A-Z0-9]{16}$')"
)


class HyperionGame(Base):
    __tablename__ = "hyperion_games"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CatalogGameIdentity(Base):
    __tablename__ = "catalog_game_identities"
    __table_args__ = (
        UniqueConstraint("app_id", "game_id", name="uq_catalog_game_identity_pair"),
        Index("ix_catalog_game_identities_game", "game_id"),
    )

    app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id", ondelete="RESTRICT"), primary_key=True
    )
    game_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("hyperion_games.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HyperionRelease(Base):
    __tablename__ = "hyperion_releases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["catalog_app_id", "game_id"],
            ["catalog_game_identities.app_id", "catalog_game_identities.game_id"],
            ondelete="RESTRICT",
            name="fk_hyperion_release_catalog_game",
        ),
        UniqueConstraint("catalog_app_id", "platform", name="uq_hyperion_release_platform"),
        CheckConstraint("platform IN ('PC','PS4','PS5')", name="ck_hyperion_release_platform"),
        CheckConstraint("length(btrim(name)) > 0", name="ck_hyperion_release_name"),
        Index("ix_hyperion_releases_game", "game_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    game_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    catalog_app_id: Mapped[int] = mapped_column(Integer, nullable=False)
    platform: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HyperionProviderRef(Base):
    """Typed provider facts. Internal catalog aliases are never Sony identifiers."""

    __tablename__ = "hyperion_provider_refs"
    __table_args__ = (
        PrimaryKeyConstraint(
            "provider", "namespace", "external_id", "release_id", name="pk_hyperion_provider_refs"
        ),
        CheckConstraint(REFERENCE_RULES, name="ck_hyperion_provider_ref_type"),
        # A real provider ID identifies one release. A reviewed catalog alias names
        # one catalog entry, so it may label that entry's PS4 and PS5 releases.
        Index(
            "uq_hyperion_provider_ref_external",
            "provider",
            "namespace",
            "external_id",
            unique=True,
            postgresql_where=text("namespace <> 'hyperion_catalog_alias'"),
        ),
        Index("ix_hyperion_provider_refs_release", "release_id"),
    )

    release_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("hyperion_releases.id", ondelete="RESTRICT"), nullable=False
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    namespace: Mapped[str] = mapped_column(Text, nullable=False)
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
