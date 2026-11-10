"""Two duplicate rules for the PlayStation catalog command (live evidence, 2026-11-09).

Rule 1: a Steam catalog row that resolves to the IGDB game of an IGDB-native row proves that
game is on Steam. The Steam row is decided as if no native row existed (normally flagged) and
the native row is withdrawn in the same run (`now_on_steam`); later native runs never republish
it. Registry native rows keep the `native_owned` behaviour.

Rule 2: an expanded game (game_type 10 with a parent_game, IGDB's Director's Cut) is an edition
exactly like a version_parent edition, in both passes.

Rule 3: an edition defers to its parent only when that parent is itself a PS4/PS5 game in the
unfloored name pass (so the parent can represent it). Otherwise the edition is a game of its own
and every other native rule applies to it; a published one is never withdrawn for being an edition.

Pure rules first, then the passes against D0 SQL with a fake IGDB client and encoder; nothing
reaches the network.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from hyperion.catalog import encoder
from hyperion.catalog.playstation import native_catalog_key
from hyperion.catalog.playstation_igdb import (
    REASK_AFTER,
    count_name_keys,
    decide_native_rows,
    decide_steam_flags,
    edition_parent,
    edition_parent_facts,
    native_catalog_id,
    refresh_playstation_catalog,
    release_parent,
    run_flag_pass,
)
from hyperion.catalog.playstation_registry import registry_title_keys
from hyperion.data_versions import get_catalog_version
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform
from hyperion.models.game_identity import HyperionRelease
from hyperion.profile.connected import title_key
from tests.catalog.playstation_igdb_fakes import FakeIGDB, rec
from tests.catalog.test_playstation_igdb_native import KEYWORDS, RICH, VOCABULARY
from tests.recommender.test_channels import V1

NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)
DAY = timedelta(days=1)
PC, PS4, PS5 = 6, 48, 167
CUT_NAME = "Ghost of Tsushima Director's Cut"  # a reviewed registry row


@pytest.fixture(autouse=True)
def fake_encoder(monkeypatch):
    class Encoder:
        def encode(self, texts, **kwargs):
            return [V1 for _ in texts]

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "verified-test")
    monkeypatch.setattr(encoder, "load_encoder", lambda: Encoder())


def native(game_id, name, **extra):
    return rec(game_id, name, platforms=extra.pop("platforms", (PS4, PS5)), **{**RICH, **extra})


def key(game_id: int) -> int:
    return native_catalog_key(native_catalog_id(game_id))


# ---------------------------------------------------------------------------
# Rule 2, pure: one helper decides the edition link
# ---------------------------------------------------------------------------


def test_edition_parent_reads_version_parent_and_the_parent_of_an_expanded_game():
    assert edition_parent(rec(1, version_parent=9)) == 9
    assert edition_parent(rec(1, game_type=10, parent_game=9)) == 9
    assert edition_parent(rec(1, game_type=10, version_parent=8, parent_game=9)) == 8
    # parent_game is a DLC/bundle link on every other game type; an expanded game with no
    # parent is a game of its own.
    assert edition_parent(rec(1, game_type=0, parent_game=9)) is None
    assert edition_parent(rec(1, game_type=9, parent_game=9)) is None
    assert edition_parent(rec(1, game_type=10)) is None
    assert edition_parent(rec(1, game_type=None, parent_game=9)) is None
    assert edition_parent(rec(1)) is None


def test_edition_parent_facts_read_steam_and_registry_names_through_both_links():
    registry = frozenset({"alphacut"})
    records = [
        native(2, "Alpha Cut", game_type=10, parent_game=1),
        native(3, "Beta Deluxe", version_parent=4, steam=("620",)),
        native(5, "Gamma", alt=["Alpha Cut"], version_parent=6),
        native(7, "Delta", game_type=10, parent_game=8, steam=("730",)),
        native(9, "Alpha Cut"),  # a game of its own: no parent, no fact about anyone else
    ]
    facts = edition_parent_facts(records, registry)
    assert facts.on_steam == {4, 8}
    assert facts.registry_owned == {1, 6}  # an alternative name counts too


def test_an_expanded_game_claim_is_judged_on_its_own_platforms_and_cites_no_parent():
    parent = rec(77, "X", platforms=(PC, PS4))
    pc_only = rec(80, "X Director's Cut", platforms=(PC,), game_type=10, parent_game=77)
    on_ps4 = rec(81, "X Cut Two", platforms=(PC, PS4), game_type=10, parent_game=77)
    decisions = {
        d.app_id: d
        for d in decide_steam_flags(
            [620, 621],
            {620: (pc_only,), 621: (on_ps4,)},
            {77: parent},
            native_igdb_ids=frozenset(),
            existing_igdb={},
        )
    }
    # The original's PS4 release is no evidence about a different product.
    assert (decisions[620].resolution, decisions[620].labels) == ("not_on_playstation", ())
    assert (decisions[621].resolution, decisions[621].labels) == ("flagged", ("PS4",))
    assert decisions[620].parent is None and decisions[621].parent is None


def test_an_expanded_game_never_shares_a_release_with_its_original_or_a_version_edition():
    cut = rec(80, "X Cut", platforms=(PC, PS4), game_type=10, parent_game=77)
    original = rec(77, "X", platforms=(PC,))
    goty = rec(81, "X GOTY", platforms=(PC,), version_parent=77)
    decisions = decide_steam_flags(
        [1, 2],
        {1: (cut,), 2: (original,)},
        {},
        native_igdb_ids=frozenset(),
        existing_igdb={},
    )
    assert [d.resolution for d in decisions] == ["flagged", "not_on_playstation"]
    # A version_parent edition and its original are one release (GTA V): shared, flagged on neither.
    shared = decide_steam_flags(
        [1, 2],
        {1: (goty,), 2: (original,)},
        {77: rec(77, platforms=(PC, PS4))},
        native_igdb_ids=frozenset(),
        existing_igdb={},
    )
    assert [d.resolution for d in shared] == ["shared_release", "shared_release"]
    # An expanded game does not join that group either.
    three = decide_steam_flags(
        [1, 2, 3],
        {1: (cut,), 2: (goty,), 3: (original,)},
        {77: rec(77, platforms=(PC, PS4))},
        native_igdb_ids=frozenset(),
        existing_igdb={},
    )
    assert [d.resolution for d in three] == ["flagged", "shared_release", "shared_release"]


def test_release_parent_reads_version_parent_only():
    assert release_parent(rec(1, version_parent=9)) == 9
    assert release_parent(rec(1, game_type=10, version_parent=8, parent_game=9)) == 8
    assert release_parent(rec(1, game_type=10, parent_game=9)) is None  # a different product
    assert release_parent(rec(1, game_type=4, parent_game=9)) is None
    assert release_parent(rec(1)) is None


def decide_native(records, **kwargs):
    return {
        d.record.game_id: d
        for d in decide_native_rows(
            records,
            name_counts=kwargs.pop("counts", None) or count_name_keys(records),
            reserved_keys=kwargs.pop("reserved", frozenset()),
            taken_app_ids=frozenset(),
            own_app_ids=frozenset(),
            vocabulary=VOCABULARY,
            keyword_vocab=KEYWORDS,
            **kwargs,
        )
    }


def test_an_expanded_game_is_skipped_as_an_edition_and_never_counts_a_name():
    base = native(1, "Alpha")
    cut = native(2, "Alpha", game_type=10, parent_game=1)
    decisions = decide_native([base, cut])
    assert decisions[2].resolution == "edition" and decisions[1].resolution == "published"
    assert count_name_keys([base, cut]) == {"alpha": 1}


def test_parent_game_on_any_other_game_type_is_not_an_edition():
    assert decide_native([native(3, "Gamma", parent_game=1)])[3].resolution == "published"
    assert decide_native([native(4, "Delta", game_type=10)])[4].resolution == "published"


def test_an_expanded_game_with_a_steam_external_makes_its_base_on_steam():
    base = native(1, "Alpha")
    cut = native(2, "Alpha Cut", game_type=10, parent_game=1, steam=("620",))
    decisions = decide_native([base, cut])
    assert (decisions[1].resolution, decisions[2].resolution) == ("on_steam", "edition")


@pytest.mark.parametrize(
    "edition",
    [
        native(2, "Alpha Deluxe", version_parent=1),
        native(2, "Alpha Cut", game_type=10, parent_game=1),
    ],
)
def test_a_base_whose_edition_holds_a_registry_name_is_registry_owned(edition):
    base = native(1, "Alpha")
    decisions = decide_native([base, edition], edition_registry_owned=frozenset({1}))
    assert (decisions[1].resolution, decisions[2].resolution) == ("registry_owned", "edition")
    # Skip order: a Steam release outranks the registry, exactly as for the game's own name.
    on_steam = decide_native(
        [native(1, "Alpha", steam=("5",))], edition_registry_owned=frozenset({1})
    )
    assert on_steam[1].resolution == "on_steam"


# ---------------------------------------------------------------------------
# Helpers for the passes
# ---------------------------------------------------------------------------


async def seed(factory, steam=()):
    async with factory.begin() as session:
        # A native-looking id keeps the vocabulary row out of the flag pass's candidates.
        session.add(
            CatalogGame(app_id=-999, name="Tag vocabulary fixture", tags={t: 1 for t in VOCABULARY})
        )
        for app_id, name in steam:
            session.add(CatalogGame(app_id=app_id, name=name, tags={"RPG": 1}))


async def run(factory, client, *, now=NOW, **kwargs):
    return await refresh_playstation_catalog(factory, client, now=now, **kwargs)


async def load(factory, app_id):
    async with factory() as session:
        return await session.get(CatalogGame, app_id), await session.get(
            CatalogIgdbPlatform, app_id
        )


async def version(factory) -> int:
    async with factory() as session:
        return int(await get_catalog_version(session))


async def games_snapshot(factory):
    async with factory() as session:
        return {
            g.app_id: (g.name, g.platforms, g.metadata_status, g.updated_at)
            for g in await session.scalars(select(CatalogGame))
        }


async def publish(factory, *records, now=NOW):
    """The state PR #30's run left behind: these IGDB games published as native rows."""
    await run(factory, FakeIGDB(walk=list(records)), part="native", now=now)
    for record in records:
        game, _ = await load(factory, key(record.game_id))
        assert game is not None and game.metadata_status == "ready"


