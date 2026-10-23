"""Provider text on Steam unlocks: achievement name and description.

Additive and nullable. Steam's GetPlayerAchievements already returns the localized
name and description under ``l=en``; storing them lets the completion-unlock rule cite
the achievement whose own text says the game was finished, the same way PSN trophy
definitions and Xbox achievement evidence already carry theirs. Rows fill on the next
achievement sync; NULL means not yet observed, never "no text".
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("player_unlocks", sa.Column("name", sa.Text(), nullable=True))
    op.add_column("player_unlocks", sa.Column("description", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("player_unlocks", "description")
    op.drop_column("player_unlocks", "name")
