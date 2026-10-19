"""GOG tables mirror the Xbox lane: account-owned, generation-fenced, cascading."""

from pydantic import SecretStr


def test_gog_tables_register_with_generation_scoped_foreign_keys():
    from hyperion.db import Base
    from hyperion.models import GogConnection, GogEvidence, GogStream

    assert {"gog_connections", "gog_streams", "gog_evidence"} <= set(Base.metadata.tables)
    assert GogConnection.__tablename__ == "gog_connections"
    for model, name in ((GogStream, "gog_streams"), (GogEvidence, "gog_evidence")):
        table = Base.metadata.tables[name]
        assert model.__tablename__ == name
        assert any(
            set(c.column_keys) == {"steam_id", "auth_generation", "connection_id"}
            and c.ondelete == "CASCADE"
            and c.referred_table.name == "gog_connections"
            for c in table.foreign_key_constraints
        )
    connections = Base.metadata.tables["gog_connections"]
    assert any(
        set(c.column_keys) == {"steam_id", "auth_generation"} and c.referred_table.name == "users"
        for c in connections.foreign_key_constraints
    )
    # The public route stores no credential; the column exists only for the private seam.
    assert connections.c.credentials.nullable
    evidence = Base.metadata.tables["gog_evidence"]
    assert any(
        c.name == "uq_gog_evidence"
        and set(c.columns.keys()) == {"connection_id", "kind", "source_key"}
        for c in evidence.constraints
        if hasattr(c, "columns") and c.name
    )


def test_gog_token_key_defaults_to_empty_without_affecting_other_connectors():
    from hyperion.config import get_settings

    settings = get_settings()
    value = settings.gog_token_key
    assert isinstance(value, SecretStr)
    assert value.get_secret_value() == ""
    assert "gog" not in repr(settings).lower() or "**********" in repr(settings)


def test_gog_migration_is_the_single_head_after_xbox():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert script.get_heads() == ["0018"]
    revision = script.get_revision("0018")
    assert revision is not None
    assert revision.down_revision == "0017"
    assert "gog" in (revision.doc or "").lower()
