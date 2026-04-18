"""ingestion schema: player_summary, owned_games, playtime_snapshots

Revision ID: 0002
Revises: 0001
Create Date: 2026-04-18

Three tables for the Steam data ingestion pipeline (ingestion-spec §5).
No foreign key to a catalog table — app_id is a bare integer until the
catalog PR lands and backfills.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "player_summary",
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column("persona_name", sa.Text(), nullable=False),
        sa.Column("avatar_url", sa.Text(), nullable=False),
        sa.Column("profile_url", sa.Text(), nullable=False),
        sa.Column("last_logoff", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("steam_id"),
    )

    op.create_table(
        "owned_games",
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column("app_id", sa.Integer(), nullable=False),
        sa.Column("playtime_forever", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("playtime_windows_forever", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("playtime_mac_forever", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("playtime_linux_forever", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("playtime_deck_forever", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("playtime_2weeks", sa.Integer(), nullable=True),
        sa.Column("rtime_last_played", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("steam_id", "app_id"),
    )
    op.create_index("idx_owned_games_steam_id", "owned_games", ["steam_id"])

    op.create_table(
        "playtime_snapshots",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column("app_id", sa.Integer(), nullable=False),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("playtime_forever", sa.Integer(), nullable=False),
        sa.Column("playtime_2weeks", sa.Integer(), nullable=True),
        sa.Column("rtime_last_played", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("steam_id", "app_id", "snapshot_at"),
    )
    op.create_index(
        "idx_snapshots_steam_app_time",
        "playtime_snapshots",
        ["steam_id", "app_id", "snapshot_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_snapshots_steam_app_time", table_name="playtime_snapshots")
    op.drop_table("playtime_snapshots")
    op.drop_index("idx_owned_games_steam_id", table_name="owned_games")
    op.drop_table("owned_games")
    op.drop_table("player_summary")
