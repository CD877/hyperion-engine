"""Many Xbox identities per account: one connection per XUID.

One person often has several Xbox accounts over the years (an old Xbox 360 gamertag,
a later one, the current sign-in). Uniqueness moves from "one Xbox connection per
owner" to "one connection per XUID per owner", so each identity keeps its own streams
and evidence and the profile unifies them. Sign-in reservations (``account_id`` NULL)
are unconstrained; the service reuses one placeholder per owner.

Downgrading requires at most one identity per owner; it is not attempted here when
more exist.
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("uq_xbox_owner", "xbox_connections", type_="unique")
    op.create_unique_constraint(
        "uq_xbox_owner_account",
        "xbox_connections",
        ["steam_id", "auth_generation", "account_id"],
    )


def downgrade():
    op.drop_constraint("uq_xbox_owner_account", "xbox_connections", type_="unique")
    op.execute(
        sa.text(
            "DELETE FROM xbox_connections a USING xbox_connections b "
            "WHERE a.steam_id = b.steam_id AND a.auth_generation = b.auth_generation "
            "AND a.account_id IS NULL AND b.account_id IS NOT NULL"
        )
    )
    op.create_unique_constraint(
        "uq_xbox_owner", "xbox_connections", ["steam_id", "auth_generation"]
    )
