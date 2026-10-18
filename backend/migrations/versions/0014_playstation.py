"""Account-owned PlayStation connections and provenance-preserving evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def owner():
    return [
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column("auth_generation", sa.Uuid(), nullable=False),
    ]


def fk(name):
    return sa.ForeignKeyConstraint(
        ["steam_id", "auth_generation", "connection_id"],
        ["psn_connections.steam_id", "psn_connections.auth_generation", "psn_connections.id"],
        ondelete="CASCADE",
        name=name,
    )


def upgrade():
    op.create_table(
        "psn_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *owner(),
        sa.Column("account_id", sa.Text()),
        sa.Column("online_id", sa.Text()),
        sa.Column("credentials", sa.LargeBinary()),
        sa.Column("connect_attempt", sa.Uuid()),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["steam_id", "auth_generation"],
            ["users.steam_id", "users.auth_generation"],
            ondelete="CASCADE",
            name="fk_psn_connection_account",
        ),
        sa.UniqueConstraint("steam_id", "auth_generation", name="uq_psn_owner"),
        sa.UniqueConstraint("steam_id", "auth_generation", "id", name="uq_psn_owner_id"),
    )
    op.create_table(
        "psn_streams",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *owner(),
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("checkpoint", JSONB(), nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column(
            "available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        fk("fk_psn_stream_connection"),
        sa.UniqueConstraint("connection_id", "kind", name="uq_psn_stream"),
    )
    op.create_index("ix_psn_stream_due", "psn_streams", ["available_at"])
    op.create_table(
        "psn_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *owner(),
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("data", JSONB(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        fk("fk_psn_evidence_connection"),
        sa.UniqueConstraint("connection_id", "kind", "source_key", name="uq_psn_evidence"),
    )


def downgrade():
    op.drop_table("psn_evidence")
    op.drop_table("psn_streams")
    op.drop_table("psn_connections")
