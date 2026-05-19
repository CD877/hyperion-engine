"""Recommendation feedback — one row per user interaction with a shown item.

The PR spec lists the exact columns + allowed `user_action` values. Schema
is deliberately denormalised: `score`, `verdict`, `shown_reason`, and `mode`
are duplicated from the report at submission time so feedback rows stay
analytically useful even after we tune scorers or templates and the same
candidate would now look different.

`app_id` and `igdb_game_id` are both nullable so:
  - Steam-only candidates (no IGDB mapping yet) still log under `app_id`
  - Cross-platform candidates surfaced from IGDB-only data (no Steam app_id)
    can still log under `igdb_game_id` once that path lights up

At least one of the two MUST be set — enforced by a CHECK constraint in the
migration so we never silently log a feedback row pointing at nothing.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base

# Allowed user_action values (PR spec §4). The migration also encodes these
# in a CHECK constraint; keep the two lists in sync.
USER_ACTIONS: frozenset[str] = frozenset(
    {
        "interested",
        "not_interested",
        "already_played_elsewhere",
        "wishlisted",
        "installed",
        "played",
        "good_pick",
        "bad_pick",
    }
)

# Allowed `mode` values match the recommender modes + "mixed" for decision
# reports that blend across modes.
FEEDBACK_MODES: frozenset[str] = frozenset({"similar", "playstyle", "mood", "mixed"})

# Allowed `feedback_reason` values (Taste Model v2, migration 0009). Optional
# qualifier on a user_action — answers "why?" for the (future) feedback UI.
# Kept in sync with the CHECK constraint in migration 0009.
FEEDBACK_REASONS: frozenset[str] = frozenset(
    {
        "wrong_subgenre",
        "played_and_bounced",
        "too_old",
        "wrong_series",
        "wrong_combat_style",
        "too_similar",
        "not_enough_variety",
        "already_played_elsewhere",
    }
)


class RecommendationFeedback(Base):
    __tablename__ = "recommendation_feedback"
    __table_args__ = (
        Index("idx_rf_user_steam_id", "user_steam_id"),
        Index("idx_rf_created_at", "created_at"),
        CheckConstraint(
            "user_action IN (" + ", ".join(repr(a) for a in sorted(USER_ACTIONS)) + ")",
            name="chk_rf_user_action",
        ),
        CheckConstraint(
            "mode IN (" + ", ".join(repr(m) for m in sorted(FEEDBACK_MODES)) + ")",
            name="chk_rf_mode",
        ),
        CheckConstraint(
            "feedback_reason IS NULL OR feedback_reason IN ("
            + ", ".join(repr(r) for r in sorted(FEEDBACK_REASONS))
            + ")",
            name="chk_rf_feedback_reason",
        ),
        CheckConstraint(
            "app_id IS NOT NULL OR igdb_game_id IS NOT NULL",
            name="chk_rf_game_id_present",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_steam_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    app_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    igdb_game_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    mode: Mapped[str] = mapped_column(Text, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    verdict: Mapped[str] = mapped_column(Text, nullable=False)
    shown_reason: Mapped[str] = mapped_column(Text, nullable=False)
    user_action: Mapped[str] = mapped_column(Text, nullable=False)
    feedback_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Optional "why" qualifier on user_action (Taste Model v2, migration 0009).
    # Enum-bounded by `FEEDBACK_REASONS` + DB CHECK. Empty until the
    # feedback UI ships in a later PR.
    feedback_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
