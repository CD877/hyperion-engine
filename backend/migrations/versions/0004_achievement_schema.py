"""player_achievements + game_achievement_pcts tables

Revision ID: 0004
Revises: 0003
Create Date: 2026-04-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "player_achievements",
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column("app_id", sa.Integer(), nullable=False),
        sa.Column("api_name", sa.Text(), nullable=False),
        sa.Column("achieved", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("unlock_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("steam_id", "app_id", "api_name"),
    )
    op.create_index("idx_pa_steam_app", "player_achievements", ["steam_id", "app_id"])

    op.create_table(
        "game_achievement_pcts",
        sa.Column("app_id", sa.Integer(), nullable=False),
        sa.Column("api_name", sa.Text(), nullable=False),
        sa.Column("percent", sa.Float(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("app_id", "api_name"),
    )
    op.create_index("idx_gap_app_id", "game_achievement_pcts", ["app_id"])


def downgrade() -> None:
    op.drop_index("idx_gap_app_id", table_name="game_achievement_pcts")
    op.drop_table("game_achievement_pcts")
    op.drop_index("idx_pa_steam_app", table_name="player_achievements")
    op.drop_table("player_achievements")
