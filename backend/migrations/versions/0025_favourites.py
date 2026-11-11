"""Declared favourites: four account-owned tables (spec 2026-11-11).

``user_favourites`` holds what a person named for a prompt (the top five, or one of ten
shelves). ``user_favourite_passes`` ("not one of mine"), ``user_favourite_shelf_skips`` and
``user_favourite_duels`` record answers that move no ranking input. Every table is owned by
the ``(steam_id, auth_generation)`` account lifetime and cascades on erasure, so privacy
export and erasure cover them through ``privacy/tables.py``. Additive; downgrade drops the
four tables. Frozen SQL: no imports of mutable ORM or policy definitions, so the prompt list
below is a copy and a later change to it needs its own migration.
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

_PROMPTS = (
    "'top_five','made_me_a_gamer','first_time_again','comfort','story','world',"
    "'hidden_gem','took_over','proudest','soundtrack','changed_games'"
)


def upgrade() -> None:
    op.execute(f"""
CREATE TABLE user_favourites (
	steam_id BIGINT NOT NULL,
	prompt_key TEXT NOT NULL,
	app_id INTEGER NOT NULL,
	declared_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	source TEXT DEFAULT 'user_report' NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, prompt_key, app_id),
	CONSTRAINT fk_favourite_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT ck_favourite_prompt CHECK (prompt_key IN ({_PROMPTS})),
	CONSTRAINT ck_favourite_source CHECK (source = 'user_report'),
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id)
)""")
    op.execute(
        "CREATE UNIQUE INDEX uq_user_favourites_one_per_shelf ON user_favourites "
        "(steam_id, prompt_key) WHERE prompt_key <> 'top_five'"
    )
    op.execute("""
CREATE TABLE user_favourite_passes (
	steam_id BIGINT NOT NULL,
	app_id INTEGER NOT NULL,
	passed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, app_id),
	CONSTRAINT fk_favourite_pass_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id)
)""")
    op.execute(f"""
CREATE TABLE user_favourite_shelf_skips (
	steam_id BIGINT NOT NULL,
	prompt_key TEXT NOT NULL,
	skipped_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, prompt_key),
	CONSTRAINT fk_favourite_skip_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT ck_favourite_skip_prompt CHECK (prompt_key IN ({_PROMPTS}))
)""")
    op.execute("""
CREATE TABLE user_favourite_duels (
	steam_id BIGINT NOT NULL,
	low_app_id INTEGER NOT NULL,
	high_app_id INTEGER NOT NULL,
	choice TEXT NOT NULL,
	answered_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, low_app_id, high_app_id),
	CONSTRAINT fk_favourite_duel_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT ck_favourite_duel_order CHECK (low_app_id < high_app_id),
	CONSTRAINT ck_favourite_duel_choice CHECK (choice IN ('low','high','neither')),
	FOREIGN KEY(low_app_id) REFERENCES catalog_games (app_id),
	FOREIGN KEY(high_app_id) REFERENCES catalog_games (app_id)
)""")


def downgrade() -> None:
    for table in (
        "user_favourite_duels",
        "user_favourite_shelf_skips",
        "user_favourite_passes",
        "user_favourites",
    ):
        op.execute(f"DROP TABLE {table}")
