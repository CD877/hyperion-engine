from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    LargeBinary,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class PlatformIdentity(Base):
    """Per-user auth + identity binding for a non-Steam platform.

    Steam's identity lives on `users.steam_id` and is established via the
    Steam OpenID flow (no per-user secret to store); this table holds the
    (user_steam_id, platform, external_id) tuples for PSN / Xbox / GOG /
    Epic. `auth_payload_encrypted` is the encrypted long-lived auth
    payload — NPSSO cookie for PSN, XSTS/XAU for Xbox, etc. — encrypted
    at the app layer before insert (BYTEA at rest).

    Per CLAUDE.md "Cross-platform ingestion" Q3: Stage A is single-user.
    The user pastes their NPSSO once via `just psn-refresh` and the
    library handles short-lived access-token refresh from there. Multi-
    user productionisation (Stripe + auth UX) is Stage B.
    """

    __tablename__ = "platform_identities"
    __table_args__ = (
        Index("idx_pi_user_steam_id", "user_steam_id"),
        CheckConstraint(
            "platform IN ('steam', 'psn', 'xbox', 'gog')",
            name="chk_pi_platform",
        ),
    )

    user_steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    auth_payload_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True
    )
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
