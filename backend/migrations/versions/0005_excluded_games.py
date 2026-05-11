"""excluded_games — cross-platform "already played" blocklist

Revision ID: 0005
Revises: 0004
Create Date: 2026-05-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "excluded_games",
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column("app_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("steam_id", "app_id", name="pk_excluded_games"),
    )
    op.create_index("idx_excluded_games_steam", "excluded_games", ["steam_id"])


def downgrade() -> None:
    op.drop_index("idx_excluded_games_steam", table_name="excluded_games")
    op.drop_table("excluded_games")
