"""Frozen private-release schema. No imports of mutable ORM or policy definitions."""

import json

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE user_game_states (
	steam_id BIGINT NOT NULL,
	app_id INTEGER NOT NULL,
	revision INTEGER DEFAULT '1' NOT NULL,
	status TEXT DEFAULT 'unknown' NOT NULL,
	excluded BOOLEAN DEFAULT 'false' NOT NULL,
	enjoyment TEXT,
	platform TEXT,
	note TEXT,
	source TEXT DEFAULT 'user_report' NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, app_id),
        CONSTRAINT fk_state_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT ck_state_revision CHECK (revision >= 1),
        CONSTRAINT ck_state_status CHECK (status IN
('unknown','unplayed','playing','paused','completed','dropped','played_elsewhere')),
        CONSTRAINT ck_state_enjoyment CHECK (enjoyment IS NULL OR enjoyment IN
('enjoyed','not_for_me')),
	CONSTRAINT ck_state_lengths CHECK (char_length(note) <= 500 AND char_length(platform) <= 40),
	CONSTRAINT ck_state_source CHECK (source = 'user_report'),
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id)
)""")
    op.execute("""
CREATE TABLE user_preferences (
	steam_id BIGINT NOT NULL,
	revision INTEGER DEFAULT '1' NOT NULL,
	declared_input_revision INTEGER DEFAULT '0' NOT NULL,
	facet_weights JSONB DEFAULT '{}' NOT NULL,
	timezone TEXT,
	typical_available_minutes INTEGER,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id),
        CONSTRAINT fk_preferences_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT ck_preferences_revision CHECK (revision >= 1 AND declared_input_revision >= 0),
        CONSTRAINT ck_preferences_minutes CHECK (typical_available_minutes IS NULL OR
typical_available_minutes IN (15,30,60,120))
)""")
    # Frozen compatibility seed; do not import changing application preferences.
    weights = {
        "netherrealm_cinematic_fighter": 0.4,
        "traditional_2d_fighter": 1.3,
        "anime_fighter": 1.3,
        "tag_fighter": 1.3,
        "arena_fighter": 1.1,
        "jrpg": 1.2,
        "action_rpg": 1.2,
        "open_world_rpg": 1.15,
        "party_based_rpg": 1.15,
        "tactical_rpg": 1.15,
    }
    op.get_bind().execute(
        sa.text(
            "INSERT INTO user_preferences (steam_id,auth_generation,facet_weights) "
            "SELECT steam_id,auth_generation,CAST(:weights AS jsonb) FROM users "
            "WHERE steam_id=76561198000001001 ON CONFLICT DO NOTHING"
        ),
        {"weights": json.dumps(weights)},
    )
    op.execute(
        "INSERT INTO catalog_games (app_id,name) SELECT DISTINCT "
        "e.app_id,'Steam app ' || e.app_id::text FROM excluded_games e JOIN "
        "users u ON e.steam_id=u.steam_id WHERE e.app_id > 0 ON CONFLICT "
        "(app_id) DO NOTHING"
    )
    # Keep legacy rows byte-for-byte, including overlength text; bounded new fields
    # carry the compatible prefix. No legacy feedback becomes a state or outcome.
    op.execute(
        "INSERT INTO user_game_states "
        "(steam_id,auth_generation,app_id,excluded,platform,note,updated_at) "
        "SELECT "
        "e.steam_id,u.auth_generation,e.app_id,true,left(e.platform,40),left(e.notes,500),e.created_at"
        " FROM excluded_games e JOIN users u ON u.steam_id=e.steam_id JOIN "
        "catalog_games c ON c.app_id=e.app_id WHERE e.app_id > 0 ON CONFLICT DO"
        " NOTHING"
    )


def downgrade() -> None:
    op.drop_table("user_preferences")
    op.drop_table("user_game_states")