async def add_steam_provenance(factory, app_id, resolution, *, game=None, parent=None):
    async with factory.begin() as session:
        session.add(
            CatalogIgdbPlatform(
                app_id=app_id,
                origin="steam_flag",
                resolution=resolution,
                igdb_game_id=game,
                igdb_parent_game_id=parent,
                checked_at=NOW,
            )
        )


# ---------------------------------------------------------------------------
# Rule 1: the live cases (The Last Door, Disney Infinity 3.0, Godfall)
# ---------------------------------------------------------------------------

LIVE = [
    pytest.param(
        500, "The Last Door", 910001, "The Last Door - Collector's Edition", id="last-door"
    ),
    pytest.param(
        510, "Disney Infinity 3.0", 910002, "Disney Infinity 3.0: Gold Edition", id="disney"
    ),
    pytest.param(520, "Godfall", 910003, "Godfall Ultimate Edition", id="godfall"),
]


@pytest.mark.parametrize(("game_id", "name", "steam_app", "steam_name"), LIVE)
async def test_a_steam_edition_of_a_native_game_withdraws_the_native_row_and_is_flagged(
    db_factory, game_id, name, steam_app, steam_name
):
    await seed(db_factory, [(steam_app, steam_name)])
    game = native(game_id, name)
    await publish(db_factory, game)
    # PR #30 recorded the Steam row native_owned and left it unlabelled.
    await add_steam_provenance(
        db_factory, steam_app, "native_owned", game=game_id + 1, parent=game_id
    )
    edition = rec(game_id + 1, steam_name, platforms=(PC,), version_parent=game_id)
    client = FakeIGDB(walk=[game], claims={steam_app: (edition,)}, games=[game])
    before = await version(db_factory)

    result = await run(db_factory, client, now=NOW + DAY)

    assert result.flags.counts == {"flagged": 1, "withdrawn": 1}
    assert result.flags.examples["withdrawn"] == [name]
    steam, steam_prov = await load(db_factory, steam_app)
    assert steam.platforms == ["PC", "PS4", "PS5"] and steam.igdb_game_id == game_id + 1
    assert steam_prov.resolution == "flagged" and steam_prov.igdb_parent_game_id == game_id
    assert steam_prov.added_platforms == ["PC", "PS4", "PS5"]
    row, prov = await load(db_factory, key(game_id))
    assert row.metadata_status == "withdrawn" and row.platforms == []
    assert row.embedding is not None and row.playstation_catalog_id == native_catalog_id(game_id)
    assert (prov.resolution, prov.withdrawn_reason) == ("withdrawn", "now_on_steam")
    assert prov.added_platforms == [] and prov.checked_at == NOW + DAY
    assert result.bumped and await version(db_factory) == before + 1
    async with db_factory() as session:
        releases = await session.scalars(
            select(HyperionRelease.platform).where(HyperionRelease.catalog_app_id == key(game_id))
        )
        assert sorted(releases) == ["PS4", "PS5"]  # lineage stays
        in_scope = (
            await session.scalars(
                select(CatalogGame.app_id)
                .where(CatalogGame.platforms.contains(["PS4"]))
                .where(CatalogGame.metadata_status != "withdrawn")
            )
        ).all()
    assert in_scope == [steam_app]  # one row for the game in the PlayStation scope, never both


