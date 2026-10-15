"""Frozen private-release schema. No imports of mutable ORM or policy definitions."""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE recommendation_runs (
	id UUID NOT NULL,
	profile_snapshot_id UUID NOT NULL,
	mode TEXT NOT NULL,
	scope TEXT DEFAULT 'library' NOT NULL,
	context JSONB NOT NULL,
	as_of TIMESTAMP WITH TIME ZONE NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	cache_key TEXT NOT NULL,
	versions JSONB NOT NULL,
	policy_version TEXT NOT NULL,
	sampling_seed TEXT NOT NULL,
	force_refresh BOOLEAN NOT NULL,
	content JSONB NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (id),
        CONSTRAINT fk_run_account FOREIGN KEY(steam_id, auth_generation) REFERENCES users
(steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT uq_run_owner_id UNIQUE (steam_id, auth_generation, id),
        CONSTRAINT fk_run_profile FOREIGN KEY(steam_id, auth_generation,
profile_snapshot_id) REFERENCES profile_snapshots (steam_id, auth_generation, id),
	CONSTRAINT ck_run_mode CHECK (mode IN ('similar','playstyle','mood')),
	CONSTRAINT ck_run_scope CHECK (scope IN ('library','discovery','either'))
)""")
    op.execute(
        "CREATE INDEX ix_run_owner_created ON recommendation_runs (steam_id, "
        "auth_generation, created_at)"
    )
    op.execute("""
CREATE TABLE generation_claims (
	id UUID NOT NULL,
	normalized_key TEXT NOT NULL,
	lease_token UUID NOT NULL,
	lease_until TIMESTAMP WITH TIME ZONE NOT NULL,
	attempt_count INTEGER DEFAULT '1' NOT NULL,
	status TEXT DEFAULT 'running' NOT NULL,
	run_id UUID,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (id),
        CONSTRAINT fk_claim_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
	CONSTRAINT uq_claim_generation_key UNIQUE (steam_id, auth_generation, normalized_key),
        CONSTRAINT fk_claim_run FOREIGN KEY(steam_id, auth_generation, run_id) REFERENCES
recommendation_runs (steam_id, auth_generation, id) ON DELETE CASCADE,
	CONSTRAINT ck_claim_status CHECK (status IN ('running','succeeded','failed')),
	CONSTRAINT ck_claim_attempts CHECK (attempt_count > 0),
	CONSTRAINT ck_claim_result CHECK ((status = 'succeeded') = (run_id IS NOT NULL))
)""")
    op.execute("CREATE INDEX ix_claim_expiry ON generation_claims (status, lease_until)")
    op.execute("""
CREATE TABLE recommendation_candidate_features (
	run_id UUID NOT NULL,
	app_id INTEGER NOT NULL,
	feature_hash TEXT NOT NULL,
	position INTEGER NOT NULL,
	trace JSONB NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (run_id, app_id),
        CONSTRAINT fk_candidate_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_candidate_run FOREIGN KEY(steam_id, auth_generation, run_id)
REFERENCES recommendation_runs (steam_id, auth_generation, id) ON DELETE CASCADE,
        CONSTRAINT fk_candidate_feature FOREIGN KEY(feature_hash, app_id) REFERENCES
catalog_features (feature_hash, app_id) ON DELETE RESTRICT,
	CONSTRAINT uq_candidate_position UNIQUE (run_id, position),
	CONSTRAINT ck_candidate_position CHECK (position BETWEEN 1 AND 300)
)""")
    op.execute(
        "CREATE INDEX ix_candidate_feature ON recommendation_candidate_features (feature_hash)"
    )
    op.execute("""
CREATE TABLE recommendation_impressions (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	app_id INTEGER NOT NULL,
	position INTEGER NOT NULL,
	ownership TEXT NOT NULL,
	shown_reason TEXT NOT NULL,
	verdict TEXT,
	content JSONB NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (id),
        CONSTRAINT fk_impression_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_impression_run FOREIGN KEY(steam_id, auth_generation, run_id)
REFERENCES recommendation_runs (steam_id, auth_generation, id) ON DELETE CASCADE,
	CONSTRAINT uq_impression_owner_id UNIQUE (steam_id, auth_generation, id),
	CONSTRAINT uq_impression_owner_run UNIQUE (steam_id, auth_generation, run_id, id),
	CONSTRAINT uq_impression_owner_app UNIQUE (steam_id, auth_generation, id, app_id),
	CONSTRAINT uq_impression_position UNIQUE (run_id, position),
	CONSTRAINT uq_impression_app UNIQUE (run_id, app_id),
	CONSTRAINT ck_impression_position CHECK (position BETWEEN 1 AND 24),
	CONSTRAINT ck_impression_ownership CHECK (ownership IN ('owned','unowned','unknown')),
	FOREIGN KEY(app_id) REFERENCES catalog_games (app_id)
)""")
    op.execute("""
CREATE TABLE recommendation_requests (
	steam_id BIGINT NOT NULL,
	request_id UUID NOT NULL,
	run_id UUID NOT NULL,
	payload_hash TEXT NOT NULL,
	last_requested_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, request_id),
        CONSTRAINT fk_run_request_account FOREIGN KEY(steam_id, auth_generation)
REFERENCES users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_request_run FOREIGN KEY(steam_id, auth_generation, run_id)
REFERENCES recommendation_runs (steam_id, auth_generation, id) ON DELETE CASCADE
)""")
    op.execute(
        "CREATE INDEX ix_run_current ON recommendation_requests (steam_id, "
        "auth_generation, last_requested_at)"
    )
    op.execute("""
