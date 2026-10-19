"""Hyperion-owned game/release identities and account-scoped PSN source identities.

Additive only: no existing row, key or payload is rewritten. Identities are
assigned by the explicit `python -m hyperion.catalog assign-identities` backfill.
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

REFERENCE_RULES = (
    "(provider = 'steam' AND namespace = 'app_id' AND external_id ~ '^[1-9][0-9]{0,9}$')"
    " OR (provider = 'playstation' AND namespace = 'hyperion_catalog_alias'"
    " AND external_id ~ '^playstation:[a-z0-9]+(-[a-z0-9]+)*$')"
    " OR (provider = 'playstation' AND namespace = 'product_id'"
    " AND external_id ~ '^[A-Z]{2}[0-9]{4}-(CUSA|PPSA)[0-9]{5}_[0-9]{2}-[A-Z0-9]{16}$')"
)


def created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


def upgrade() -> None:
    op.create_table(
        "hyperion_games",
        sa.Column("id", sa.Uuid(), primary_key=True),
        created_at(),
    )
    op.create_table(
        "catalog_game_identities",
        sa.Column(
            "app_id",
            sa.Integer(),
            sa.ForeignKey("catalog_games.app_id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column(
            "game_id",
            sa.Uuid(),
            sa.ForeignKey("hyperion_games.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        created_at(),
        sa.UniqueConstraint("app_id", "game_id", name="uq_catalog_game_identity_pair"),
    )
    op.create_index("ix_catalog_game_identities_game", "catalog_game_identities", ["game_id"])
    op.create_table(
        "hyperion_releases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column("catalog_app_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        created_at(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["catalog_app_id", "game_id"],
            ["catalog_game_identities.app_id", "catalog_game_identities.game_id"],
            ondelete="RESTRICT",
            name="fk_hyperion_release_catalog_game",
        ),
        sa.UniqueConstraint("catalog_app_id", "platform", name="uq_hyperion_release_platform"),
        sa.CheckConstraint("platform IN ('PC','PS4','PS5')", name="ck_hyperion_release_platform"),
        sa.CheckConstraint("length(btrim(name)) > 0", name="ck_hyperion_release_name"),
    )
    op.create_index("ix_hyperion_releases_game", "hyperion_releases", ["game_id"])
    op.create_table(
        "hyperion_provider_refs",
        sa.Column(
            "release_id",
            sa.Uuid(),
            sa.ForeignKey("hyperion_releases.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("namespace", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        created_at(),
        sa.PrimaryKeyConstraint(
            "provider", "namespace", "external_id", "release_id", name="pk_hyperion_provider_refs"
        ),
        sa.CheckConstraint(REFERENCE_RULES, name="ck_hyperion_provider_ref_type"),
    )
    op.create_index(
        "uq_hyperion_provider_ref_external",
        "hyperion_provider_refs",
        ["provider", "namespace", "external_id"],
        unique=True,
        postgresql_where=sa.text("namespace <> 'hyperion_catalog_alias'"),
    )
    op.create_index("ix_hyperion_provider_refs_release", "hyperion_provider_refs", ["release_id"])
    op.create_table(
        "psn_source_identities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column("auth_generation", sa.Uuid(), nullable=False),
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("source_kind", sa.Text(), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        created_at(),
        sa.ForeignKeyConstraint(
            ["steam_id", "auth_generation", "connection_id"],
            ["psn_connections.steam_id", "psn_connections.auth_generation", "psn_connections.id"],
            ondelete="CASCADE",
            name="fk_psn_source_identity_connection",
        ),
        sa.ForeignKeyConstraint(
            ["connection_id", "source_kind", "source_key"],
            ["psn_evidence.connection_id", "psn_evidence.kind", "psn_evidence.source_key"],
            ondelete="CASCADE",
            name="fk_psn_source_identity_evidence",
        ),
        sa.UniqueConstraint(
            "connection_id", "source_kind", "source_key", name="uq_psn_source_identity"
        ),
        sa.CheckConstraint("source_kind IN ('game','title')", name="ck_psn_source_identity_kind"),
    )


def downgrade() -> None:
    # Test-only rollback path; deployed instances roll forward (no downgrade).
    op.drop_table("psn_source_identities")
    op.drop_index("ix_hyperion_provider_refs_release", table_name="hyperion_provider_refs")
    op.drop_index("uq_hyperion_provider_ref_external", table_name="hyperion_provider_refs")
    op.drop_table("hyperion_provider_refs")
    op.drop_index("ix_hyperion_releases_game", table_name="hyperion_releases")
    op.drop_table("hyperion_releases")
    op.drop_index("ix_catalog_game_identities_game", table_name="catalog_game_identities")
    op.drop_table("catalog_game_identities")
    op.drop_table("hyperion_games")
