"""Xbox rows are exported without credentials and erased with the owner."""

from hyperion.privacy.tables import EXPORT_COLUMNS, EXPORT_KEYS


def test_xbox_export_projection_excludes_credentials_and_lease_capabilities():
    assert set(EXPORT_COLUMNS["xbox_connections"]) == {
        "id",
        "steam_id",
        "auth_generation",
        "account_id",
        "online_id",
        "link_mode",
        "created_at",
    }
    assert "xbox_reader_credentials" not in EXPORT_COLUMNS
    assert "credentials" not in EXPORT_COLUMNS["xbox_connections"]
    assert "connect_attempt" not in EXPORT_COLUMNS["xbox_connections"]
    assert "lease_token" not in EXPORT_COLUMNS["xbox_connections"]
    assert set(EXPORT_COLUMNS["xbox_streams"]) == set(EXPORT_COLUMNS["psn_streams"])
    assert set(EXPORT_COLUMNS["xbox_evidence"]) == set(EXPORT_COLUMNS["psn_evidence"])
    assert EXPORT_KEYS["xbox_connections"] == ("id",)
    assert EXPORT_KEYS["xbox_streams"] == ("id",)
    assert EXPORT_KEYS["xbox_evidence"] == ("id",)