CREATE TABLE recommendation_events (
	event_id UUID NOT NULL,
	run_id UUID NOT NULL,
	impression_id UUID NOT NULL,
	kind TEXT NOT NULL,
	source TEXT NOT NULL,
	payload_hash TEXT NOT NULL,
	note TEXT,
	reason TEXT,
	scope TEXT,
	expires_at TIMESTAMP WITH TIME ZONE,
	recorded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (steam_id, event_id),
        CONSTRAINT fk_event_account FOREIGN KEY(steam_id, auth_generation) REFERENCES
users (steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_event_impression FOREIGN KEY(steam_id, auth_generation, run_id,
impression_id) REFERENCES recommendation_impressions (steam_id, auth_generation, run_id,
id) ON DELETE CASCADE,
	CONSTRAINT uq_event_user_id UNIQUE (steam_id, event_id),
        CONSTRAINT ck_event_kind_source CHECK ((kind IN
('impression_visible','why_opened','store_opened','dismissed') AND source =
'client_interaction') OR (kind IN ('intended_play','intended_buy','intended_wishlist','sta
rted_reported','enjoyed_reported','returned_reported','bought_reported','wishlisted_report
ed') AND source = 'user_report')),
	CONSTRAINT ck_event_note CHECK (char_length(note) <= 500),
        CONSTRAINT ck_event_dismissal CHECK ((kind = 'dismissed' AND scope IS NOT NULL AND scope IN
('this_run','until_tomorrow') AND (reason IS NULL OR reason IN ('not_tonight','not_interes
ted','wrong_subgenre','wrong_combat_style','too_old','already_known','already_played_elsew
here','other'))) OR (kind <> 'dismissed' AND scope IS NULL AND reason IS NULL AND
expires_at IS NULL))
)""")
    op.execute("""
CREATE TABLE recommendation_observation_links (
	observation_id UUID NOT NULL,
	impression_id UUID NOT NULL,
	app_id INTEGER NOT NULL,
	attribution_kind TEXT NOT NULL,
	steam_id BIGINT NOT NULL,
	auth_generation UUID NOT NULL,
	PRIMARY KEY (observation_id, impression_id),
        CONSTRAINT fk_link_account FOREIGN KEY(steam_id, auth_generation) REFERENCES users
(steam_id, auth_generation) ON DELETE CASCADE,
        CONSTRAINT fk_link_observation FOREIGN KEY(steam_id, auth_generation,
observation_id, app_id) REFERENCES activity_observations (steam_id, auth_generation, id,
app_id) ON DELETE CASCADE,
        CONSTRAINT fk_link_impression FOREIGN KEY(steam_id, auth_generation,
impression_id, app_id) REFERENCES recommendation_impressions (steam_id, auth_generation,
id, app_id) ON DELETE CASCADE
)""")
    op.create_check_constraint(
        "ck_event_dismissal_expiry",
        "recommendation_events",
        "scope IS NULL OR (scope = 'this_run' AND expires_at IS NULL) OR "
        "(scope = 'until_tomorrow' AND expires_at IS NOT NULL)",
    )
    for table in (
        "recommendation_runs",
        "recommendation_impressions",
        "recommendation_candidate_features",
        "recommendation_events",
        "recommendation_observation_links",
    ):
        op.execute(
            f"CREATE TRIGGER immutable_row BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION hyperion_reject_immutable_update()"
        )


def downgrade() -> None:
    op.drop_table("recommendation_observation_links")
    op.drop_table("recommendation_events")
    op.drop_table("recommendation_requests")
    op.drop_table("recommendation_impressions")
    op.drop_table("recommendation_candidate_features")
    op.drop_table("generation_claims")
    op.drop_table("recommendation_runs")
