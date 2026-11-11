"""Schema ownership and isolation constraints, without connecting to a database."""


def test_new_tables_register_with_generation_scoped_foreign_keys():
    from hyperion.db import Base

    expected = {
        "user_data_versions",
        "catalog_versions",
        "sync_jobs",
        "sync_requests",
        "achievement_sync_coverage",
        "profile_snapshots",
        "activity_observations",
        "user_preferences",
        "user_game_states",
        "recommendation_runs",
        "recommendation_requests",
        "recommendation_impressions",
        "recommendation_events",
        "recommendation_observation_links",
        "catalog_features",
        "profile_source_features",
        "recommendation_candidate_features",
        "generation_claims",
        "library_membership_snapshots",
        "current_library_memberships",
    }
    assert expected <= set(Base.metadata.tables)
    claims = Base.metadata.tables["generation_claims"]
    assert any(
        set(c.column_keys) == {"steam_id", "auth_generation", "run_id"}
        for c in claims.foreign_key_constraints
    )


def test_catalog_provenance_does_not_stamp_legacy_vectors_verified():
    from hyperion.models import CatalogGame

    columns = CatalogGame.__table__.c
    assert {
        "canonical_input_hash",
        "embedding_input_hash",
        "embedding_encoder_version",
        "metadata_status",
    } <= set(columns.keys())
    for name in ("canonical_input_hash", "embedding_input_hash", "embedding_encoder_version"):
        assert columns[name].nullable and columns[name].server_default is None


def test_linear_migration_head_is_0025():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert script.get_heads() == ["0025"]
    assert script.get_revision("0025").down_revision == "0024"
    assert script.get_revision("0024").down_revision == "0023"
    assert script.get_revision("0023").down_revision == "0022"
    assert script.get_revision("0022").down_revision == "0021"
    assert script.get_revision("0021").down_revision == "0020"
    assert script.get_revision("0020").down_revision == "0019"
    assert script.get_revision("0019").down_revision == "0018"
    assert script.get_revision("0018").down_revision == "0017"
    assert script.get_revision("0017").down_revision == "0016"
    assert script.get_revision("0016").down_revision == "0015"
    assert script.get_revision("0015").down_revision == "0014"
    assert script.get_revision("0014").down_revision == "0013"
    assert script.get_revision("0013").down_revision == "0012"
    assert script.get_revision("0012").down_revision == "0011"
    assert script.get_revision("0011").down_revision == "0010"
    assert script.get_revision("0010").down_revision == "0009"
