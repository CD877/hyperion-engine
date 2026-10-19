"""Account-owned Xbox Live connections and provenance-preserving evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0017"
down_revision = "0016"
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
        ["xbox_connections.steam_id", "xbox_connections.auth_generation", "xbox_connections.id"],
        ondelete="CASCADE",
        name=name,
    )


def upgrade():
    op.create_table(
        "xbox_connections",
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
            name="fk_xbox_connection_account",
        ),
        sa.UniqueConstraint("steam_id", "auth_generation", name="uq_xbox_owner"),
        sa.UniqueConstraint("steam_id", "auth_generation", "id", name="uq_xbox_owner_id"),
    )
    op.create_table(
        "xbox_streams",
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
        fk("fk_xbox_stream_connection"),
        sa.UniqueConstraint("connection_id", "kind", name="uq_xbox_stream"),
    )
    op.create_index("ix_xbox_stream_due", "xbox_streams", ["available_at"])
    op.create_table(
        "xbox_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *owner(),
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("data", JSONB(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        fk("fk_xbox_evidence_connection"),
        sa.UniqueConstraint("connection_id", "kind", "source_key", name="uq_xbox_evidence"),
    )


def downgrade():
    op.drop_table("xbox_evidence")
    op.drop_table("xbox_streams")
    op.drop_table("xbox_connections")
