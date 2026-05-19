"""recommendation_feedback: per-item user response to a decision report

Revision ID: 0008
Revises: 0007
Create Date: 2026-05-13

One row per user interaction with a shown decision-report item. Columns are
denormalised (mode, rank, score, verdict, shown_reason) so analytics survive
later scorer/template tuning — feedback rows tell us what the user saw at
the time they reacted, not what the recommender would show today.

Either `app_id` or `igdb_game_id` must be non-null; both nullable so:
  - Steam-only items (no IGDB mapping yet) log via app_id
  - Cross-platform items surfaced from IGDB-only data log via igdb_game_id

Renumbered from 0007 to 0008 during the reconcile-with-main pass that
inserted main's `0005_excluded_games` ahead of our chain.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Kept in sync with USER_ACTIONS in hyperion.models.recommendation_feedback.
# When you add a value here, add it there too.
_USER_ACTIONS = (
    "already_played_elsewhere",
    "bad_pick",
    "good_pick",
    "installed",
    "interested",
    "not_interested",
    "played",
    "wishlisted",
)
_FEEDBACK_MODES = ("mixed", "mood", "playstyle", "similar")

_USER_ACTION_CHECK = (
    "user_action IN ("
    + ", ".join(repr(v) for v in _USER_ACTIONS)
    + ")"
)
_MODE_CHECK = "mode IN (" + ", ".join(repr(v) for v in _FEEDBACK_MODES) + ")"


def upgrade() -> None:
    op.create_table(
        "recommendation_feedback",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_steam_id", sa.BigInteger(), nullable=False),
        sa.Column("app_id", sa.Integer(), nullable=True),
        sa.Column("igdb_game_id", sa.BigInteger(), nullable=True),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("verdict", sa.Text(), nullable=False),
        sa.Column("shown_reason", sa.Text(), nullable=False),
        sa.Column("user_action", sa.Text(), nullable=False),
        sa.Column("feedback_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(_USER_ACTION_CHECK, name="chk_rf_user_action"),
        sa.CheckConstraint(_MODE_CHECK, name="chk_rf_mode"),
        sa.CheckConstraint(
            "app_id IS NOT NULL OR igdb_game_id IS NOT NULL",
            name="chk_rf_game_id_present",
        ),
    )
    op.create_index(
        "idx_rf_user_steam_id", "recommendation_feedback", ["user_steam_id"]
    )
    op.create_index("idx_rf_created_at", "recommendation_feedback", ["created_at"])


def downgrade() -> None:
    op.drop_index("idx_rf_created_at", table_name="recommendation_feedback")
    op.drop_index("idx_rf_user_steam_id", table_name="recommendation_feedback")
    op.drop_table("recommendation_feedback")
