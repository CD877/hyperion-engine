"""Account-owned Xbox Live connection, durable streams and provenance-preserving evidence.

Mirrors ``hyperion.models.psn`` exactly: the same lease/attempt columns drive the
same fenced worker, and evidence rows keep the provider payload under
``(kind, source_key, data, observed_at)``.
"""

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
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.models._private import AccountOwned, account_fk


class XboxConnection(AccountOwned, Base):
    """One Xbox identity (XUID) of an owner; an owner may hold several.

    A row with no ``account_id`` is a sign-in reservation: Microsoft has not yet said which
    account it is. The callback resolves it by XUID into an existing identity or a new one.
    """

    __tablename__ = "xbox_connections"
    __table_args__ = (
        account_fk("fk_xbox_connection_account"),
        UniqueConstraint("steam_id", "auth_generation", "account_id", name="uq_xbox_owner_account"),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_xbox_owner_id"),
        CheckConstraint(
            "link_mode IN ('signed_in', 'gamertag')", name="ck_xbox_connection_link_mode"
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[str | None] = mapped_column(Text)  # XUID; None while a sign-in is pending
    online_id: Mapped[str | None] = mapped_column(Text)  # gamertag
    # "signed_in": the owner's own Microsoft sign-in, credentials sealed below.
    # "gamertag": public lookup read with Hyperion's reader account; credentials stay None.
    link_mode: Mapped[str] = mapped_column(
        Text, nullable=False, default="signed_in", server_default="signed_in"
    )
    credentials: Mapped[bytes | None] = mapped_column(LargeBinary)
    connect_attempt: Mapped[UUID | None] = mapped_column(Uuid)
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def connection_fk(name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["steam_id", "auth_generation", "connection_id"],
        ["xbox_connections.steam_id", "xbox_connections.auth_generation", "xbox_connections.id"],
        ondelete="CASCADE",
        name=name,
    )


class XboxStream(AccountOwned, Base):
    __tablename__ = "xbox_streams"
    __table_args__ = (
        connection_fk("fk_xbox_stream_connection"),
        UniqueConstraint("connection_id", "kind", name="uq_xbox_stream"),
        Index("ix_xbox_stream_due", "available_at"),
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


class XboxEvidence(AccountOwned, Base):
    __tablename__ = "xbox_evidence"
    __table_args__ = (
        connection_fk("fk_xbox_evidence_connection"),
        UniqueConstraint("connection_id", "kind", "source_key", name="uq_xbox_evidence"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class XboxReaderCredential(Base):
    """Hyperion's own Xbox account, used to read public gamertag history.

    Operator infrastructure: a single sealed row, owned by no user, so it is outside the
    owner export/erasure inventory. The lease serialises token rotation across workers.
    """

    __tablename__ = "xbox_reader_credentials"
    __table_args__ = (CheckConstraint("id = 1", name="ck_xbox_reader_single_row"),)
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    account_id: Mapped[str | None] = mapped_column(Text)  # XUID of the reader account
    online_id: Mapped[str | None] = mapped_column(Text)  # its gamertag
    credentials: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
