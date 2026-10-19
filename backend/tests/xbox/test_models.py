"""Xbox tables mirror the PlayStation lane: account-owned, generation-fenced, cascading."""

from pydantic import SecretStr


def test_xbox_tables_register_with_generation_scoped_foreign_keys():
    from hyperion.db import Base
    from hyperion.models import XboxConnection, XboxEvidence, XboxStream

    assert {"xbox_connections", "xbox_streams", "xbox_evidence"} <= set(Base.metadata.tables)
    assert XboxConnection.__tablename__ == "xbox_connections"
    for model, name in ((XboxStream, "xbox_streams"), (XboxEvidence, "xbox_evidence")):
        table = Base.metadata.tables[name]
        assert model.__tablename__ == name
        assert any(
            set(c.column_keys) == {"steam_id", "auth_generation", "connection_id"}
            and c.ondelete == "CASCADE"
            and c.referred_table.name == "xbox_connections"
            for c in table.foreign_key_constraints
        )
    connections = Base.metadata.tables["xbox_connections"]
    assert any(
        set(c.column_keys) == {"steam_id", "auth_generation"} and c.referred_table.name == "users"
        for c in connections.foreign_key_constraints
    )
    evidence = Base.metadata.tables["xbox_evidence"]
    assert any(
        c.name == "uq_xbox_evidence"
        and set(c.columns.keys()) == {"connection_id", "kind", "source_key"}
        for c in evidence.constraints
        if hasattr(c, "columns") and c.name
    )


def test_xbox_settings_default_to_disabled_without_affecting_other_connectors():
    from hyperion.config import get_settings

    settings = get_settings()
    for name in ("xbox_client_id", "xbox_client_secret", "xbox_token_key"):
        value = getattr(settings, name)
        assert isinstance(value, SecretStr)
        assert value.get_secret_value() == ""
    assert "xbox" not in repr(settings).lower() or "**********" in repr(settings)


def test_xbox_migration_follows_the_game_identity_revision_on_a_single_chain():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert len(script.get_heads()) == 1
    revision = script.get_revision("0017")
    assert revision is not None
    assert revision.down_revision == "0016"
    assert "xbox" in (revision.doc or "").lower()