@pytest.mark.parametrize(("game_id", "name", "steam_app", "steam_name"), LIVE)
async def test_a_later_run_neither_republishes_nor_withdraws_the_game_again(
    db_factory, game_id, name, steam_app, steam_name
):
    await seed(db_factory, [(steam_app, steam_name)])
    game = native(game_id, name)
    await publish(db_factory, game)
    edition = rec(game_id + 1, steam_name, platforms=(PC,), version_parent=game_id)
    claims = {steam_app: (edition,)}
    await run(db_factory, FakeIGDB(walk=[game], claims=claims, games=[game]), now=NOW + DAY)
    games = await games_snapshot(db_factory)
    _, withdrawn_prov = await load(db_factory, key(game_id))
    before = await version(db_factory)

    # A day later the Steam row is fresh: nothing is asked and nothing is rewritten.
    client = FakeIGDB(walk=[game], games=[game])
    again = await run(db_factory, client, now=NOW + 2 * DAY)

    assert again.native.counts == {"on_steam": 1} and again.flags.counts == {}
    assert again.changed == 0 and not again.bumped and client.lookups == []
    assert await games_snapshot(db_factory) == games
    assert await version(db_factory) == before

    # Past the 30-day re-ask the Steam row is asked again and answers the same: still one
    # flagged Steam row, and the native row is neither republished nor withdrawn a second time.
    later_client = FakeIGDB(walk=[game], claims=claims, games=[game])
    later = await run(db_factory, later_client, now=NOW + DAY + REASK_AFTER + DAY)

    assert later_client.lookups == [[steam_app]]
    assert later.native.counts == {"on_steam": 1} and later.flags.counts == {"flagged": 1}
    assert later.changed == 0 and not later.bumped
    assert await games_snapshot(db_factory) == games
    _, prov = await load(db_factory, key(game_id))
    assert prov.checked_at == withdrawn_prov.checked_at  # the withdrawal is not re-recorded
    assert await version(db_factory) == before


async def test_a_claim_the_native_pass_would_not_trust_withdraws_nothing_and_never_flaps(
    db_factory,
):
    # The Steam row's own canonical id (999) disagrees with IGDB's claim (game 5): ambiguous.
    # The native pass does not trust an ambiguous row as proof the game is on Steam, so
    # withdrawing on it would be undone by the next native run and redone at every re-ask.
    await seed(db_factory, [(620, "Alpha Steam")])
    async with db_factory.begin() as session:
        (await session.get(CatalogGame, 620)).igdb_game_id = 999
    await publish(db_factory, native(5, "Alpha"))
    claims = {620: (rec(5, "Alpha Steam", platforms=(PC, PS4)),)}
    games = await games_snapshot(db_factory)

    first = await run(db_factory, FakeIGDB(walk=[native(5, "Alpha")], claims=claims), now=NOW + DAY)
    later = await run(
        db_factory,
        FakeIGDB(walk=[native(5, "Alpha")], claims=claims),
        now=NOW + DAY + REASK_AFTER + DAY,
    )

    assert first.flags.counts == later.flags.counts == {"ambiguous": 1}
    assert first.native.counts == later.native.counts == {"published": 1}
    assert first.changed == later.changed == 0
    row, _ = await load(db_factory, key(5))
    assert row.metadata_status == "ready" and row.platforms == ["PS4", "PS5"]
    assert await games_snapshot(db_factory) == games


async def test_a_registry_owned_steam_edition_does_not_withdraw_an_igdb_native_parent(db_factory):
    # The registry names this Steam edition's game, so the Steam row is native_owned. Whether
    # an IGDB-native row for the parent still exists is the native pass's call (registry_owned),
    # never the flag pass's: native_owned is not a Steam proof.
    await seed(db_factory, [(2420110, "Horizon Forbidden West Complete Edition")])
    parent = native(700, "Zero Dawn Sequel", platforms=(PS4, PS5))
    await publish(db_factory, parent)
    edition = rec(
        901, "Horizon Forbidden West: Complete Edition", platforms=(PC,), version_parent=700
    )
    client = FakeIGDB(claims={2420110: (edition,)}, games=[rec(700, "Horizon Forbidden West")])

    result = await run(db_factory, client, part="flags", now=NOW + DAY)

    assert result.flags.counts == {"native_owned": 1}
    assert (await load(db_factory, key(700)))[0].metadata_status == "ready"


async def test_a_steam_row_that_claims_the_native_game_directly_flags_and_withdraws(db_factory):
    await seed(db_factory, [(620, "Alpha Steam")])
    game = native(5, "Alpha")
    await publish(db_factory, game)
    steam_claim = rec(5, "Alpha", platforms=(PC, PS4))
    client = FakeIGDB(claims={620: (steam_claim,)})

    result = await run(db_factory, client, part="flags", now=NOW + DAY)

    steam, _ = await load(db_factory, 620)
    assert steam.platforms == ["PC", "PS4"] and result.flags.counts == {
        "flagged": 1,
        "withdrawn": 1,
    }
    row, prov = await load(db_factory, key(5))
    assert row.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"


async def test_two_steam_editions_of_a_native_game_are_shared_and_still_withdraw_it(db_factory):
    await seed(db_factory, [(910101, "Alpha Standard Edition"), (910102, "Alpha Cut Edition")])
    game = native(500, "Alpha")
    await publish(db_factory, game)
    claims = {
        910101: (rec(501, "Alpha Standard", platforms=(PC,), version_parent=500),),
        910102: (rec(502, "Alpha Cut", platforms=(PC,), version_parent=500),),
    }

    result = await run(
        db_factory, FakeIGDB(claims=claims, games=[game]), part="flags", now=NOW + DAY
    )

    assert result.flags.counts == {"shared_release": 2, "withdrawn": 1}
    for app_id in (910101, 910102):
        steam, prov = await load(db_factory, app_id)
        assert steam.platforms == [] and prov.resolution == "shared_release"
    row, prov = await load(db_factory, key(500))
    assert row.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"


