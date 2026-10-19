"""Add platform catalog metadata without rewriting retained feature hashes."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("catalog_games", "catalog_features"):
        op.add_column(table, sa.Column("catalog_id", sa.Text(), nullable=True))
        op.add_column(
            table, sa.Column("platforms", postgresql.JSONB(), nullable=False, server_default="[]")
        )
        op.add_column(
            table, sa.Column("store_links", postgresql.JSONB(), nullable=False, server_default="[]")
        )
    op.add_column("catalog_games", sa.Column("playstation_catalog_id", sa.Text(), nullable=True))
    op.create_unique_constraint(
        "uq_catalog_games_playstation_catalog_id", "catalog_games", ["playstation_catalog_id"]
    )
    op.add_column("catalog_features", sa.Column("cover_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("catalog_features", "cover_url")
    op.drop_constraint("uq_catalog_games_playstation_catalog_id", "catalog_games", type_="unique")
    op.drop_column("catalog_games", "playstation_catalog_id")
    for table in ("catalog_features", "catalog_games"):
        for column in ("store_links", "platforms", "catalog_id"):
            op.drop_column(table, column)
