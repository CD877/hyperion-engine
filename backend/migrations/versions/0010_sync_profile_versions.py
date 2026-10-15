"""Frozen private-release schema. No imports of mutable ORM or policy definitions."""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("auth_generation", sa.Uuid(), nullable=True))
    op.add_column("users", sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True))
    bind = op.get_bind()
    for steam_id in bind.execute(sa.text("SELECT steam_id FROM users")).scalars():
        bind.execute(
            sa.text("UPDATE users SET auth_generation=:generation WHERE steam_id=:steam_id"),
            {"generation": uuid4(), "steam_id": steam_id},
        )
    op.alter_column("users", "auth_generation", nullable=False)
    op.create_unique_constraint("uq_users_generation", "users", ["steam_id", "auth_generation"])
    op.create_unique_constraint("uq_users_auth_generation", "users", ["auth_generation"])
    for name in ("canonical_input_hash", "embedding_input_hash", "embedding_encoder_version"):
        op.add_column("catalog_games", sa.Column(name, sa.Text(), nullable=True))
    op.add_column(
        "catalog_games",
        sa.Column("metadata_status", sa.Text(), nullable=False, server_default="minimal"),
    )
    op.execute("UPDATE catalog_games SET metadata_status='ready'")
    op.create_check_constraint(
        "ck_catalog_metadata_status", "catalog_games", "metadata_status IN ('minimal','ready')"
    )
    # Legacy vectors remain unverified: input/encoder columns intentionally NULL.
    # Missing catalog identities are admitted from imported records, never client input.
    op.execute(
        "INSERT INTO catalog_games (app_id,name) SELECT DISTINCT app_id, 'Steam"
        " app ' || app_id::text FROM owned_games WHERE app_id > 0 ON CONFLICT "
        "(app_id) DO NOTHING"
    )
    op.execute("""
CREATE TABLE catalog_versions (
	id INTEGER DEFAULT '1' NOT NULL,
	generation BIGINT DEFAULT '1' NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_catalog_singleton CHECK (id = 1 AND generation >= 1)
)""")
    op.execute("""
CREATE TABLE achievement_sync_coverage (
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	app_id INTEGER NOT NULL,
	last_attempt_at TIMESTAMP WITH TIME ZONE,
	last_success_at TIMESTAMP WITH TIME ZONE,
	next_due_at TIMESTAMP WITH TIME ZONE,
	last_outcome TEXT,
	attempt_count INTEGER DEFAULT '0' NOT NULL,
	PRIMARY KEY (steam_id, auth_generation, app_id),
        CONSTRAINT fk_coverage_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT ck_coverage_attempts CHECK (attempt_count >= 0),
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id)
)""")
    op.execute(
        "CREATE INDEX ix_coverage_due ON achievement_sync_coverage (steam_id, "
        "auth_generation, next_due_at, last_attempt_at, app_id)"
    )
    op.execute("""
CREATE TABLE activity_observations (
	id UUID NOT NULL,
	source_job_id UUID NOT NULL,
	app_id INTEGER NOT NULL,
	kind TEXT NOT NULL,
	source TEXT DEFAULT 'steam_sync' NOT NULL,
	before_value BIGINT NOT NULL,
	after_value BIGINT NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (id),
        CONSTRAINT fk_observation_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT uq_observation_owner_id UNIQUE (steam_id, auth_generation, id),
	CONSTRAINT uq_observation_owner_app UNIQUE (steam_id, auth_generation, id, app_id),
	CONSTRAINT uq_observation_source UNIQUE (steam_id, source_job_id, app_id, kind),
	CONSTRAINT ck_observation_kind CHECK (kind IN ('playtime_increased','ownership_first_seen')),
	CONSTRAINT ck_observation_source CHECK (source = 'steam_sync'),
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id)
)""")
    op.execute("""
CREATE TABLE catalog_features (
	feature_hash TEXT NOT NULL,
	app_id INTEGER NOT NULL,
	schema_version TEXT NOT NULL,
	name TEXT NOT NULL,
	tags JSONB NOT NULL,
	facets TEXT[] NOT NULL,
	reviews INTEGER NOT NULL,
	positive_ratio FLOAT,
	hltb_main_hours FLOAT,
	embedding FLOAT[],
	canonical_input_hash TEXT,
	embedding_input_hash TEXT,
	embedding_encoder_version TEXT,
	encoder_input JSONB,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (feature_hash),
	CONSTRAINT uq_feature_app UNIQUE (feature_hash, app_id),
	CONSTRAINT ck_feature_hash CHECK (feature_hash ~ '^[0-9a-f]{64}$'),
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id) ON DELETE RESTRICT
)""")
    op.execute("""
CREATE TABLE library_membership_snapshots (
	id UUID NOT NULL,
	revision INTEGER NOT NULL,
	complete BOOLEAN NOT NULL,
	request_app_ids INTEGER[],
	include_played_free_games BOOLEAN NOT NULL,
	game_count INTEGER NOT NULL,
	source_job_id UUID NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (id),
        CONSTRAINT fk_membership_snapshot_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT uq_membership_snapshot_owner_id UNIQUE (steam_id, auth_generation, id),
	CONSTRAINT uq_membership_revision UNIQUE (steam_id, auth_generation, revision),
	CONSTRAINT ck_membership_counts CHECK (revision > 0 AND game_count >= 0),
        CONSTRAINT ck_membership_complete_scope CHECK (NOT complete OR (request_app_ids IS
NULL AND include_played_free_games))
)""")
    op.execute("""
CREATE TABLE profile_snapshots (
	id UUID NOT NULL,
	profile_version TEXT NOT NULL,
	builder_version TEXT NOT NULL,
	ingestion_revision INTEGER NOT NULL,
	catalog_version TEXT NOT NULL,
	declared_input_revision INTEGER DEFAULT '0' NOT NULL,
	confirmed_timezone TEXT,
	as_of TIMESTAMP WITH TIME ZONE NOT NULL,
	profile JSONB NOT NULL,
	provenance JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (id),
        CONSTRAINT fk_profile_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT uq_profile_version UNIQUE (steam_id, profile_version),
	CONSTRAINT uq_profile_owner_id UNIQUE (steam_id, auth_generation, id)
)""")
    op.execute("""
CREATE TABLE sync_jobs (
	id UUID NOT NULL,
	status TEXT DEFAULT 'queued' NOT NULL,
	requested_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	snapshot_at TIMESTAMP WITH TIME ZONE NOT NULL,
	started_at TIMESTAMP WITH TIME ZONE,
	finished_at TIMESTAMP WITH TIME ZONE,
	available_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	attempt_count INTEGER DEFAULT '0' NOT NULL,
	lease_until TIMESTAMP WITH TIME ZONE,
	lease_token UUID,
	stage_checkpoints JSONB DEFAULT '{}' NOT NULL,
	achievement_checkpoint JSONB DEFAULT '{}' NOT NULL,
	error_code TEXT,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (id),
        CONSTRAINT fk_sync_account FOREIGN KEY(steam_id, auth_generation) REFERENCES users
(steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT uq_sync_owner_id UNIQUE (steam_id, auth_generation, id),
        CONSTRAINT ck_sync_status CHECK (status IN
('queued','running','succeeded','partial','blocked','failed')),
	CONSTRAINT ck_sync_attempts CHECK (attempt_count >= 0)
)""")
    op.execute("CREATE INDEX ix_sync_due ON sync_jobs (status, available_at)")
    op.execute(
        "CREATE UNIQUE INDEX uq_sync_active_user ON sync_jobs (steam_id) WHERE "
        "status IN ('queued','running')"
    )
    op.execute("""
CREATE TABLE user_data_versions (
	steam_id BIGINT NOT NULL,
	ingestion_revision INTEGER DEFAULT '0' NOT NULL,
	state_revision INTEGER DEFAULT '0' NOT NULL,
	feedback_revision INTEGER DEFAULT '0' NOT NULL,
	ownership_revision INTEGER DEFAULT '0' NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id),
        CONSTRAINT fk_versions_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT ck_versions_nonnegative CHECK (ingestion_revision >= 0 AND
state_revision >= 0 AND feedback_revision >= 0 AND ownership_revision >= 0)
)""")
    op.execute("""
CREATE TABLE current_library_memberships (
	steam_id BIGINT NOT NULL,
	app_id INTEGER NOT NULL,
	present BOOLEAN NOT NULL,
	revision INTEGER NOT NULL,
	last_seen_snapshot_id UUID NOT NULL,
	reconciled_snapshot_id UUID NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, app_id),
        CONSTRAINT fk_membership_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_membership_last_seen FOREIGN KEY(steam_id, auth_generation,
last_seen_snapshot_id) REFERENCES library_membership_snapshots (steam_id, auth_generation,
id),
        CONSTRAINT fk_membership_reconciled FOREIGN KEY(steam_id, auth_generation,
reconciled_snapshot_id) REFERENCES library_membership_snapshots (steam_id,
auth_generation, id),
	CONSTRAINT ck_membership_revision CHECK (revision > 0),
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id)
)""")
    op.execute("""
CREATE TABLE profile_source_features (
	snapshot_id UUID NOT NULL,
	app_id INTEGER NOT NULL,
	feature_hash TEXT NOT NULL,
	base_weight FLOAT NOT NULL,
    recent_weight FLOAT DEFAULT '0' NOT NULL,
	tag_contributions JSONB NOT NULL,
	facet_contributions JSONB NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (snapshot_id, app_id),
        CONSTRAINT fk_source_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_source_snapshot FOREIGN KEY(steam_id, auth_generation, snapshot_id)
REFERENCES profile_snapshots (steam_id, auth_generation, id) ON DELETE CASCADE,
        CONSTRAINT fk_source_feature FOREIGN KEY(feature_hash, app_id) REFERENCES
catalog_features (feature_hash, app_id) ON DELETE RESTRICT,
	CONSTRAINT ck_source_weight CHECK (base_weight >= 0 AND base_weight < 'Infinity'::float
AND recent_weight >= 0 AND recent_weight < 'Infinity'::float)
)""")
    op.execute("CREATE INDEX ix_source_feature ON profile_source_features (feature_hash)")
    op.execute("""
CREATE TABLE sync_requests (
	steam_id BIGINT NOT NULL,
	request_id UUID NOT NULL,
	job_id UUID NOT NULL,
	requested_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, request_id),
        CONSTRAINT fk_sync_request_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_sync_request_job FOREIGN KEY(steam_id, auth_generation, job_id)
REFERENCES sync_jobs (steam_id, auth_generation, id) ON DELETE CASCADE
)""")
    op.execute("INSERT INTO catalog_versions (id,generation) VALUES (1,1)")
    op.execute(
        "INSERT INTO user_data_versions (steam_id,auth_generation) SELECT "
        "steam_id,auth_generation FROM users"
    )
    op.execute(
        "CREATE FUNCTION hyperion_reject_immutable_update() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'immutable evidence row';"
        " END $$"
    )
    for table in (
        "catalog_features",
        "profile_snapshots",
        "profile_source_features",
        "library_membership_snapshots",
        "activity_observations",
    ):
        op.execute(
            f"CREATE TRIGGER immutable_row BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION hyperion_reject_immutable_update()"
        )


def downgrade() -> None:
    op.drop_table("sync_requests")
    op.drop_table("profile_source_features")
    op.drop_table("current_library_memberships")
    op.drop_table("user_data_versions")
    op.drop_table("sync_jobs")
    op.drop_table("profile_snapshots")
    op.drop_table("library_membership_snapshots")
    op.drop_table("catalog_features")
    op.drop_table("activity_observations")
    op.drop_table("achievement_sync_coverage")
    op.drop_table("catalog_versions")
    op.execute("DROP FUNCTION hyperion_reject_immutable_update()")
    op.drop_constraint("ck_catalog_metadata_status", "catalog_games", type_="check")
    for name in (
        "metadata_status",
        "embedding_encoder_version",
        "embedding_input_hash",
        "canonical_input_hash",
    ):
        op.drop_column("catalog_games", name)
    op.drop_constraint("uq_users_auth_generation", "users", type_="unique")
    op.drop_constraint("uq_users_generation", "users", type_="unique")
    op.drop_column("users", "auth_generation")
    op.drop_column("users", "last_active_at")
