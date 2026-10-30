"""Identity migration is additive over a populated 0015 schema; backfill is explicit."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import text
from tests.data.test_migrations import migration

from hyperion.catalog.playstation import native_catalog_key
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.psn import PsnConnection, PsnEvidence

NOW = datetime(2026, 10, 19, 12, tzinfo=UTC)
EXISTING = (
    "users",
    "catalog_games",
    "catalog_features",
    "catalog_versions",
    "profile_snapshots",
    "profile_source_features",
    "recommendation_runs",
    "recommendation_impressions",
    "recommendation_requests",
    "psn_connections",
    "psn_streams",
    "psn_evidence",
)
IDENTITY_TABLES = (
    "hyperion_games",
    "catalog_game_identities",
    "hyperion_releases",
    "hyperion_provider_refs",
    "psn_source_identities",
)


async def existing_rows(engine):
    async with engine.connect() as conn:
        rows = {
            table: (await conn.execute(text(f"SELECT to_jsonb(t) FROM {table} t ORDER BY 1::text")))
            .scalars()
            .all()
            for table in EXISTING
        }
    # 0022 adds the worker's nullable metadata check to catalog_games; a legacy row gains
    # NULLs there and nothing else, so only those two keys are left out of the comparison.
    for row in rows.get("catalog_games", []):
        assert row.pop("metadata_checked_at", None) is None
        assert row.pop("metadata_outcome", None) is None
    return rows


async def identity_rows(engine):
    async with engine.connect() as conn:
        return {
            table: (await conn.execute(text(f"SELECT to_jsonb(t) FROM {table} t ORDER BY 1::text")))
            .scalars()
            .all()
            for table in IDENTITY_TABLES
        }


def game(key, name, category, **extra):
    return {"titleId": key, "name": name, "category": category, "playtime_seconds": 3600, **extra}


async def test_populated_0015_upgrade_is_additive_and_explicit_backfill_is_idempotent(
    db_engine, db_factory, saved_run_factory, account_generations
):
    from hyperion.catalog.identity_backfill import backfill_identities

    await saved_run_factory(steam_id=101)
    sekiro = "playstation:sekiro-shadows-die-twice"
    original = "playstation:until-dawn-2015"
    async with db_factory.begin() as session:
        session.add_all(
            [
                CatalogGame(app_id=2172010, name="Until Dawn"),
                CatalogGame(
                    app_id=native_catalog_key(original),
                    name="Until Dawn",
                    catalog_id=original,
                    playstation_catalog_id=original,
                    platforms=["PS4"],
                ),
                CatalogGame(
                    app_id=814380,
                    name="Sekiro: Shadows Die Twice - GOTY Edition",
                    catalog_id="steam:814380",
                    playstation_catalog_id=sekiro,
                    platforms=["PC", "PS4"],
                ),
            ]
        )
        common = {"steam_id": 101, "auth_generation": account_generations[101]}
        connection = PsnConnection(**common, id=uuid4(), account_id="1", credentials=b"sealed")
        session.add(connection)
        await session.flush()
        for kind, key, data in (
            (
                "game",
                "CUSA13801_00",
                game("CUSA13801_00", "Sekiro™: Shadows Die Twice", "ps4_game"),
            ),
            ("game", "CUSA01913_00", game("CUSA01913_00", "Until Dawn™", "ps4_game")),
            ("game", "CUSA99999_00", game("CUSA99999_00", "Obscure Native Game", "ps4_game")),
            ("game", "CUSA00001_00", game("CUSA00001_00", "Video App", "ps4_videoservice_web_app")),
            (
                "title",
                "trophy:NPWR07290_00",
                {"trophyTitleName": "Until Dawn", "trophyTitlePlatform": "PS4"},
            ),
        ):
            session.add(
                PsnEvidence(
                    **common,
                    connection_id=connection.id,
                    kind=kind,
                    source_key=key,
                    data=data,
                    observed_at=NOW,
                )
            )
    await migration(db_engine, "downgrade", "0015")
    before = await existing_rows(db_engine)
    assert before["catalog_games"] and before["psn_evidence"] and before["recommendation_runs"]
    await migration(db_engine, "upgrade", "head")
    assert await existing_rows(db_engine) == before
    assert not any((await identity_rows(db_engine)).values())

    first = await backfill_identities(db_factory)
    assert first["catalog_rows"] == first["catalog_rows_with_identity"] == 4
    assert first["games_created"] == 4
    assert first["psn_connections"] == 1
    # Sekiro, Until Dawn, the unmatched game and the trophy set; never the video app.
    assert first["psn_source_identities_created"] == 4
    assert await existing_rows(db_engine) == before
    assigned = await identity_rows(db_engine)

    again = await backfill_identities(db_factory)
    assert again["games_created"] == again["releases_created"] == 0
    assert again["references_created"] == again["psn_source_identities_created"] == 0
    assert await identity_rows(db_engine) == assigned
    assert await existing_rows(db_engine) == before

    await migration(db_engine, "downgrade", "0015")
    assert await existing_rows(db_engine) == before
    await migration(db_engine, "upgrade", "head")
