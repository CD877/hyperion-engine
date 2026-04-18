"""create users table

Revision ID: 0001
Revises:
Create Date: 2026-04-18

Authoritative record of every Steam account that has logged into Hyperion.
Primary key is steam_id (BIGINT, natural key — Steam IDs are 64-bit).
Referenced from SECURITY.md §4.4 and §5.4.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("steam_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_login_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("steam_id"),
    )


def downgrade() -> None:
    op.drop_table("users")
