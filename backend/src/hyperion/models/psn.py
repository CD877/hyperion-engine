from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class PsnConnection(AccountOwned, Base):
    __tablename__ = "psn_connections"
    __table_args__ = (
        account_fk("fk_psn_connection_account"),
        UniqueConstraint("steam_id", "auth_generation", name="uq_psn_owner"),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_psn_owner_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[str | None] = mapped_column(Text)
    online_id: Mapped[str | None] = mapped_column(Text)
    credentials: Mapped[bytes | None] = mapped_column(LargeBinary)
    connect_attempt: Mapped[UUID | None] = mapped_column(Uuid)
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def connection_fk(name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["steam_id", "auth_generation", "connection_id"],
        ["psn_connections.steam_id", "psn_connections.auth_generation", "psn_connections.id"],
        ondelete="CASCADE",
        name=name,
    )


class PsnStream(AccountOwned, Base):
    __tablename__ = "psn_streams"
    __table_args__ = (
        connection_fk("fk_psn_stream_connection"),
        UniqueConstraint("connection_id", "kind", name="uq_psn_stream"),
        Index("ix_psn_stream_due", "available_at"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default="queued")
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error_code: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PsnEvidence(AccountOwned, Base):
    __tablename__ = "psn_evidence"
    __table_args__ = (
        connection_fk("fk_psn_evidence_connection"),
        UniqueConstraint("connection_id", "kind", "source_key", name="uq_psn_evidence"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PsnSourceIdentity(AccountOwned, Base):
    """Stable account-scoped identity of one imported PSN game record or trophy set.

    Created once and never rotated. It exists only while its evidence and
    connection exist, so disconnect and erasure remove it with that history.
    """

    __tablename__ = "psn_source_identities"
    __table_args__ = (
        connection_fk("fk_psn_source_identity_connection"),
        ForeignKeyConstraint(
            ["connection_id", "source_kind", "source_key"],
            ["psn_evidence.connection_id", "psn_evidence.kind", "psn_evidence.source_key"],
            ondelete="CASCADE",
            name="fk_psn_source_identity_evidence",
        ),
        UniqueConstraint(
            "connection_id", "source_kind", "source_key", name="uq_psn_source_identity"
        ),
        CheckConstraint("source_kind IN ('game','title')", name="ck_psn_source_identity_kind"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(Uuid)
    source_kind: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
