"""Provenance for PlayStation labels and native rows the IGDB catalog command writes.

``catalog_igdb_platforms`` is shared-public, like ``console_title_metadata``: one row per
catalog row ``python -m hyperion.catalog playstation-catalog`` has checked, holding the cited
IGDB record, the labels the command added (only those may later be removed by it) and the
resolution. It carries no ``steam_id`` or ``auth_generation``, so privacy export and erasure
never touch it.

The same migration widens ``ck_catalog_metadata_status`` (migration 0010) to admit
``withdrawn``: a native row the command invalidated keeps its row, key, vector, identities
and joins, but retrieval treats it as ineligible in every scope. Additive; downgrade first
sets any withdrawn row back to ``ready`` so the two-value check can be restored, then drops
the table.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "catalog_igdb_platforms",
        sa.Column("app_id", sa.BigInteger(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("resolution", sa.Text(), nullable=False),
        sa.Column("igdb_game_id", sa.BigInteger()),
        sa.Column("igdb_parent_game_id", sa.BigInteger()),
        sa.Column("igdb_url", sa.Text()),
        sa.Column("igdb_game_type", sa.SmallInteger()),
        sa.Column(
            "igdb_platforms", ARRAY(sa.Integer()), nullable=False, server_default=sa.text("'{}'")
        ),
        sa.Column(
            "added_platforms", ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'")
        ),
        sa.Column("playstation_store_url", sa.Text()),
        sa.Column("tag_map_version", sa.Text()),
        sa.Column("withdrawn_reason", sa.Text()),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("app_id", name="pk_catalog_igdb_platforms"),
        sa.ForeignKeyConstraint(
            ["app_id"], ["catalog_games.app_id"], name="fk_catalog_igdb_platforms_app"
        ),
        sa.CheckConstraint("origin IN ('steam_flag','igdb_native')", name="ck_catalog_igdb_origin"),
        sa.CheckConstraint(
            "resolution IN ('flagged','not_on_playstation','no_match','ambiguous',"
            "'shared_release','registry_owned','native_owned','published','withdrawn')",
            name="ck_catalog_igdb_resolution",
        ),
        sa.CheckConstraint(
            "withdrawn_reason IS NULL OR withdrawn_reason IN "
            "('now_on_steam','registry_owned','ambiguous','no_longer_on_playstation')",
            name="ck_catalog_igdb_withdrawn_reason",
        ),
    )
    op.create_index("idx_catalog_igdb_platforms_game", "catalog_igdb_platforms", ["igdb_game_id"])
    op.drop_constraint("ck_catalog_metadata_status", "catalog_games", type_="check")
    op.create_check_constraint(
        "ck_catalog_metadata_status",
        "catalog_games",
        "metadata_status IN ('minimal','ready','withdrawn')",
    )


def downgrade():
    op.execute("UPDATE catalog_games SET metadata_status='ready' WHERE metadata_status='withdrawn'")
    op.drop_constraint("ck_catalog_metadata_status", "catalog_games", type_="check")
    op.create_check_constraint(
        "ck_catalog_metadata_status", "catalog_games", "metadata_status IN ('minimal','ready')"
    )
    op.drop_index("idx_catalog_igdb_platforms_game", table_name="catalog_igdb_platforms")
    op.drop_table("catalog_igdb_platforms")
