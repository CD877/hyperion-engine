from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from hyperion.models.console_title_metadata import ConsoleTitleMetadata
from hyperion.privacy.tables import EXPORT_COLUMNS, LEGACY_OWNERS

NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)


def test_shared_table_has_no_owner_and_is_outside_the_export_maps():
    columns = set(ConsoleTitleMetadata.__table__.columns.keys())
    assert "steam_id" not in columns and "auth_generation" not in columns
    assert "console_title_metadata" not in EXPORT_COLUMNS
    assert "console_title_metadata" not in LEGACY_OWNERS


async def test_row_roundtrip_defaults_and_resolution_check(db_factory):
    async with db_factory() as db:
        db.add(
            ConsoleTitleMetadata(
                platform_family="xbox",
                title_key="halo3",
                provider_name="Halo 3",
                resolution="matched",
                checked_at=NOW,
            )
        )
        await db.commit()
        row = await db.get(ConsoleTitleMetadata, ("xbox", "halo3"))
        assert row is not None
        assert row.tags == [] and row.steam_app_ids == [] and row.raw_attributes == {}
        assert row.igdb_platforms == [] and row.provider_platform_ids == []
        db.add(
            ConsoleTitleMetadata(
                platform_family="xbox",
                title_key="x",
                provider_name="X",
                resolution="guessed",
                checked_at=NOW,
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()


async def test_platform_family_is_checked(db_factory):
    async with db_factory() as db:
        db.add(
            ConsoleTitleMetadata(
                platform_family="nintendo",
                title_key="x",
                provider_name="X",
                resolution="no_match",
                checked_at=NOW,
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()
