"""Part B: PlayStation-native catalog rows from IGDB, and their withdrawal.

Pure decision rules first, then the pass against D0 SQL with a fake IGDB client and encoder.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from hyperion.catalog import encoder
from hyperion.catalog.igdb import PLAYSTATION_NAME_FIELDS
from hyperion.catalog.igdb_vocabulary import IGDB_TAG_MAP_VERSION, keyword_vocabulary
from hyperion.catalog.playstation import native_catalog_key
from hyperion.catalog.playstation_igdb import (
    choose_store_url,
    count_name_keys,
    cover_url_for,
    decide_native_rows,
    native_catalog_id,
    run_native_pass,
)
from hyperion.data_versions import get_catalog_version
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform
from hyperion.models.game_identity import HyperionRelease
from tests.catalog.playstation_igdb_fakes import FakeIGDB, rec
from tests.recommender.test_channels import V1

NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)
PS4, PS5, PC = 48, 167, 6
VOCABULARY = frozenset(
    json.loads(
        (Path(__file__).parent / "fixtures" / "catalog_tag_vocabulary.json").read_text(
            encoding="utf-8"
        )
    )
)
KEYWORDS = keyword_vocabulary(VOCABULARY)
STORE = "https://store.playstation.com/en-us/product/UP9000-CUSA00000_00-GAME"
RICH = {
    "genres": ["Role-playing (RPG)"],
    "themes": ["Fantasy"],
    "modes": ["Single player"],
}  # RPG, Fantasy, Singleplayer: three mapped tags


def native(game_id: int, name: str = "", **extra):
    return rec(game_id, name, platforms=extra.pop("platforms", (PS4,)), **{**RICH, **extra})


def decide(records, *, counts=None, reserved=frozenset(), taken=frozenset(), own=frozenset()):
    return {
        d.record.game_id: d
        for d in decide_native_rows(
            records,
            name_counts=counts or count_name_keys(records),
            reserved_keys=reserved,
            taken_app_ids=taken,
            own_app_ids=own,
            vocabulary=VOCABULARY,
            keyword_vocab=KEYWORDS,
        )
    }


# ---------------------------------------------------------------------------
# Pure rules
# ---------------------------------------------------------------------------


def test_identity_and_cover_helpers():
    assert native_catalog_id(1234) == "playstation:igdb-1234"
    assert native_catalog_key(native_catalog_id(1234)) < 0
    assert (
        cover_url_for("co1abc")
        == "https://images.igdb.com/igdb/image/upload/t_cover_big/co1abc.jpg"
    )
    assert cover_url_for(None) == "" and cover_url_for("") == ""


def test_published_decision_carries_tags_and_labels():
    decision = decide([native(7, "Bloodborne", platforms=(PS4, PS5, PC))])[7]
    assert decision.resolution == "published"
    assert decision.tags == ("RPG", "Fantasy", "Singleplayer")
    assert decision.labels == ("PS4", "PS5")  # PC is never a native label


def test_edition_is_skipped_first():
    parent = native(3, "Bloodborne")
    record = native(8, "Bloodborne GOTY", version_parent=3, steam=("5",))
    assert decide([parent, record])[8].resolution == "edition"


def test_unnamed_record_is_skipped():
    records = [native(9, "™"), native(10, "™ ®")]
    decisions = decide(records)
    assert [d.resolution for d in decisions.values()] == ["unnamed", "unnamed"]
    # Symbols only: never counted as a shared key either, so no named game is hurt by it.
    assert count_name_keys(records) == {}


def test_a_steam_external_on_the_game_or_on_an_edition_makes_it_on_steam():
    assert decide([native(11, "Alpha", steam=("620",))])[11].resolution == "on_steam"
    parent = native(12, "Beta")
    edition = native(13, "Beta Deluxe", version_parent=12, steam=("730",))
    decisions = decide([parent, edition])
    assert decisions[12].resolution == "on_steam" and decisions[13].resolution == "edition"


def test_registry_or_catalog_owned_name_or_alias_key_is_registry_owned():
    assert decide([native(14, "Bloodborne")], reserved=frozenset({"bloodborne"}))[
        14
    ].resolution == ("registry_owned")
    alias = native(15, "Something Else", alt=["Bloodborne"])
    assert decide([alias], reserved=frozenset({"bloodborne"}))[15].resolution == "registry_owned"


def test_a_name_shared_with_another_playstation_game_is_ambiguous():
    record = native(16, "Bloodborne")
    assert decide([record], counts={"bloodborne": 2})[16].resolution == "ambiguous"
    assert decide([record], counts={"bloodborne": 1})[16].resolution == "published"


def test_fewer_than_three_mapped_tags_is_too_few_tags():
    record = rec(17, "Thin", platforms=(PS4,), genres=["Role-playing (RPG)"], themes=["Fantasy"])
    assert decide([record])[17].resolution == "too_few_tags"


def test_key_collision_skips_only_that_game():
    first = native(18, "First Game")
    second = native(19, "Second Game")
    taken = frozenset({native_catalog_key(native_catalog_id(18))})
    decisions = decide([first, second], taken=taken)
    assert decisions[18].resolution == "key_collision"
    assert decisions[19].resolution == "published"
    # The command's own row holding the key is not a collision (a re-run, an update).
    assert decide([first], taken=taken, own=taken)[18].resolution == "published"


def test_skip_order_is_the_documented_one():
    parent = native(2, "Parent Two")
    record = native(20, "Bloodborne", steam=("1",), version_parent=2)
    assert (
        decide([parent, record], reserved=frozenset({"bloodborne"}), counts={"bloodborne": 3})[
            20
        ].resolution
        == "edition"
    )
    on_steam = native(21, "Bloodborne", steam=("1",))
    assert (
        decide([on_steam], reserved=frozenset({"bloodborne"}), counts={"bloodborne": 3})[
            21
        ].resolution
        == "on_steam"
    )
    thin = rec(22, "Bloodborne", platforms=(PS4,))
    assert decide([thin], counts={"bloodborne": 3})[22].resolution == "ambiguous"


def test_count_name_keys_counts_distinct_games_over_names_and_alternative_names():
    records = [
        native(1, "Alpha", alt=["Alpha", "ALPHA!"]),  # one game, one key
        native(2, "Alpha"),
        native(3, "Gamma", alt=["Alpha"]),
        native(4, "Alpha", version_parent=1),  # editions never count
    ]
    counts = count_name_keys(records)
    assert counts["alpha"] == 3 and counts["gamma"] == 1


@pytest.mark.parametrize(
    "urls,expected",
    [
        ([(PS5, STORE)], STORE),
        ([(PS4, STORE)], STORE),
        ([(None, STORE)], STORE),
        ([(PS5, STORE), (PS5, STORE)], STORE),  # the same link twice is one link
        ([(PS5, STORE), (PS5, STORE + "2")], None),  # two for the chosen platform: no guess
        ([(PS5, STORE + "5"), (PS4, STORE + "4")], STORE + "5"),  # PS5 preferred
        ([(PS4, STORE + "4"), (None, STORE + "n")], STORE + "4"),
        ([(PS5, "http://store.playstation.com/en-us/product/X")], None),
        ([(PS5, "https://example.com/en-us/product/X")], None),
        ([(PS5, "https://store.playstation.com:8443/en-us/product/X")], None),
        ([], None),
    ],
)
def test_invalid_store_url_is_ignored(urls, expected):
    assert choose_store_url(native(1, "G", store_urls=urls)) == expected


def test_an_invalid_preferred_link_falls_to_the_next_valid_platform():
    record = native(1, "G", store_urls=[(PS5, "http://store.playstation.com/x"), (PS4, STORE)])
    assert choose_store_url(record) == STORE


# ---------------------------------------------------------------------------
# The pass against SQL
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def fake_encoder(monkeypatch):
    class Encoder:
        def encode(self, texts, **kwargs):
            return [V1 for _ in texts]

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "verified-test")
    monkeypatch.setattr(encoder, "load_encoder", lambda: Encoder())


async def seed_vocabulary(factory, *extra):
    async with factory.begin() as session:
        session.add(
            CatalogGame(app_id=1, name="Tag vocabulary fixture", tags={t: 1 for t in VOCABULARY})
        )
        for app_id, name in extra:
            session.add(CatalogGame(app_id=app_id, name=name, tags={"RPG": 1}))


async def run(factory, client, *, now=NOW, min_ratings=10, limit=None):
    async with factory.begin() as session:
        return await run_native_pass(session, client, now=now, min_ratings=min_ratings, limit=limit)


async def load(factory, game_id):
    key = native_catalog_key(native_catalog_id(game_id))
    async with factory() as session:
        return (
            await session.get(CatalogGame, key),
            await session.get(CatalogIgdbPlatform, key),
        )


async def test_a_published_row_has_cited_tags_vectors_identities_and_provenance(db_factory):
    await seed_vocabulary(db_factory)
    record = native(
        1234,
        "Stardust Odyssey",
        platforms=(PS4, PS5, PC),
        cover="co1abc",
        store_urls=[(PS5, STORE)],
        ratings=900,
    )
    client = FakeIGDB(walk=[record])

    result = await run(db_factory, client)

    game, prov = await load(db_factory, 1234)
    assert game.app_id == native_catalog_key("playstation:igdb-1234") < 0
    assert game.catalog_id == game.playstation_catalog_id == "playstation:igdb-1234"
    assert game.igdb_game_id == 1234 and game.name == "Stardust Odyssey"
    assert game.tags == {"RPG": 1, "Fantasy": 1, "Singleplayer": 1}
    assert game.platforms == ["PS4", "PS5"] and game.metadata_status == "ready"
    assert game.cover_url == "https://images.igdb.com/igdb/image/upload/t_cover_big/co1abc.jpg"
    assert game.store_links == [{"provider": "playstation", "url": STORE}]
    assert game.positive == game.negative == game.owners_min == 0
    assert game.embedding is not None and game.embedding_encoder_version == "verified-test"
    assert game.canonical_input_hash == game.embedding_input_hash
    assert (prov.origin, prov.resolution) == ("igdb_native", "published")
    assert prov.igdb_game_id == 1234 and prov.igdb_url == "https://www.igdb.com/games/game-1234"
    assert prov.igdb_platforms == [6, 48, 167] and prov.added_platforms == ["PS4", "PS5"]
    assert prov.playstation_store_url == STORE and prov.tag_map_version == IGDB_TAG_MAP_VERSION
    assert prov.withdrawn_reason is None and prov.checked_at == NOW
    async with db_factory() as session:
        releases = (
            await session.scalars(
                select(HyperionRelease.platform).where(
                    HyperionRelease.catalog_app_id == game.app_id
                )
            )
        ).all()
        assert sorted(releases) == ["PS4", "PS5"]
        assert len((await session.scalars(select(CatalogFeature))).all()) >= 1
        assert await get_catalog_version(session)
    assert result.counts == {"published": 1} and result.examples == {
        "published": ["Stardust Odyssey"]
    }
    assert client.walks[0][0] is None
    assert client.walks[0][1] == PLAYSTATION_NAME_FIELDS
    assert client.walks[1][0] == 10


async def test_a_game_below_the_floor_still_makes_a_same_named_game_ambiguous(db_factory):
    await seed_vocabulary(db_factory)
    popular = native(1, "Twin Name", ratings=500)
    obscure = native(2, "Twin Name", ratings=2)
    client = FakeIGDB(walk=[popular, obscure])

    result = await run(db_factory, client)

    assert result.counts == {"ambiguous": 1}
    assert await load(db_factory, 1) == (None, None)  # reported, never stored


async def test_skips_are_reported_by_reason_and_never_stored(db_factory):
    await seed_vocabulary(db_factory, (500, "Existing Catalog Name"))
    client = FakeIGDB(
        walk=[
            native(1, "On Steam", steam=("620",)),
            native(2, "Existing Catalog Name"),
            rec(3, "Thin", platforms=(PS4,), genres=["Role-playing (RPG)"]),
            native(4, "Good One"),
        ]
    )
    result = await run(db_factory, client)
    assert result.counts == {
        "on_steam": 1,
        "registry_owned": 1,
        "too_few_tags": 1,
        "published": 1,
    }
    for skipped in (1, 2, 3):
        assert await load(db_factory, skipped) == (None, None)
    assert (await load(db_factory, 4))[0] is not None


async def test_key_collision_skips_only_that_game_and_the_run_continues(db_factory):
    await seed_vocabulary(db_factory)
    colliding = native_catalog_key(native_catalog_id(18))
    async with db_factory.begin() as session:
        session.add(CatalogGame(app_id=colliding, name="Someone Else", tags={"RPG": 1}))
    result = await run(
        db_factory, FakeIGDB(walk=[native(18, "First Game"), native(19, "Second Game")])
    )
    assert result.counts == {"key_collision": 1, "published": 1}
    assert (await load(db_factory, 19))[0] is not None


async def test_a_rerun_with_nothing_changed_changes_no_catalog_row(db_factory):
    await seed_vocabulary(db_factory)
    client = FakeIGDB(walk=[native(1, "Alpha"), native(2, "Beta")])
    first = await run(db_factory, client)
    assert first.changed == 2
    async with db_factory() as session:
        stamps = {g.app_id: g.updated_at for g in await session.scalars(select(CatalogGame))}
        version = await get_catalog_version(session)

    second = await run(db_factory, client, now=NOW + timedelta(days=1))

    assert second.changed == 0 and second.counts == {"published": 2}
    async with db_factory() as session:
        assert {
            g.app_id: g.updated_at for g in await session.scalars(select(CatalogGame))
        } == stamps
        assert await get_catalog_version(session) == version


async def test_an_update_in_igdb_refreshes_the_row_and_its_vector(db_factory):
    await seed_vocabulary(db_factory)
    await run(db_factory, FakeIGDB(walk=[native(1, "Alpha", themes=["Fantasy"])]))
    before, _ = await load(db_factory, 1)
    renamed = native(1, "Alpha Reborn", themes=["Fantasy", "Horror"], cover="new")
    result = await run(db_factory, FakeIGDB(walk=[renamed]), now=NOW + timedelta(days=1))
    after, _ = await load(db_factory, 1)
    assert result.changed == 1 and after.name == "Alpha Reborn" and "Horror" in after.tags
    assert after.canonical_input_hash != before.canonical_input_hash
    assert after.embedding_input_hash == after.canonical_input_hash
    assert after.cover_url.endswith("/new.jpg") and after.app_id == before.app_id


async def test_limit_caps_new_publications_only(db_factory):
    await seed_vocabulary(db_factory)
    walk = [native(i, f"Game {i}") for i in (1, 2, 3)]
    result = await run(db_factory, FakeIGDB(walk=walk), limit=2)
    assert result.counts == {"published": 2}
    assert (await load(db_factory, 1))[0] is not None and (await load(db_factory, 3))[0] is None
    # Rows already published are still refreshed under a limit.
    again = await run(db_factory, FakeIGDB(walk=walk), limit=1, now=NOW + timedelta(days=1))
    assert (await load(db_factory, 3))[0] is not None and again.counts == {"published": 3}


# --- withdrawal -------------------------------------------------------------


async def publish_one(factory, record, **kwargs):
    await seed_vocabulary(factory)
    await run(factory, FakeIGDB(walk=[record]), **kwargs)
    game, _ = await load(factory, record.game_id)
    assert game is not None and game.metadata_status == "ready"
    return game


async def test_a_row_that_gains_a_steam_external_is_withdrawn_but_kept(db_factory):
    game = await publish_one(db_factory, native(1, "Alpha"))
    on_steam = native(1, "Alpha", steam=("620",))

    result = await run(db_factory, FakeIGDB(walk=[on_steam]), now=NOW + timedelta(days=1))

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and after.platforms == []
    assert after.app_id == game.app_id and after.embedding is not None
    assert after.tags == game.tags and after.playstation_catalog_id == "playstation:igdb-1"
    assert prov.resolution == "withdrawn" and prov.withdrawn_reason == "now_on_steam"
    assert prov.added_platforms == []
    assert result.counts == {"on_steam": 1, "withdrawn": 1}
    assert result.changed == 1
    async with db_factory() as session:
        releases = (
            await session.scalars(
                select(HyperionRelease.platform).where(
                    HyperionRelease.catalog_app_id == game.app_id
                )
            )
        ).all()
        assert releases == ["PS4"]  # lineage stays


async def test_a_name_that_becomes_shared_is_withdrawn_as_ambiguous(db_factory):
    await publish_one(db_factory, native(1, "Alpha"))
    walk = [native(1, "Alpha"), native(2, "Alpha")]
    await run(db_factory, FakeIGDB(walk=walk), now=NOW + timedelta(days=1))
    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and prov.withdrawn_reason == "ambiguous"
    assert (await load(db_factory, 2)) == (None, None)


async def test_a_catalog_row_taking_the_name_withdraws_it_as_registry_owned(db_factory):
    await publish_one(db_factory, native(1, "Alpha"))
    async with db_factory.begin() as session:
        session.add(CatalogGame(app_id=700, name="ALPHA", tags={"RPG": 1}))
    await run(db_factory, FakeIGDB(walk=[native(1, "Alpha")]), now=NOW + timedelta(days=1))
    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and prov.withdrawn_reason == "registry_owned"


async def test_a_row_missing_from_a_higher_floor_walk_stays_published(db_factory):
    await publish_one(db_factory, native(1, "Alpha", ratings=50))
    record = native(1, "Alpha", ratings=50)
    client = FakeIGDB(walk=[record], games=[record])

    result = await run(db_factory, client, min_ratings=100, now=NOW + timedelta(days=1))

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "ready" and after.platforms == ["PS4"]
    assert prov.resolution == "published" and result.changed == 0
    assert client.id_lookups == [[1]]
    assert result.counts.get("withdrawn", 0) == 0


@pytest.mark.parametrize(
    "later",
    [
        native(1, "Alpha", platforms=(PC,)),  # IGDB no longer lists PS4/PS5
        native(1, "Alpha", game_type=1),  # no longer a whole game
        None,  # IGDB no longer has the record
    ],
)
async def test_a_row_igdb_no_longer_lists_on_playstation_is_withdrawn(db_factory, later):
    await publish_one(db_factory, native(1, "Alpha"))
    client = FakeIGDB(walk=[], games=[later] if later else [])

    await run(db_factory, client, now=NOW + timedelta(days=1))

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and after.platforms == []
    assert prov.withdrawn_reason == "no_longer_on_playstation"


async def test_a_row_below_the_floor_that_gained_steam_is_still_withdrawn(db_factory):
    await publish_one(db_factory, native(1, "Alpha", ratings=50))
    later = native(1, "Alpha", ratings=50, steam=("620",))
    client = FakeIGDB(walk=[later], games=[later])
    await run(db_factory, client, min_ratings=100, now=NOW + timedelta(days=1))
    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"


async def test_a_withdrawn_row_whose_reason_clears_is_published_again(db_factory):
    await publish_one(db_factory, native(1, "Alpha"))
    walk = [native(1, "Alpha"), native(2, "Alpha")]
    await run(db_factory, FakeIGDB(walk=walk), now=NOW + timedelta(days=1))
    assert (await load(db_factory, 1))[0].metadata_status == "withdrawn"

    await run(db_factory, FakeIGDB(walk=[native(1, "Alpha")]), now=NOW + timedelta(days=2))

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "ready" and after.platforms == ["PS4"]
    assert prov.resolution == "published" and prov.withdrawn_reason is None
    assert prov.added_platforms == ["PS4"]


async def test_a_withdrawn_row_stays_withdrawn_and_is_not_rewritten(db_factory):
    await publish_one(db_factory, native(1, "Alpha"))
    await run(
        db_factory, FakeIGDB(walk=[native(1, "Alpha", steam=("5",))]), now=NOW + timedelta(days=1)
    )
    again = await run(
        db_factory, FakeIGDB(walk=[native(1, "Alpha", steam=("5",))]), now=NOW + timedelta(days=2)
    )
    # Still withdrawn, not re-counted, not re-bumped.
    assert again.changed == 0 and again.counts == {"on_steam": 1}


async def test_publishing_a_registry_entry_a_native_row_holds_fails_for_review(db_factory):
    from hyperion.catalog.playstation import publish_playstation_catalog
    from hyperion.catalog.playstation_registry import PlaystationCatalogEntry

    await publish_one(db_factory, native(1, "Alpha Game"))
    entry = PlaystationCatalogEntry(
        "playstation:alpha-game",
        "Alpha Game",
        ("PS4",),
        ("RPG",),
        ("https://www.playstation.com/en-us/games/alpha/",),
    )
    async with db_factory() as session:
        with pytest.raises(
            ValueError, match="held by an IGDB-native row; run playstation-catalog first"
        ):
            await publish_playstation_catalog(session, entries=(entry,))
    # A withdrawn native row no longer holds the name.
    await run(
        db_factory,
        FakeIGDB(walk=[native(1, "Alpha Game", steam=("5",))]),
        now=NOW + timedelta(days=1),
    )
    async with db_factory.begin() as session:
        assert await publish_playstation_catalog(session, entries=(entry,)) == 1


# --- review fixes: editions on Steam below the floor; a published row that becomes an edition


def test_an_edition_on_steam_below_the_floor_makes_the_base_on_steam_when_passed_in():
    base = native(1, "Base Game", ratings=400)
    assert decide([base])[1].resolution == "published"
    held = decide_native_rows(
        [base],
        name_counts=count_name_keys([base]),
        reserved_keys=frozenset(),
        taken_app_ids=frozenset(),
        own_app_ids=frozenset(),
        vocabulary=VOCABULARY,
        keyword_vocab=KEYWORDS,
        edition_on_steam=frozenset({1}),
    )
    assert held[0].resolution == "on_steam"


async def test_an_edition_on_steam_that_never_clears_the_floor_keeps_the_base_off_the_catalog(
    db_factory,
):
    await seed_vocabulary(db_factory)
    base = native(1, "Base Game", ratings=400)
    edition = native(2, "Base Game Deluxe", ratings=4, version_parent=1, steam=("620",))
    client = FakeIGDB(walk=[base, edition])

    result = await run(db_factory, client)  # floor 10: the edition is not in the floored walk

    assert result.counts == {"on_steam": 1}
    assert await load(db_factory, 1) == (None, None)
    # The name pass is the one that reads the Steam uid.
    assert "external_games.uid" in client.walks[0][1]


async def test_a_published_base_is_withdrawn_when_a_low_rated_edition_gains_steam(db_factory):
    await publish_one(db_factory, native(1, "Base Game", ratings=400))
    edition = native(2, "Base Game Deluxe", ratings=4, version_parent=1, steam=("620",))
    client = FakeIGDB(walk=[native(1, "Base Game", ratings=400), edition])

    result = await run(db_factory, client, now=NOW + timedelta(days=1))

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and after.platforms == []
    assert prov.withdrawn_reason == "now_on_steam"
    assert result.counts == {"on_steam": 1, "withdrawn": 1}


async def test_an_unseen_published_base_is_withdrawn_for_an_edition_on_steam(db_factory):
    base = native(1, "Base Game", ratings=400)
    await publish_one(db_factory, base)
    edition = native(2, "Base Game Deluxe", ratings=4, version_parent=1, steam=("620",))
    # A floor above the base's own ratings: the floored walk does not return the base, so it
    # is re-read by id, but the edition is still in the unfloored name pass.
    client = FakeIGDB(walk=[base, edition], games=[base])

    await run(db_factory, client, min_ratings=500, now=NOW + timedelta(days=1))

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"


async def test_a_published_row_whose_record_gains_a_version_parent_is_withdrawn(db_factory):
    await publish_one(db_factory, native(1, "Alpha"))
    now_edition = native(1, "Alpha", version_parent=9)
    parent = native(9, "Alpha Original")  # a PS4/PS5 game: it represents the edition

    result = await run(
        db_factory, FakeIGDB(walk=[parent, now_edition]), now=NOW + timedelta(days=1)
    )

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and after.platforms == []
    assert prov.withdrawn_reason == "ambiguous"
    assert result.counts == {"published": 1, "edition": 1, "withdrawn": 1}


async def test_an_unseen_published_row_that_became_an_edition_is_withdrawn(db_factory):
    await publish_one(db_factory, native(1, "Alpha", ratings=50))
    edition = native(1, "Alpha", ratings=50, version_parent=9)
    parent = native(9, "Alpha Original", ratings=50)  # in the name pass, below the floor
    client = FakeIGDB(walk=[parent, edition], games=[edition])

    await run(db_factory, client, min_ratings=100, now=NOW + timedelta(days=1))

    after, prov = await load(db_factory, 1)
    assert after.metadata_status == "withdrawn" and prov.withdrawn_reason == "ambiguous"
