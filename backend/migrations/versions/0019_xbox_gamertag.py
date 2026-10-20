"""Xbox gamertag link mode and the operator-owned reader credential.

Additive only. ``xbox_connections.link_mode`` records how a connection was made
(``signed_in`` via the owner's own Microsoft sign-in, or ``gamertag`` via a public
lookup performed with Hyperion's own reader account). ``xbox_reader_credentials``
holds that single sealed reader credential; it is operator infrastructure, owned by
no user, and therefore outside the owner export/erasure inventory.
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "xbox_connections",
        sa.Column("link_mode", sa.Text(), nullable=False, server_default="signed_in"),
    )
    op.create_check_constraint(
        "ck_xbox_connection_link_mode",
        "xbox_connections",
        "link_mode IN ('signed_in', 'gamertag')",
    )
    op.create_table(
        "xbox_reader_credentials",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("account_id", sa.Text()),
        sa.Column("online_id", sa.Text()),
        sa.Column("credentials", sa.LargeBinary(), nullable=False),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("id = 1", name="ck_xbox_reader_single_row"),
    )


def downgrade():
    op.drop_table("xbox_reader_credentials")
    op.drop_constraint("ck_xbox_connection_link_mode", "xbox_connections", type_="check")
    op.drop_column("xbox_connections", "link_mode")