async def test_a_steam_app_two_games_claim_proves_nothing_and_withdraws_nothing(db_factory):
    await seed(db_factory, [(620, "Alpha Steam")])
    await publish(db_factory, native(5, "Alpha"))
    # Two IGDB games claim the Steam app: which one is on Steam is not known.
    claims = {620: (rec(5, "Alpha", platforms=(PC, PS4)), rec(9, "Other", platforms=(PC,)))}

    result = await run(db_factory, FakeIGDB(claims=claims), part="flags", now=NOW + DAY)

    assert result.flags.counts == {"ambiguous": 1}
    assert (await load(db_factory, key(5)))[0].metadata_status == "ready"


async def test_part_flags_alone_withdraws_and_a_dry_run_writes_nothing(db_factory):
    await seed(db_factory, [(620, "Alpha Edition")])
    await publish(db_factory, native(5, "Alpha"))
    edition = rec(6, "Alpha Edition", platforms=(PC,), version_parent=5)
    client = FakeIGDB(claims={620: (edition,)}, games=[native(5, "Alpha")])
    games = await games_snapshot(db_factory)

    dry = await run(db_factory, client, part="flags", dry_run=True, now=NOW + DAY)

    assert dry.flags.counts == {"flagged": 1, "withdrawn": 1} and dry.native is None
    assert await games_snapshot(db_factory) == games

    real = await run(db_factory, client, part="flags", now=NOW + DAY)
    assert real.flags.counts == {"flagged": 1, "withdrawn": 1} and real.bumped
    assert (await load(db_factory, key(5)))[0].metadata_status == "withdrawn"


async def test_a_registry_native_row_carrying_the_game_still_owns_it(db_factory):
    await seed(db_factory, [(620, "Portal Two")])
    async with db_factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=-9,
                name="Registry Five",
                tags={},
                igdb_game_id=5,
                playstation_catalog_id="playstation:registry-five",
                platforms=["PS4"],
                metadata_status="ready",
            )
        )
    client = FakeIGDB(claims={620: (rec(5, "Portal Two", platforms=(PC, PS4)),)})

    result = await run(db_factory, client, part="flags")

    steam, prov = await load(db_factory, 620)
    assert prov.resolution == "native_owned" and steam.platforms == []
    registry, _ = await load(db_factory, -9)
    assert registry.metadata_status == "ready" and registry.platforms == ["PS4"]
    assert result.flags.counts == {"native_owned": 1}


async def test_a_steam_edition_of_a_registry_game_stays_native_owned_beside_igdb_native_rows(
    db_factory,
):
    await seed(db_factory, [(2420110, "Horizon Forbidden West Complete Edition")])
    await publish(db_factory, native(900, "Unrelated Game"))
    edition = rec(
        901, "Horizon Forbidden West: Complete Edition", platforms=(PC,), version_parent=700
    )
    parent = rec(700, "Horizon Forbidden West", platforms=(PC, PS4, PS5))
    client = FakeIGDB(claims={2420110: (edition,)}, games=[parent])

    result = await run(db_factory, client, part="flags", now=NOW + DAY)

    steam, prov = await load(db_factory, 2420110)
    assert prov.resolution == "native_owned" and steam.platforms == []
    assert prov.igdb_parent_game_id == 700 and result.flags.counts == {"native_owned": 1}
    assert (await load(db_factory, key(900)))[0].metadata_status == "ready"


async def test_a_steam_row_claiming_an_expanded_game_is_judged_on_its_own_platforms(db_factory):
    await seed(db_factory, [(620, "X Director's Cut")])
    cut = rec(80, "X Director's Cut", platforms=(PC,), game_type=10, parent_game=77)
    client = FakeIGDB(claims={620: (cut,)}, games=[rec(77, "X", platforms=(PC, PS4, PS5))])
    async with db_factory.begin() as session:
        await run_flag_pass(session, client, now=NOW, refresh=False, limit=None)
    game, prov = await load(db_factory, 620)
    assert game.platforms == [] and game.igdb_game_id is None
    assert prov.resolution == "not_on_playstation" and prov.igdb_game_id == 80
    assert prov.igdb_parent_game_id is None and prov.igdb_platforms == [6]
    assert client.id_lookups == []  # parent_game is no release link: no parent is fetched


# ---------------------------------------------------------------------------
# Rule 1: the native pass trusts what the flag pass proved
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("resolution", ["flagged", "not_on_playstation", "shared_release"])
@pytest.mark.parametrize("cited", ["game", "parent"])
async def test_a_game_a_steam_row_resolved_to_is_on_steam(db_factory, resolution, cited):
    await seed(db_factory, [(620, "Alpha Edition")])
    ids = {"game": (1, None), "parent": (2, 1)}[cited]
    await add_steam_provenance(db_factory, 620, resolution, game=ids[0], parent=ids[1])

    result = await run(db_factory, FakeIGDB(walk=[native(1, "Alpha")]), part="native")

    assert result.native.counts == {"on_steam": 1}
    assert await load(db_factory, key(1)) == (None, None)  # reported, never stored


@pytest.mark.parametrize("resolution", ["native_owned", "ambiguous", "no_match", "registry_owned"])
async def test_a_steam_resolution_that_does_not_name_the_game_proves_nothing(
    db_factory, resolution
):
    await seed(db_factory, [(620, "Alpha Edition")])
    await add_steam_provenance(db_factory, 620, resolution, game=2, parent=1)

    result = await run(db_factory, FakeIGDB(walk=[native(1, "Alpha")]), part="native")

    assert result.native.counts == {"published": 1}


async def test_a_published_row_below_a_higher_floor_is_withdrawn_when_a_steam_row_resolved_to_it(
    db_factory,
):
    await seed(db_factory, [(620, "Alpha Edition")])
    base = native(1, "Alpha", ratings=50)
    await publish(db_factory, base)
    await add_steam_provenance(db_factory, 620, "flagged", game=2, parent=1)
    client = FakeIGDB(walk=[base], games=[base])

    await run(db_factory, client, part="native", min_ratings=100, now=NOW + DAY)

    row, prov = await load(db_factory, key(1))
    assert row.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"
    assert client.id_lookups == [[1]]


# ---------------------------------------------------------------------------
# Rule 2: the native pass (Ghost of Tsushima and other expanded games)
# ---------------------------------------------------------------------------


def test_the_ghost_of_tsushima_cut_is_a_reviewed_registry_name():
    assert title_key(CUT_NAME) in registry_title_keys()
    assert title_key("Ghost of Tsushima") not in registry_title_keys()


