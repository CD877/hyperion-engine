"""catalog_games: game catalog with pgvector embedding column

Revision ID: 0003
Revises: 0002
Create Date: 2026-04-19

Stores top-N Steam games seeded from SteamSpy. The `embedding` column
is nullable vector(384) — populated in the W5-6 profile module once
sentence-transformers embeddings are precomputed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector  # type: ignore[import-untyped]
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "catalog_games",
        sa.Column("app_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("positive", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("negative", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("owners_min", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("avg_playtime_forever", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cover_url", sa.Text(), nullable=False, server_default=""),
        sa.Column("hltb_main_hours", sa.Float(), nullable=True),
        sa.Column("hltb_extra_hours", sa.Float(), nullable=True),
        sa.Column("hltb_completionist_hours", sa.Float(), nullable=True),
        sa.Column("embedding", Vector(384), nullable=True),
        sa.Column(
            "seeded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("app_id"),
    )
    op.create_index("idx_catalog_positive", "catalog_games", ["positive"])


def downgrade() -> None:
    op.drop_index("idx_catalog_positive", table_name="catalog_games")
    op.drop_table("catalog_games")
