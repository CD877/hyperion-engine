"""catalog_games: add igdb_game_id + igdb_external_game_id (canonical cross-platform IDs)

Revision ID: 0006
Revises: 0005
Create Date: 2026-05-11

Adds nullable IGDB columns to `catalog_games` so Steam app_ids can be
mapped onto IGDB's canonical cross-platform game IDs. The join key
(`igdb_game_id`) is what future PSN / Xbox / GOG ingestion will reference
to dedupe a player's ownership across stores. Populated by
`python -m hyperion.catalog canonical-ids`.

Note: renumbered from 0005 to 0006 when this worktree was reconciled with
main's `0005_excluded_games` (the prior manually-maintained "already played"
blocklist). excluded_games and our cross-platform chain are additive and
coexist without overlap.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "catalog_games",
        sa.Column("igdb_game_id", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "catalog_games",
        sa.Column("igdb_external_game_id", sa.BigInteger(), nullable=True),
    )
    op.create_index("idx_catalog_igdb_game_id", "catalog_games", ["igdb_game_id"])


def downgrade() -> None:
    op.drop_index("idx_catalog_igdb_game_id", table_name="catalog_games")
    op.drop_column("catalog_games", "igdb_external_game_id")
    op.drop_column("catalog_games", "igdb_game_id")