async def test_a_base_next_to_a_registry_directors_cut_is_registry_owned_not_published(
    db_factory,
):
    await seed(db_factory)
    base = native(700, "Ghost of Tsushima")
    cut = native(701, CUT_NAME, game_type=10, parent_game=700)

    result = await run(db_factory, FakeIGDB(walk=[base, cut]), part="native")

    assert result.native.counts == {"registry_owned": 1, "edition": 1}
    assert await load(db_factory, key(700)) == (None, None)
    assert await load(db_factory, key(701)) == (None, None)


@pytest.mark.parametrize(
    ("cut_ratings", "min_ratings", "expected"),
    [
        (300, 10, {"registry_owned": 1, "edition": 1, "withdrawn": 1}),
        (2, 10, {"registry_owned": 1, "withdrawn": 1}),  # the cut never clears the floor
        (300, 1000, {"withdrawn": 1}),  # the base is not walked at all: re-read by id
    ],
)
async def test_a_published_base_is_withdrawn_when_its_directors_cut_is_a_registry_row(
    db_factory, cut_ratings, min_ratings, expected
):
    await seed(db_factory)
    base = native(700, "Ghost of Tsushima", ratings=400)
    await publish(db_factory, base)
    cut = native(701, CUT_NAME, ratings=cut_ratings, game_type=10, parent_game=700)
    client = FakeIGDB(walk=[base, cut], games=[base])

    result = await run(db_factory, client, part="native", min_ratings=min_ratings, now=NOW + DAY)

    assert result.native.counts == expected
    row, prov = await load(db_factory, key(700))
    assert row.metadata_status == "withdrawn" and row.platforms == []
    assert (prov.resolution, prov.withdrawn_reason) == ("withdrawn", "registry_owned")
    assert row.embedding is not None  # nothing is deleted

    # A second run withdraws nothing again and changes no catalog row.
    games, before = await games_snapshot(db_factory), await version(db_factory)
    again = await run(db_factory, client, part="native", min_ratings=min_ratings, now=NOW + 2 * DAY)
    assert again.changed == 0 and not again.bumped
    assert again.native.counts == {k: v for k, v in expected.items() if k != "withdrawn"}
    assert await games_snapshot(db_factory) == games and await version(db_factory) == before


async def test_an_expanded_game_on_steam_below_the_floor_keeps_its_base_off_the_catalog(
    db_factory,
):
    await seed(db_factory)
    base = native(1, "Base Game", ratings=400)
    cut = native(2, "Base Game Cut", ratings=4, game_type=10, parent_game=1, steam=("620",))

    result = await run(db_factory, FakeIGDB(walk=[base, cut]), part="native")

    assert result.native.counts == {"on_steam": 1}
    assert await load(db_factory, key(1)) == (None, None)


@pytest.mark.parametrize("min_ratings", [10, 500])
async def test_a_published_base_is_withdrawn_when_its_expanded_game_gains_steam(
    db_factory, min_ratings
):
    await seed(db_factory)
    base = native(1, "Base Game", ratings=400)
    await publish(db_factory, base)
    cut = native(2, "Base Game Cut", ratings=4, game_type=10, parent_game=1, steam=("620",))

    await run(
        db_factory,
        FakeIGDB(walk=[base, cut], games=[base]),
        part="native",
        min_ratings=min_ratings,
        now=NOW + DAY,
    )

    row, prov = await load(db_factory, key(1))
    assert row.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"


@pytest.mark.parametrize("seen", [True, False])
async def test_a_published_row_that_becomes_an_expanded_game_is_withdrawn_like_an_edition(
    db_factory, seen
):
    await seed(db_factory)
    await publish(db_factory, native(1, "Alpha", ratings=50))
    cut = native(1, "Alpha", ratings=50, game_type=10, parent_game=9)
    parent = native(9, "Alpha Original", ratings=50)  # a PS4/PS5 game: it represents the cut
    client = FakeIGDB(walk=[parent, cut], games=[cut])

    result = await run(
        db_factory, client, part="native", min_ratings=10 if seen else 100, now=NOW + DAY
    )

    row, prov = await load(db_factory, key(1))
    assert row.metadata_status == "withdrawn" and row.platforms == []
    assert prov.withdrawn_reason == "ambiguous"
    assert result.native.counts == (
        {"published": 1, "edition": 1, "withdrawn": 1} if seen else {"withdrawn": 1}
    )


async def test_an_expanded_game_without_a_parent_is_still_a_game_of_its_own(db_factory):
    await seed(db_factory)
    result = await run(db_factory, FakeIGDB(walk=[native(4, "Delta", game_type=10)]), part="native")
    assert result.native.counts == {"published": 1}


# ---------------------------------------------------------------------------
# Rule 3: an edition defers only to a parent that is itself a PS4/PS5 game
# ---------------------------------------------------------------------------

PS3 = 9


def test_an_edition_whose_parent_is_not_a_playstation_game_is_a_game_of_its_own():
    full_body = native(2, "Catherine: Full Body", version_parent=1)  # Catherine: PS3 only
    sigma_cut = native(4, "Sigma Cut", game_type=10, parent_game=3)
    decisions = decide_native([full_body, sigma_cut])
    assert (decisions[2].resolution, decisions[4].resolution) == ("published", "published")
    assert decisions[2].labels == ("PS4", "PS5")


def test_an_edition_of_a_playstation_game_still_defers_to_it():
    records = [
        native(1, "Catherine"),
        native(2, "Catherine: Full Body", version_parent=1),
        native(3, "Sigma", game_type=10, parent_game=1),
    ]
    decisions = decide_native(records)
    assert [decisions[i].resolution for i in (1, 2, 3)] == ["published", "edition", "edition"]


def test_the_parent_counts_when_the_name_pass_has_it_even_below_the_rating_floor():
    edition = native(2, "Alpha Deluxe", version_parent=1)
    assert decide_native([edition], playstation_ids=frozenset({1, 2}))[2].resolution == "edition"
    assert decide_native([edition], playstation_ids=frozenset({2}))[2].resolution == "published"


