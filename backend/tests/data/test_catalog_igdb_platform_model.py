from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import (
    ORIGINS,
    RESOLUTIONS,
    WITHDRAWN_REASONS,
    CatalogIgdbPlatform,
)
from hyperion.privacy.tables import EXPORT_COLUMNS, LEGACY_OWNERS

NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)


def _game(app_id: int, **extra) -> CatalogGame:
    return CatalogGame(app_id=app_id, name=f"Game {app_id}", **extra)


def test_shared_table_has_no_owner_and_is_outside_the_export_maps():
    columns = set(CatalogIgdbPlatform.__table__.columns.keys())
    assert "steam_id" not in columns and "auth_generation" not in columns
    assert "catalog_igdb_platforms" not in EXPORT_COLUMNS
    assert "catalog_igdb_platforms" not in LEGACY_OWNERS


def test_constants_match_the_spec_vocabulary():
    assert ORIGINS == ("steam_flag", "igdb_native")
    assert RESOLUTIONS == (
        "flagged",
        "not_on_playstation",
        "no_match",
        "ambiguous",
        "shared_release",
        "registry_owned",
        "native_owned",
        "published",
        "withdrawn",
    )
    assert WITHDRAWN_REASONS == (
        "now_on_steam",
        "registry_owned",
        "ambiguous",
        "no_longer_on_playstation",
    )


async def test_row_roundtrip_and_defaults(db_factory):
    async with db_factory() as db:
        db.add(_game(10))
        await db.flush()
        db.add(
            CatalogIgdbPlatform(
                app_id=10, origin="steam_flag", resolution="flagged", checked_at=NOW
            )
        )
        await db.commit()
        row = await db.get(CatalogIgdbPlatform, 10)
        assert row is not None
        assert row.igdb_platforms == [] and row.added_platforms == []
        assert row.igdb_game_id is None and row.withdrawn_reason is None


async def test_origin_is_checked(db_factory):
    async with db_factory() as db:
        db.add(_game(11))
        await db.flush()
        db.add(CatalogIgdbPlatform(app_id=11, origin="other", resolution="flagged", checked_at=NOW))
        with pytest.raises(IntegrityError, match="ck_catalog_igdb_origin"):
            await db.commit()


async def test_resolution_is_checked(db_factory):
    async with db_factory() as db:
        db.add(_game(12))
        await db.flush()
        db.add(
            CatalogIgdbPlatform(app_id=12, origin="steam_flag", resolution="guess", checked_at=NOW)
        )
        with pytest.raises(IntegrityError, match="ck_catalog_igdb_resolution"):
            await db.commit()


async def test_withdrawn_reason_is_checked_but_null_is_allowed(db_factory):
    async with db_factory() as db:
        db.add(_game(13))
        await db.flush()
        db.add(
            CatalogIgdbPlatform(
                app_id=13,
                origin="igdb_native",
                resolution="withdrawn",
                withdrawn_reason="x",
                checked_at=NOW,
            )
        )
        with pytest.raises(IntegrityError, match="ck_catalog_igdb_withdrawn_reason"):
            await db.commit()
    async with db_factory() as db:
        db.add(_game(14))
        await db.flush()
        db.add(
            CatalogIgdbPlatform(
                app_id=14, origin="igdb_native", resolution="published", checked_at=NOW
            )
        )
        await db.commit()


async def test_catalog_row_may_be_withdrawn_but_not_arbitrary_status(db_factory):
    async with db_factory() as db:
        db.add(_game(20, metadata_status="withdrawn"))
        await db.commit()
        assert (await db.get(CatalogGame, 20)).metadata_status == "withdrawn"
    async with db_factory() as db:
        db.add(_game(21, metadata_status="deleted"))
        with pytest.raises(IntegrityError, match="ck_catalog_metadata_status"):
            await db.commit()


async def test_provenance_requires_an_existing_catalog_row(db_factory):
    async with db_factory() as db:
        db.add(
            CatalogIgdbPlatform(
                app_id=999, origin="steam_flag", resolution="flagged", checked_at=NOW
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()
