"""Account-owned GOG connection, durable streams and provenance-preserving evidence.

Mirrors ``hyperion.models.xbox`` exactly: the same lease/attempt columns drive the
same fenced worker, and evidence rows keep the provider payload under
``(kind, source_key, data, observed_at)``. The public-profile route stores no
credential; ``credentials`` stays nullable as the seam for a private-profile
fallback (sealed website-session cookie) that is not implemented yet.
"""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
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


class GogConnection(AccountOwned, Base):
    __tablename__ = "gog_connections"
    __table_args__ = (
        account_fk("fk_gog_connection_account"),
        UniqueConstraint("steam_id", "auth_generation", name="uq_gog_owner"),
        UniqueConstraint("steam_id", "auth_generation", "id", name="uq_gog_owner_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_id: Mapped[str | None] = mapped_column(Text)  # numeric GOG user id
    online_id: Mapped[str | None] = mapped_column(Text)  # GOG username (profile slug)
    credentials: Mapped[bytes | None] = mapped_column(LargeBinary)  # private fallback only
    connect_attempt: Mapped[UUID | None] = mapped_column(Uuid)
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def connection_fk(name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["steam_id", "auth_generation", "connection_id"],
        ["gog_connections.steam_id", "gog_connections.auth_generation", "gog_connections.id"],
        ondelete="CASCADE",
        name=name,
    )


class GogStream(AccountOwned, Base):
    __tablename__ = "gog_streams"
    __table_args__ = (
        connection_fk("fk_gog_stream_connection"),
        UniqueConstraint("connection_id", "kind", name="uq_gog_stream"),
        Index("ix_gog_stream_due", "available_at"),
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


class GogEvidence(AccountOwned, Base):
    __tablename__ = "gog_evidence"
    __table_args__ = (
        connection_fk("fk_gog_evidence_connection"),
        UniqueConstraint("connection_id", "kind", "source_key", name="uq_gog_evidence"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(Uuid)
    kind: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