def test_a_standalone_edition_is_judged_by_every_other_native_rule():
    on_steam = native(2, "Alpha Deluxe", version_parent=1, steam=("5",))
    assert decide_native([on_steam])[2].resolution == "on_steam"

    owned = native(3, "Bloodborne GOTY", version_parent=1)
    reserved = frozenset({title_key("Bloodborne GOTY")})
    assert decide_native([owned], reserved=reserved)[3].resolution == "registry_owned"

    thin = rec(
        4,
        "Thin Edition",
        platforms=(PS4,),
        version_parent=1,
        genres=["Role-playing (RPG)"],
        themes=["Fantasy"],
    )
    assert decide_native([thin])[4].resolution == "too_few_tags"

    # It counts as a game for the name it carries, so a twin makes both ambiguous.
    twin = decide_native([native(5, "Gamma Deluxe", version_parent=1), native(6, "Gamma Deluxe")])
    assert (twin[5].resolution, twin[6].resolution) == ("ambiguous", "ambiguous")


def test_count_name_keys_counts_a_standalone_edition_but_not_a_deferred_one():
    assert count_name_keys([native(2, "Alpha", version_parent=1)]) == {"alpha": 1}
    deferred = [native(1, "Beta"), native(2, "Alpha", version_parent=1)]
    assert count_name_keys(deferred) == {"beta": 1}
    assert count_name_keys([native(2, "Alpha", version_parent=1)], frozenset({1, 2})) == {}


STANDALONE = [
    pytest.param(
        600, "Catherine: Full Body", 599, "Catherine", {"version_parent": 599}, id="catherine"
    ),
    pytest.param(
        610, "Ninja Gaiden Sigma", 609, "Ninja Gaiden", {"version_parent": 609}, id="ninja"
    ),
    pytest.param(
        620,
        "Virtua Fighter 5 Ultimate Showdown",
        619,
        "Virtua Fighter 5",
        {"game_type": 10, "parent_game": 619},
        id="vf5-expanded",
    ),
]


@pytest.mark.parametrize(("game_id", "name", "parent_id", "parent_name", "link"), STANDALONE)
async def test_an_edition_of_a_game_outside_playstation_is_published_as_its_own_game(
    db_factory, game_id, name, parent_id, parent_name, link
):
    await seed(db_factory)
    ps3_parent = rec(parent_id, parent_name, platforms=(PS3,))
    edition = native(game_id, name, **link)

    result = await run(db_factory, FakeIGDB(walk=[edition], games=[ps3_parent]), part="native")

    assert result.native.counts == {"published": 1}
    row, prov = await load(db_factory, key(game_id))
    assert (row.name, row.metadata_status, row.platforms) == (name, "ready", ["PS4", "PS5"])
    assert (prov.resolution, prov.withdrawn_reason, prov.igdb_game_id) == (
        "published",
        None,
        game_id,
    )
    assert await load(db_factory, key(parent_id)) == (None, None)


@pytest.mark.parametrize(("game_id", "name", "parent_id", "parent_name", "link"), STANDALONE)
async def test_an_edition_of_a_playstation_game_is_still_skipped_for_its_parent(
    db_factory, game_id, name, parent_id, parent_name, link
):
    await seed(db_factory)
    parent = native(parent_id, parent_name)
    edition = native(game_id, name, **link)

    result = await run(db_factory, FakeIGDB(walk=[parent, edition]), part="native")

    assert result.native.counts == {"published": 1, "edition": 1}
    assert await load(db_factory, key(parent_id)) != (None, None)
    assert await load(db_factory, key(game_id)) == (None, None)


async def test_an_edition_whose_parent_is_below_the_floor_still_defers_to_it(db_factory):
    await seed(db_factory)
    parent = native(1, "Obscure Base", ratings=2)
    edition = native(2, "Obscure Base Deluxe", ratings=300, version_parent=1)

    result = await run(db_factory, FakeIGDB(walk=[parent, edition]), part="native", min_ratings=10)

    # The name pass, not the floor, says the parent is a PlayStation game.
    assert result.native.counts == {"edition": 1}
    assert await load(db_factory, key(2)) == (None, None)


async def test_a_row_withdrawn_as_an_edition_is_published_again_when_the_parent_is_no_ps_game(
    db_factory,
):
    await seed(db_factory)
    await publish(db_factory, native(600, "Catherine: Full Body"))
    # The state the first duplicate rules left: the edition withdrawn, its parent thought to
    # represent it.
    edition = native(600, "Catherine: Full Body", version_parent=599)
    parent = native(599, "Catherine")
    await run(db_factory, FakeIGDB(walk=[parent, edition]), part="native", now=NOW + DAY)
    row, prov = await load(db_factory, key(600))
    assert row.metadata_status == "withdrawn" and row.platforms == []
    assert (prov.resolution, prov.withdrawn_reason) == ("withdrawn", "ambiguous")
    before = await version(db_factory)

    # IGDB's PlayStation walk does not hold the parent: Catherine is a PS3 game.
    ps3_parent = rec(599, "Catherine", platforms=(PS3,))
    client = FakeIGDB(walk=[edition], games=[ps3_parent])
    result = await run(db_factory, client, part="native", now=NOW + 2 * DAY)

    # The edition is back; the old parent row, no PS4/PS5 game in this walk, is withdrawn.
    assert result.native.counts == {"published": 1, "withdrawn": 1}
    row, prov = await load(db_factory, key(600))
    assert (row.metadata_status, row.platforms) == ("ready", ["PS4", "PS5"])
    assert (prov.resolution, prov.withdrawn_reason) == ("published", None)
    assert result.bumped and await version(db_factory) == before + 1


@pytest.mark.parametrize("seen", [True, False])
async def test_a_published_edition_of_a_game_outside_playstation_is_never_withdrawn_for_it(
    db_factory, seen
):
    await seed(db_factory)
    await publish(db_factory, native(600, "Catherine: Full Body", ratings=50))
    edition = native(600, "Catherine: Full Body", ratings=50, version_parent=599)
    client = FakeIGDB(walk=[edition], games=[edition, rec(599, "Catherine", platforms=(PS3,))])

    result = await run(
        db_factory, client, part="native", min_ratings=10 if seen else 100, now=NOW + DAY
    )

    row, prov = await load(db_factory, key(600))
    assert row.metadata_status == "ready" and row.platforms == ["PS4", "PS5"]
    assert (prov.resolution, prov.withdrawn_reason) == ("published", None)
    assert result.native.counts == ({"published": 1} if seen else {})


@pytest.mark.parametrize("seen", [True, False])
async def test_a_published_edition_is_withdrawn_once_its_parent_is_a_playstation_game(
    db_factory, seen
):
    await seed(db_factory)
    await publish(db_factory, native(600, "Catherine: Full Body", ratings=50))
    edition = native(600, "Catherine: Full Body", ratings=50, version_parent=599)
    parent = native(599, "Catherine", ratings=50)
    client = FakeIGDB(walk=[parent, edition], games=[edition])

    await run(db_factory, client, part="native", min_ratings=10 if seen else 100, now=NOW + DAY)

    row, prov = await load(db_factory, key(600))
    assert row.metadata_status == "withdrawn" and prov.withdrawn_reason == "ambiguous"


