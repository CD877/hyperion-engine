from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base
from hyperion.favourites.contracts import DUEL_CHOICES, PROMPT_KEYS, TOP_FIVE
from hyperion.models._private import AccountOwned, account_fk


def _quoted(values: tuple[str, ...]) -> str:
    return ",".join(f"'{value}'" for value in values)


PROMPT_CHECK = f"prompt_key IN ({_quoted(PROMPT_KEYS)})"


class UserFavouriteRow(AccountOwned, Base):
    """The person named this game for this prompt. A shelf holds one game; the top
    five holds up to five (the service enforces the count under the account lock)."""

    __tablename__ = "user_favourites"
    __table_args__ = (
        account_fk("fk_favourite_account"),
        CheckConstraint(PROMPT_CHECK, name="ck_favourite_prompt"),
        CheckConstraint("source = 'user_report'", name="ck_favourite_source"),
        Index(
            "uq_user_favourites_one_per_shelf",
            "steam_id",
            "prompt_key",
            unique=True,
            postgresql_where=text(f"prompt_key <> '{TOP_FIVE}'"),
        ),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    prompt_key: Mapped[str] = mapped_column(Text, primary_key=True)
    app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id"), primary_key=True
    )
    declared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    source: Mapped[str] = mapped_column(Text, server_default="user_report")


class UserFavouritePassRow(AccountOwned, Base):
    """ "Not one of mine": never guessed again. Not a dislike and no taste effect."""

    __tablename__ = "user_favourite_passes"
    __table_args__ = (account_fk("fk_favourite_pass_account"),)
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id"), primary_key=True
    )
    passed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserFavouriteShelfSkipRow(AccountOwned, Base):
    """The shelf is shown again only under "Show skipped shelves"."""

    __tablename__ = "user_favourite_shelf_skips"
    __table_args__ = (
        account_fk("fk_favourite_skip_account"),
        CheckConstraint(PROMPT_CHECK, name="ck_favourite_skip_prompt"),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    prompt_key: Mapped[str] = mapped_column(Text, primary_key=True)
    skipped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserFavouriteDuelRow(AccountOwned, Base):
    """Which of two games meant more, or "Can't choose". Moves no ranking input."""

    __tablename__ = "user_favourite_duels"
    __table_args__ = (
        account_fk("fk_favourite_duel_account"),
        CheckConstraint("low_app_id < high_app_id", name="ck_favourite_duel_order"),
        CheckConstraint(f"choice IN ({_quoted(DUEL_CHOICES)})", name="ck_favourite_duel_choice"),
    )
    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    low_app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id"), primary_key=True
    )
    high_app_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalog_games.app_id"), primary_key=True
    )
    choice: Mapped[str] = mapped_column(Text)
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
