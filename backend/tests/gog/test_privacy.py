"""GOG rows are exported without the credential seam and erased with the owner."""

from hyperion.privacy.retention import POLICIES
from hyperion.privacy.tables import EXPORT_COLUMNS, EXPORT_KEYS


def test_gog_export_projection_excludes_credentials_and_lease_capabilities():
    assert set(EXPORT_COLUMNS["gog_connections"]) == {
        "id",
        "steam_id",
        "auth_generation",
        "account_id",
        "online_id",
        "created_at",
    }
    assert "credentials" not in EXPORT_COLUMNS["gog_connections"]
    assert "connect_attempt" not in EXPORT_COLUMNS["gog_connections"]
    assert "lease_token" not in EXPORT_COLUMNS["gog_connections"]
    assert set(EXPORT_COLUMNS["gog_streams"]) == set(EXPORT_COLUMNS["xbox_streams"])
    assert set(EXPORT_COLUMNS["gog_evidence"]) == set(EXPORT_COLUMNS["xbox_evidence"])
    assert EXPORT_KEYS["gog_connections"] == ("id",)
    assert EXPORT_KEYS["gog_streams"] == ("id",)
    assert EXPORT_KEYS["gog_evidence"] == ("id",)


def test_gog_timepoints_age_out_like_the_other_connectors():
    policies = {table: predicate for table, _column, predicate in POLICIES}
    assert policies["gog_evidence"] == policies["xbox_evidence"]
