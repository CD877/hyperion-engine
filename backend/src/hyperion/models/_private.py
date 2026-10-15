from __future__ import annotations

from uuid import UUID

from sqlalchemy import (
    BigInteger,
    ForeignKeyConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column


class AccountOwned:
    steam_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    auth_generation: Mapped[UUID] = mapped_column(Uuid, nullable=False)


def account_fk(name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["steam_id", "auth_generation"],
        ["users.steam_id", "users.auth_generation"],
        name=name,
        ondelete="CASCADE",
    )
