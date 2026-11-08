"""Console title records: the projection's read of the shared table, never IGDB itself."""

from datetime import UTC, datetime

from hyperion.models.console_title_metadata import ConsoleTitleMetadata
from hyperion.profile.console_metadata import (
    ConsoleTitleRecord,
    identified_record,
    load_console_metadata,
    record_from_row,
    steam_join,
)

NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)


def row(key="halo3", *, family="xbox", resolution="matched", **fields):
    values = {
        "platform_family": family,
        "title_key": key,
        "provider_name": "Halo 3",
        "resolution": resolution,
        "checked_at": NOW,
        "igdb_game_id": 1,
        "igdb_name": "Halo 3",
        "igdb_url": "https://www.igdb.com/games/halo-3",
        "steam_app_ids": [211420, 570940],
        "tags": ["Shooter", "Sci-fi"],
    }
    values.update(fields)
    return ConsoleTitleMetadata(**values)


def test_record_from_row_maps_every_projected_column():
    record = record_from_row(row())
    assert record == ConsoleTitleRecord(
        "xbox",
        "halo3",
        "matched",
        igdb_name="Halo 3",
        igdb_url="https://www.igdb.com/games/halo-3",
        igdb_game_id=1,
        steam_app_ids=(211420, 570940),
        tags=("Shooter", "Sci-fi"),
    )
    assert record.identified and record.name == "Halo 3"
    assert record.source_urls == ("https://www.igdb.com/games/halo-3",)


def test_record_from_row_skips_non_integer_steam_ids_and_non_string_tags():
    record = record_from_row(row(steam_app_ids=[1, "2", True, None, 3.5], tags=["RPG", 4, None]))
    assert record.steam_app_ids == (1,) and record.tags == ("RPG",)


def test_a_record_without_a_url_has_no_source_urls():
    assert record_from_row(row(igdb_url=None)).source_urls == ()
    assert record_from_row(row(igdb_url="")).source_urls == ()


def test_identified_record_is_only_matched_or_aliased_and_named():
    records = {
        ("xbox", "a"): record_from_row(row("a", resolution="matched")),
        ("xbox", "b"): record_from_row(row("b", resolution="aliased")),
        ("xbox", "c"): record_from_row(row("c", resolution="ambiguous")),
        ("xbox", "d"): record_from_row(row("d", resolution="no_match", igdb_name=None)),
        ("xbox", "e"): record_from_row(row("e", resolution="matched", igdb_name=None)),
    }
    assert identified_record(records, "xbox", "a").title_key == "a"
    assert identified_record(records, "xbox", "b").title_key == "b"
    assert identified_record(records, "xbox", "c") is None
    assert identified_record(records, "xbox", "d") is None
    assert identified_record(records, "xbox", "e") is None  # nameless: never cited
    assert identified_record(records, "xbox", "missing") is None
    assert identified_record(records, "playstation", "a") is None
    assert identified_record(None, "xbox", "a") is None


def test_steam_join_needs_exactly_one_positive_id_in_the_catalog():
    record = record_from_row(row(steam_app_ids=[211420, 570940]))
    assert steam_join(record, {211420}) == 211420
    assert steam_join(record, {211420, 570940}) is None  # two releases: no guess
    assert steam_join(record, {1, 2}) is None
    assert steam_join(record, set()) is None
    assert steam_join(record_from_row(row(steam_app_ids=[])), {211420}) is None
    negative = record_from_row(row(steam_app_ids=[-5]))
    assert steam_join(negative, {-5}) is None  # PlayStation-native rows are never Steam
    zero = record_from_row(row(steam_app_ids=[0]))
    assert steam_join(zero, {0}) is None
    repeated = record_from_row(row(steam_app_ids=[211420, 211420]))
    assert steam_join(repeated, {211420}) == 211420


async def test_load_console_metadata_returns_a_dict_keyed_by_primary_key(db_factory):
    async with db_factory() as db:
        db.add(row("halo3"))
        db.add(row("bloodborne", family="playstation", resolution="no_match", tags=[]))
        await db.commit()
    async with db_factory() as db:
        records = await load_console_metadata(db)
    assert set(records) == {("xbox", "halo3"), ("playstation", "bloodborne")}
    assert records[("xbox", "halo3")].tags == ("Shooter", "Sci-fi")
    assert records[("playstation", "bloodborne")].resolution == "no_match"
