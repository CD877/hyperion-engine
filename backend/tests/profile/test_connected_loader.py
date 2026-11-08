"""The connected-history loader reads console records once and passes them to both
projections; it never reaches a provider."""

from datetime import UTC, datetime
from uuid import uuid4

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
