"""Shared public metadata for console titles that stay native in a connected history.

``console_title_metadata`` is shared-public, like ``game_achievement_pcts``: it carries
no ``steam_id`` or ``auth_generation`` and holds provider title names and public IGDB game
metadata only, so privacy export and erasure never touch it. The operator command
``python -m hyperion.catalog console-metadata`` fills it; no profile, request or worker
path calls IGDB.

``checked_at`` is when IGDB was last asked about the title; ``resolved_at`` is when the
decision (resolution or IGDB game) last changed, so a re-ask that confirms the same record
moves only ``checked_at``. ``alias_version`` records which reviewed alias file the row was
decided under, so a changed alias file re-asks unresolved rows. Additive; downgrade drops
the table.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def _json_default(value: str):
    return sa.text(f"'{value}'::jsonb")


def upgrade():
    op.create_table(
        "console_title_metadata",
        sa.Column("platform_family", sa.Text(), nullable=False),
        sa.Column("title_key", sa.Text(), nullable=False),
        sa.Column("provider_name", sa.Text(), nullable=False),
        sa.Column("resolution", sa.Text(), nullable=False),
        sa.Column("match_basis", sa.Text()),
        sa.Column("igdb_game_id", sa.BigInteger()),
        sa.Column("igdb_name", sa.Text()),
        sa.Column("igdb_url", sa.Text()),
        sa.Column("igdb_game_type", sa.SmallInteger()),
        sa.Column("igdb_platforms", JSONB(), nullable=False, server_default=_json_default("[]")),
        sa.Column("first_release_year", sa.Integer()),
        sa.Column("steam_app_ids", JSONB(), nullable=False, server_default=_json_default("[]")),
        sa.Column(
            "provider_platform_ids", JSONB(), nullable=False, server_default=_json_default("[]")
        ),
        sa.Column("tags", JSONB(), nullable=False, server_default=_json_default("[]")),
        sa.Column("raw_attributes", JSONB(), nullable=False, server_default=_json_default("{}")),
        sa.Column("mapping_version", sa.Text()),
        sa.Column("alias_version", sa.Text()),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("platform_family", "title_key", name="pk_console_title_metadata"),
        sa.CheckConstraint(
            "platform_family IN ('xbox','playstation')", name="ck_console_title_family"
        ),
        sa.CheckConstraint(
            "resolution IN ('matched','aliased','ambiguous','no_match')",
            name="ck_console_title_resolution",
        ),
    )
    op.create_index("idx_console_title_igdb_game", "console_title_metadata", ["igdb_game_id"])


def downgrade():
    op.drop_index("idx_console_title_igdb_game", table_name="console_title_metadata")
    op.drop_table("console_title_metadata")