# ---------------------------------------------------------------------------
# Standalone expansions (game_type 4): Miles Morales, The Lost Legacy, First Light
# ---------------------------------------------------------------------------

STANDALONE_EXPANSION = 4
MILES = "Marvel's Spider-Man: Miles Morales"
LAUNCH = "Marvel's Spider-Man: Miles Morales - Launch Edition"


def miles(**extra):
    """IGDB's record: a standalone expansion of Marvel's Spider-Man, on Steam, on PS4 and PS5."""
    return native(
        800,
        MILES,
        game_type=STANDALONE_EXPANSION,
        parent_game=799,
        steam=("1817190",),
        **extra,
    )


def launch_edition(**extra):
    return native(801, LAUNCH, version_parent=800, **extra)


def test_a_standalone_expansion_is_a_game_of_its_own_whatever_its_parent_game_says():
    assert edition_parent(rec(1, game_type=STANDALONE_EXPANSION, parent_game=9)) is None
    assert edition_parent(miles()) is None
    # The same link on an expanded game (type 10) is an edition: the two are not alike.
    assert edition_parent(rec(1, game_type=10, parent_game=9)) == 9


def test_a_type_4_steam_claim_is_grouped_by_its_own_id_and_never_by_its_parent_game():
    expansion = rec(80, "Alpha Legacy", platforms=(PC, PS4), game_type=4, parent_game=77)
    base = rec(77, "Alpha", platforms=(PC, PS4))
    decisions = decide_steam_flags(
        [1, 2],
        {1: (expansion,), 2: (base,)},
        {77: base},
        native_igdb_ids=frozenset(),
        existing_igdb={},
    )
    # Grouped by parent_game the two Steam rows would be one release (`shared_release`).
    assert [d.resolution for d in decisions] == ["flagged", "flagged"]
    assert decisions[0].parent is None  # parent_game is not an edition link here


def test_a_type_4_claim_uses_its_own_platforms_not_those_of_its_parent_game():
    expansion = rec(80, "Alpha Legacy", platforms=(PC,), game_type=4, parent_game=77)
    base = rec(77, "Alpha", platforms=(PC, PS4))
    (decision,) = decide_steam_flags(
        [1], {1: (expansion,)}, {77: base}, native_igdb_ids=frozenset(), existing_igdb={}
    )
    assert (decision.resolution, decision.labels) == ("not_on_playstation", ())


def test_a_launch_edition_defers_to_its_standalone_expansion_which_is_on_steam():
    decisions = decide_native([miles(), launch_edition()])
    assert decisions[800].resolution == "on_steam"
    assert decisions[801].resolution == "edition"


def test_a_standalone_expansion_without_a_steam_release_is_published():
    decision = decide_native([native(810, "Lost Legacy", game_type=STANDALONE_EXPANSION)])[810]
    assert (decision.resolution, decision.labels) == ("published", ("PS4", "PS5"))


async def test_a_published_launch_edition_is_withdrawn_once_miles_morales_is_walked(db_factory):
    await seed(db_factory)
    # What the live run did: the parent was invisible to the walk, so the edition was published.
    await publish(db_factory, launch_edition())

    result = await run(
        db_factory, FakeIGDB(walk=[miles(), launch_edition()]), part="native", now=NOW + DAY
    )

    assert result.native.counts == {"on_steam": 1, "edition": 1, "withdrawn": 1}
    row, prov = await load(db_factory, key(801))
    assert row.metadata_status == "withdrawn" and row.platforms == []
    assert (prov.resolution, prov.withdrawn_reason) == ("withdrawn", "ambiguous")
    assert await load(db_factory, key(800)) == (None, None)  # on Steam: never a native row


async def test_a_steam_row_claimed_by_a_standalone_expansion_is_flagged_for_ps4_and_ps5(
    db_factory,
):
    await seed(db_factory, [(910020, "UNCHARTED: The Lost Legacy PC")])
    claim = rec(
        820,
        "Uncharted: The Lost Legacy",
        platforms=(PC, PS4, PS5),
        game_type=STANDALONE_EXPANSION,
        parent_game=819,
        steam=("910020",),
    )
    client = FakeIGDB(claims={910020: (claim,)}, games=[claim])

    result = await run(db_factory, client, part="flags")

    assert result.flags.counts == {"flagged": 1}
    steam, prov = await load(db_factory, 910020)
    assert steam.platforms == ["PC", "PS4", "PS5"] and steam.igdb_game_id == 820
    assert (prov.resolution, prov.igdb_game_id, prov.igdb_parent_game_id) == ("flagged", 820, None)
    assert prov.added_platforms == ["PC", "PS4", "PS5"]
    assert client.id_lookups == []  # parent_game is no edition link: no parent is fetched


async def test_the_miles_morales_steam_row_stays_with_the_reviewed_row_that_owns_it(db_factory):
    """The registry reviewed Miles Morales by hand, so its Steam row is `registry_owned` by its
    own name before IGDB is asked, and a Steam row IGDB claims for it is `native_owned`: the
    standalone expansion's wider walk does not flag or duplicate what the registry owns."""
    assert title_key(MILES) in registry_title_keys()
    await seed(db_factory, [(910021, MILES)])
    claim = miles(platforms=(PC, PS4, PS5))

    result = await run(db_factory, FakeIGDB(claims={910021: (claim,)}), part="flags")

    assert result.flags.counts == {"registry_owned": 1}
    steam, _ = await load(db_factory, 910021)
    assert steam.platforms != ["PC", "PS4", "PS5"]


# ---------------------------------------------------------------------------
# Rule 4: the flag pass treats an expanded game as a release of its own
# ---------------------------------------------------------------------------

PS3, X360, XONE = 9, 12, 49

EXPANDED_ON_STEAM = [
    pytest.param(
        1000, "Dark Souls II", 1001, "Dark Souls II: Scholar of the First Sin", id="dark-souls-2"
    ),
    pytest.param(1010, "Devil May Cry 4", 1011, "Devil May Cry 4 Special Edition", id="dmc-4"),
    pytest.param(1020, "Strike Suit Zero", 1021, "Strike Suit Zero: Director's Cut", id="ssz"),
    pytest.param(1030, "Observer", 1031, "Observer: System Redux", id="observer"),
]


