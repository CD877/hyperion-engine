"""recommendation_feedback: add nullable feedback_reason column

Revision ID: 0009
Revises: 0008
Create Date: 2026-05-16

Backend-only schema prep for richer feedback (Taste Model v2). Adds an
optional `feedback_reason` column to `recommendation_feedback`, with a
CHECK constraint pinning the allowed enum values.

UI surfacing is a separate PR. Today users only submit `user_action`;
once this column exists, a future card-feedback flow can attach a "why"
(wrong subgenre / wrong series / too similar / etc.) on top of the action.

Nullable + additive — zero risk to existing feedback rows. Existing
inserts that don't populate this column continue to work.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Kept in sync with FEEDBACK_REASONS in hyperion.models.recommendation_feedback.
# When you add a value here, add it there too.
_FEEDBACK_REASONS = (
    "already_played_elsewhere",
    "not_enough_variety",
    "played_and_bounced",
    "too_old",
    "too_similar",
    "wrong_combat_style",
    "wrong_series",
    "wrong_subgenre",
)

_FEEDBACK_REASON_CHECK = (
    "feedback_reason IS NULL OR feedback_reason IN ("
    + ", ".join(repr(v) for v in _FEEDBACK_REASONS)
    + ")"
)


def upgrade() -> None:
    op.add_column(
        "recommendation_feedback",
        sa.Column("feedback_reason", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "chk_rf_feedback_reason",
        "recommendation_feedback",
        _FEEDBACK_REASON_CHECK,
    )


def downgrade() -> None:
    op.drop_constraint(
        "chk_rf_feedback_reason", "recommendation_feedback", type_="check"
    )
    op.drop_column("recommendation_feedback", "feedback_reason")
