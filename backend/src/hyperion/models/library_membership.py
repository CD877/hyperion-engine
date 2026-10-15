from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class LibraryMembershipSnapshot(AccountOwned, Base):
    """Complete means unfiltered, include_played_free_games=true, valid provider response.

    This is imported-library membership, never proof of all Steam licenses/access.
    Partial/private responses must not create a complete snapshot or reconcile absence.
    """

    __tablename__ = "library_membership_snapshots"
    __table_args__ = (
        account_fk("fk_membership_snapshot_account"),
        UniqueConstraint(
            "steam_id", "auth_generation", "id", name="uq_membership_snapshot_owner_id"
        ),
        UniqueConstraint("steam_id", "auth_generation", "revision", name="uq_membership_revision"),
        CheckConstraint("revision > 0 AND game_count >= 0", name="ck_membership_counts"),
        CheckConstraint(
            "NOT complete OR (request_app_ids IS NULL AND include_played_free_games)",
            name="ck_membership_complete_scope",
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    revision: Mapped[int] = mapped_column(Integer)
    complete: Mapped[bool] = mapped_column(Boolean)
    request_app_ids: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    include_played_free_games: Mapped[bool] = mapped_column(Boolean)
    game_count: Mapped[int] = mapped_column(Integer)
    source_job_id: Mapped[UUID] = mapped_column(Uuid)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CurrentLibraryMembership(AccountOwned, Base):
    __tablename__ = "current_library_memberships"
    __table_args__ = (
        account_fk("fk_membership_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "last_seen_snapshot_id"],
            [
                "library_membership_snapshots.steam_id",
                "library_membership_snapshots.auth_generation",
                "library_membership_snapshots.id",
            ],
            name="fk_membership_last_seen",
        ),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "reconciled_snapshot_id"],
            [
                "library_membership_snapshots.steam_id",
                "library_membership_snapshots.auth_generation",
                "library_membership_snapshots.id",
            ],
            name="fk_membership_reconciled",
        ),
        CheckConstraint("revision > 0", name="ck_membership_revision"),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id"), primary_key=True
    )
    present: Mapped[bool] = mapped_column(Boolean)
    revision: Mapped[int] = mapped_column(Integer)
    last_seen_snapshot_id: Mapped[UUID] = mapped_column(Uuid)
    reconciled_snapshot_id: Mapped[UUID] = mapped_column(Uuid)