@pytest.mark.parametrize(("orig_id", "orig_name", "cut_id", "cut_name"), EXPANDED_ON_STEAM)
async def test_a_steam_expanded_game_and_its_original_are_flagged_on_their_own_platforms(
    db_factory, orig_id, orig_name, cut_id, cut_name
):
    original_app, cut_app = 910000 + orig_id, 910000 + cut_id
    await seed(db_factory, [(original_app, orig_name), (cut_app, cut_name)])
    original = rec(orig_id, orig_name, platforms=(PC, PS3, X360))  # never on PS4
    cut = rec(
        cut_id,
        cut_name,
        platforms=(PC, PS3, X360, PS4, XONE),
        game_type=10,
        parent_game=orig_id,
    )
    client = FakeIGDB(claims={original_app: (original,), cut_app: (cut,)}, games=[original, cut])

    result = await run(db_factory, client, part="flags")

    assert result.flags.counts == {"not_on_playstation": 1, "flagged": 1}
    steam_original, original_prov = await load(db_factory, original_app)
    assert steam_original.platforms == []
    assert original_prov.resolution == "not_on_playstation"
    steam_cut, cut_prov = await load(db_factory, cut_app)
    assert steam_cut.platforms == ["PC", "PS4"] and cut_prov.resolution == "flagged"
    assert cut_prov.igdb_game_id == cut_id and cut_prov.igdb_parent_game_id is None
    assert cut_prov.igdb_platforms == [PC, PS3, X360, PS4, XONE]
    assert client.id_lookups == []  # parent_game is no release link: nothing is fetched


async def test_a_steam_expanded_game_never_invents_the_ps4_label_of_its_parent_game(db_factory):
    """Bully: Scholarship Edition (type 10, never on PS4) beside Bully's PS4 re-release."""
    await seed(db_factory, [(910110, "Bully: Scholarship Edition")])
    bully = native(1100, "Bully", platforms=(PS4,))
    await publish(db_factory, bully)
    scholarship = rec(
        1101, "Bully: Scholarship Edition", platforms=(PC, X360), game_type=10, parent_game=1100
    )
    client = FakeIGDB(walk=[bully], claims={910110: (scholarship,)}, games=[bully])

    result = await run(db_factory, client, now=NOW + DAY)

    assert result.flags.counts == {"not_on_playstation": 1}
    steam, prov = await load(db_factory, 910110)
    assert steam.platforms == [] and prov.resolution == "not_on_playstation"
    row, native_prov = await load(db_factory, key(1100))
    assert row.metadata_status == "ready" and row.platforms == ["PS4"]
    assert native_prov.resolution == "published" and native_prov.withdrawn_reason is None
    # No Steam proof exists for Bully: the cited games are the Steam release's own.
    assert (prov.igdb_game_id, prov.igdb_parent_game_id) == (1101, None)
    # ... and later runs, past the 30-day re-ask, publish and withdraw nothing.
    again = await run(db_factory, client, now=NOW + 2 * REASK_AFTER)
    assert again.native.counts == {"published": 1} and "withdrawn" not in again.flags.counts
    assert (await load(db_factory, key(1100)))[0].metadata_status == "ready"


async def test_the_flag_pass_alone_never_withdraws_the_base_of_a_flagged_expanded_game(
    db_factory,
):
    await seed(db_factory, [(910120, "Alpha Director's Cut")])
    base = native(1200, "Alpha Base")
    await publish(db_factory, base)
    cut = rec(1201, "Alpha Director's Cut", platforms=(PC, PS4), game_type=10, parent_game=1200)
    client = FakeIGDB(claims={910120: (cut,)}, games=[base])

    result = await run(db_factory, client, part="flags", now=NOW + DAY)

    assert result.flags.counts == {"flagged": 1}  # the claim cites the cut, not the base
    assert (await load(db_factory, key(1200)))[0].metadata_status == "ready"


async def test_a_native_base_whose_directors_cut_is_on_steam_and_ps4_is_still_on_steam(
    db_factory,
):
    await seed(db_factory, [(910130, "Alpha Director's Cut")])
    base = native(1200, "Alpha Base")
    await publish(db_factory, base)
    cut = native(
        1201,
        "Alpha Director's Cut",
        platforms=(PC, PS4, PS5),
        game_type=10,
        parent_game=1200,
        steam=("910130",),
    )
    client = FakeIGDB(walk=[base, cut], claims={910130: (cut,)}, games=[base])

    result = await run(db_factory, client, now=NOW + DAY)

    # The native pass reads the cut as an edition: its Steam uid puts the base on Steam.
    assert result.native.counts == {"on_steam": 1, "edition": 1, "withdrawn": 1}
    row, prov = await load(db_factory, key(1200))
    assert row.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"
    # The flag pass judges the Steam row on the cut's own platforms.
    assert result.flags.counts == {"flagged": 1}
    steam, steam_prov = await load(db_factory, 910130)
    assert steam.platforms == ["PC", "PS4", "PS5"]
    assert (steam_prov.igdb_game_id, steam_prov.igdb_parent_game_id) == (1201, None)
    assert client.id_lookups == []

    # Nothing changes the next time.
    games, before = await games_snapshot(db_factory), await version(db_factory)
    again = await run(db_factory, client, now=NOW + 2 * DAY)
    assert again.changed == 0 and not again.bumped
    assert await games_snapshot(db_factory) == games and await version(db_factory) == before


async def test_a_version_edition_of_a_native_game_still_withdraws_it_beside_an_expanded_game(
    db_factory,
):
    """Godfall Ultimate Edition (version_parent) proves Godfall is on Steam; a Steam expanded
    game of the same game, a different product, is flagged on its own and proves nothing."""
    await seed(db_factory, [(910140, "Godfall Ultimate Edition"), (910141, "Godfall Cut")])
    game = native(1300, "Godfall")
    await publish(db_factory, game)
    claims = {
        910140: (rec(1301, "Godfall Ultimate Edition", platforms=(PC,), version_parent=1300),),
        910141: (rec(1302, "Godfall Cut", platforms=(PC,), game_type=10, parent_game=1300),),
    }

    result = await run(
        db_factory, FakeIGDB(claims=claims, games=[game]), part="flags", now=NOW + DAY
    )

    assert result.flags.counts == {"flagged": 1, "not_on_playstation": 1, "withdrawn": 1}
    row, prov = await load(db_factory, key(1300))
    assert row.metadata_status == "withdrawn" and prov.withdrawn_reason == "now_on_steam"
    assert (await load(db_factory, 910140))[0].platforms == ["PC", "PS4", "PS5"]
    assert (await load(db_factory, 910141))[0].platforms == []
