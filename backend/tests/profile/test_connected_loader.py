"""The connected-history loader reads console records once and passes them to both
projections; it never reaches a provider."""

from datetime import UTC, datetime
from uuid import uuid4

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.console_title_metadata import ConsoleTitleMetadata
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.models.xbox import XboxConnection, XboxEvidence
from hyperion.profile.connected import load_connected_projection, title_key
from hyperion.profile.xbox_history import xbox_title_key

NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)


async def seed_history(factory, generations):
    async with factory.begin() as db:
        common = {"steam_id": 101, "auth_generation": generations[101]}
        psn = PsnConnection(**common, id=uuid4(), account_id="101", credentials=b"synthetic")
        xbox = XboxConnection(**common, id=uuid4(), account_id="101", credentials=b"synthetic")
        db.add_all([psn, xbox])
        await db.flush()
        db.add(
            XboxEvidence(
                **common,
                connection_id=xbox.id,
                kind="title",
                source_key="360",
                data={"name": "Halo 3", "title_type": "Game", "platform": "Xbox360"},
                observed_at=NOW,
            )
        )
        db.add(
            PsnEvidence(
                **common,
                connection_id=psn.id,
                kind="game",
                source_key="CUSA1",
                data={"name": "Resistance 3", "category": "ps4_game"},
                observed_at=NOW,
            )
        )


def metadata_row(family, key, name, tags, *, resolution="matched"):
    return ConsoleTitleMetadata(
        platform_family=family,
        title_key=key,
        provider_name=name,
        resolution=resolution,
        igdb_game_id=7,
        igdb_name=name,
        igdb_url="https://www.igdb.com/games/" + key,
        tags=tags,
        checked_at=NOW,
    )


async def test_loader_passes_console_records_to_both_projections(db_factory, account_generations):
    await seed_history(db_factory, account_generations)
    async with db_factory.begin() as db:
        db.add(metadata_row("xbox", xbox_title_key("Halo 3"), "Halo 3", ["Shooter"]))
        db.add(
            metadata_row(
                "playstation",
                title_key("Resistance 3"),
                "Resistance 3",
                ["RPG"],
            )
        )
    async with db_factory.begin() as db:
        projection = await load_connected_projection(db, 101, account_generations[101])
    natives = {n.name: n for n in projection.history.native_games}
    assert {name: n.tags for name, n in natives.items()} == {
        "Halo 3": ("Shooter",),
        "Resistance 3": ("RPG",),
    }
    assert natives["Halo 3"].metadata_source_urls == ("https://www.igdb.com/games/halo3",)
    assert projection.history.xbox_tagged_native == 1
    assert projection.history.xbox_untagged_native == 0


async def test_loader_without_records_leaves_natives_tagless(db_factory, account_generations):
    await seed_history(db_factory, account_generations)
    async with db_factory.begin() as db:
        projection = await load_connected_projection(db, 101, account_generations[101])
    assert {n.name: n.tags for n in projection.history.native_games} == {
        "Halo 3": (),
        "Resistance 3": (),
    }
    assert projection.history.xbox_tagged_native == 0
    assert projection.history.xbox_untagged_native == 1


async def test_shared_records_never_cross_the_account_fence(db_factory, account_generations):
    await seed_history(db_factory, account_generations)
    async with db_factory.begin() as db:
        db.add(metadata_row("xbox", xbox_title_key("Halo 3"), "Halo 3", ["Shooter"]))
    async with db_factory.begin() as db:
        other = await load_connected_projection(db, 202, account_generations[202])
    assert other.history.native_games == ()


async def seed_native_psn(factory, generations, name="Stardust Odyssey"):
    async with factory.begin() as db:
        common = {"steam_id": 101, "auth_generation": generations[101]}
        psn = PsnConnection(**common, id=uuid4(), account_id="101", credentials=b"synthetic")
        db.add(psn)
        await db.flush()
        db.add(
            PsnEvidence(
                **common,
                connection_id=psn.id,
                kind="game",
                source_key="CUSA7",
                data={"name": name, "category": "ps4_game"},
                observed_at=NOW,
            )
        )


def native_row(app_id, name, platforms, *, igdb=77, status="ready"):
    from hyperion.models.catalog_game import CatalogGame

    return CatalogGame(
        app_id=app_id,
        name=name,
        tags={"RPG": 1},
        platforms=platforms,
        igdb_game_id=igdb,
        playstation_catalog_id=f"playstation:igdb-{igdb}",
        metadata_status=status,
    )


