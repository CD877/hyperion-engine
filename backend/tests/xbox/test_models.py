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


def test_connection_records_its_link_mode_and_defaults_to_signed_in():
    from hyperion.db import Base
    from hyperion.models.xbox import XboxConnection

    column = XboxConnection.__table__.c["link_mode"]
    assert not column.nullable
    assert column.server_default is not None
    assert column.server_default.arg == "signed_in"
    assert any(
        "link_mode" in str(c.sqltext) and "gamertag" in str(c.sqltext)
        for c in Base.metadata.tables["xbox_connections"].constraints
        if hasattr(c, "sqltext")
    )


def test_reader_credentials_are_operator_infrastructure_not_owner_data():
    from hyperion.db import Base
    from hyperion.models.xbox import XboxReaderCredential

    table = Base.metadata.tables["xbox_reader_credentials"]
    assert XboxReaderCredential.__tablename__ == "xbox_reader_credentials"
    assert "steam_id" not in table.c and "user_steam_id" not in table.c
    assert {"id", "account_id", "online_id", "credentials", "lease_token", "lease_until"} <= set(
        table.c.keys()
    )
    assert not table.c["credentials"].nullable


def test_gamertag_migration_follows_gog_on_a_single_chain():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert len(script.get_heads()) == 1
    revision = script.get_revision("0019")
    assert revision is not None and revision.down_revision == "0018"
    assert "gamertag" in (revision.doc or "").lower()


def test_identities_migration_follows_gamertag_on_a_single_chain():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert len(script.get_heads()) == 1  # one chain; 0021 (unlock text) follows 0020
    revision = script.get_revision("0020")
    assert revision is not None and revision.down_revision == "0019"
    assert "xuid" in (revision.doc or "").lower()


def test_connections_are_unique_per_xbox_account_not_per_owner():
    # One Hyperion account may hold several Xbox identities (an old gamertag's history
    # beside the signed-in account); the same XUID can be linked only once.
    from hyperion.db import Base

    constraints = {
        c.name: set(c.columns.keys())
        for c in Base.metadata.tables["xbox_connections"].constraints
        if hasattr(c, "columns") and c.name
    }
    assert "uq_xbox_owner" not in constraints
    assert constraints["uq_xbox_owner_account"] == {"steam_id", "auth_generation", "account_id"}
    assert constraints["uq_xbox_owner_id"] == {"steam_id", "auth_generation", "id"}
