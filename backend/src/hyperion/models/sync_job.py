from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class SyncJob(AccountOwned, Base):
    __tablename__ = "sync_jobs"
    __table_args__ = (
        account_fk("fk_sync_account"),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_sync_owner_id"),
        CheckConstraint(
            "status IN ('queued','running','succeeded','partial','blocked','failed')",
            name="ck_sync_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_sync_attempts"),
        Index(
            "uq_sync_active_user",
            "steam_id",
            unique=True,
            postgresql_where=text("status IN ('queued','running')"),
        ),
        Index("ix_sync_due", "status", "available_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    status: Mapped[str] = mapped_column(Text, server_default="queued")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    snapshot_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="0")
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    stage_checkpoints: Mapped[dict[str, object]] = mapped_column(JSONB, server_default="{}")
    achievement_checkpoint: Mapped[dict[str, object]] = mapped_column(JSONB, server_default="{}")
    error_code: Mapped[str | None] = mapped_column(Text)


class SyncRequest(AccountOwned, Base):
    __tablename__ = "sync_requests"
    __table_args__ = (
        account_fk("fk_sync_request_account"),
        ForeignKeyConstraint(
            ["steam_id", "auth_generation", "job_id"],
            ["sync_jobs.steam_id", "sync_jobs.auth_generation", "sync_jobs.id"],
            ondelete="CASCADE",
            name="fk_sync_request_job",
        ),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    job_id: Mapped[UUID] = mapped_column(Uuid)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