async def test_loader_joins_an_igdb_native_row_by_name_and_by_record(
    db_factory, account_generations
):
    await seed_native_psn(db_factory, account_generations)
    async with db_factory.begin() as db:
        db.add(native_row(-900, "Stardust Odyssey", ["PS4"]))
    async with db_factory.begin() as db:
        by_name = await load_connected_projection(db, 101, account_generations[101])
    assert [g.app_id for g in by_name.history.games] == [-900]
    assert by_name.decisions["CUSA7"].basis == "exact_title"

    # A different provider spelling joins through the cited IGDB record.
    async with db_factory.begin() as db:
        db.add(metadata_row("playstation", title_key("Stardust Odyssey"), "Stardust Odyssey", []))
        row = await db.get(ConsoleTitleMetadata, ("playstation", title_key("Stardust Odyssey")))
        row.igdb_game_id = 77
    async with db_factory.begin() as db:
        catalog_row = await db.get(CatalogGame, -900)
        catalog_row.name = "Stardust Odyssey Dx"
    async with db_factory.begin() as db:
        by_record = await load_connected_projection(db, 101, account_generations[101])
    assert [g.app_id for g in by_record.history.games] == [-900]
    decision = by_record.decisions["CUSA7"]
    assert (decision.basis, decision.platform) == ("igdb_release", "PS4")


async def test_a_withdrawn_native_row_neither_joins_by_name_nor_by_record(
    db_factory, account_generations
):
    await seed_native_psn(db_factory, account_generations)
    async with db_factory.begin() as db:
        db.add(native_row(-900, "Stardust Odyssey", [], status="withdrawn"))
        db.add(metadata_row("playstation", title_key("Stardust Odyssey"), "Stardust Odyssey", []))
        await db.flush()
        (
            await db.get(ConsoleTitleMetadata, ("playstation", title_key("Stardust Odyssey")))
        ).igdb_game_id = 77
    async with db_factory.begin() as db:
        projection = await load_connected_projection(db, 101, account_generations[101])
    assert projection.history.games == ()
    assert projection.history.uncertain_app_ids == frozenset()
    assert projection.decisions["CUSA7"].basis != "igdb_release"


async def test_a_withdrawn_native_row_lets_the_steam_row_take_the_join(
    db_factory, account_generations
):
    await seed_native_psn(db_factory, account_generations, name="GTA Five")
    async with db_factory.begin() as db:
        db.add(native_row(-900, "GTA Five", [], status="withdrawn"))
        db.add(CatalogGame(app_id=271590, name="Grand Theft Auto V", tags={"Action": 1}))
        db.add(metadata_row("playstation", title_key("GTA Five"), "GTA Five", []))
        await db.flush()
        record = await db.get(ConsoleTitleMetadata, ("playstation", title_key("GTA Five")))
        record.steam_app_ids = [271590]
    async with db_factory.begin() as db:
        projection = await load_connected_projection(db, 101, account_generations[101])
    assert [g.app_id for g in projection.history.games] == [271590]
    assert projection.decisions["CUSA7"].basis == "igdb_steam_release"


async def test_a_platform_mismatch_on_the_loaded_native_row_is_uncertain(
    db_factory, account_generations
):
    await seed_native_psn(db_factory, account_generations)
    async with db_factory.begin() as db:
        db.add(native_row(-900, "Stardust Odyssey", ["PS5"]))
    async with db_factory.begin() as db:
        projection = await load_connected_projection(db, 101, account_generations[101])
    assert projection.history.games == ()
    assert projection.history.uncertain_app_ids == frozenset({-900})


async def test_loader_marks_a_native_row_an_xbox_title_resolves_to_as_uncertain(
    db_factory, account_generations
):
    await seed_history(db_factory, account_generations)
    async with db_factory.begin() as db:
        db.add(metadata_row("xbox", xbox_title_key("Halo 3"), "Halo 3", ["Shooter"]))
        db.add(
            CatalogGame(
                app_id=-900,
                name="Halo Three Dx",
                tags={"Shooter": 1},
                platforms=["PS4"],
                igdb_game_id=7,
                playstation_catalog_id="playstation:igdb-7",
                metadata_status="ready",
            )
        )
    async with db_factory.begin() as db:
        projection = await load_connected_projection(db, 101, account_generations[101])
    history = projection.history
    assert -900 in history.uncertain_app_ids
    assert -900 not in history.app_ids and -900 not in history.xbox_app_ids
    # A withdrawn row no longer carries the game: nothing to keep out of discovery.
    async with db_factory.begin() as db:
        row = await db.get(CatalogGame, -900)
        row.metadata_status = "withdrawn"
    async with db_factory.begin() as db:
        withdrawn = await load_connected_projection(db, 101, account_generations[101])
    assert -900 not in withdrawn.history.uncertain_app_ids
