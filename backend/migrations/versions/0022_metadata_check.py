"""The sync worker's public-metadata check on catalog rows: when it last completed, and why
a row is still minimal.

Additive and nullable. ``metadata_checked_at`` is the last time the worker's enrichment
stage completed a check for the app (a hit or a miss). ``metadata_outcome`` is
``no_public_metadata`` when neither SteamSpy nor the Steam store had any metadata, so the
sync job can finish and the app is asked again only after 30 days. NULL means the worker
has not completed a check, never "no metadata". A miss leaves tags, cover and status
untouched; nothing is invented.
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "catalog_games",
        sa.Column("metadata_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("catalog_games", sa.Column("metadata_outcome", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("catalog_games", "metadata_outcome")
    op.drop_column("catalog_games", "metadata_checked_at")
