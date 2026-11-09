"""Part A: label Steam catalog rows IGDB records as released on PS4/PS5.

Pure decision rules first, then the pass against D0 SQL with a fake IGDB client.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from hyperion.catalog.playstation_igdb import (
    PS_LABELS,
    REASK_AFTER,
    decide_steam_flags,
    run_flag_pass,
)
from hyperion.catalog.playstation_registry import PLAYSTATION_CATALOG, registry_title_keys
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.catalog_igdb_platform import CatalogIgdbPlatform
from hyperion.profile.connected import title_key
from tests.catalog.playstation_igdb_fakes import FakeIGDB, rec

NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)
PC, PS4, PS5 = 6, 48, 167


def decide(
    app_ids,
    claims,
    parents=None,
    *,
    native=frozenset(),
    existing=None,
    known=None,
    registry=frozenset(),
):
    return {
        d.app_id: d
        for d in decide_steam_flags(
            app_ids,
            claims,
            parents or {},
            native_igdb_ids=frozenset(native),
            existing_igdb=existing or {},
            known_groups=known,
            registry_keys=registry,
        )
    }


def test_labels_and_constants():
    assert PS_LABELS == {48: "PS4", 167: "PS5"}
    assert timedelta(days=30) == REASK_AFTER


def test_no_claim_is_no_match():
    assert decide([620], {})[620].resolution == "no_match"


def test_two_claiming_games_are_ambiguous_and_nothing_picks_one():
    decision = decide([620], {620: (rec(5, platforms=(PC, PS4)), rec(9, platforms=(PC, PS4)))})[620]
    assert decision.resolution == "ambiguous" and decision.record is None and decision.labels == ()


def test_only_whole_games_count_as_claims():
    # game_type 1 is DLC: not a game the Steam app can be.
    assert decide([620], {620: (rec(5, platforms=(PS4,), game_type=1),)})[620].resolution == (
        "no_match"
    )
    # A DLC claim next to a main game leaves exactly one claim.
    both = (rec(4, platforms=(PS4,), game_type=1), rec(5, platforms=(PS4,)))
    assert decide([620], {620: both})[620].resolution == "flagged"


def test_two_steam_rows_resolving_to_one_igdb_game_are_both_shared_release():
    shared = rec(1020, "Grand Theft Auto V", platforms=(PC, PS4, PS5))
    decisions = decide([271590, 3240220], {271590: (shared,), 3240220: (shared,)})
    assert [d.resolution for d in decisions.values()] == ["shared_release", "shared_release"]
    assert all(d.labels == () for d in decisions.values())


def test_a_checked_row_outside_the_batch_makes_a_lone_due_row_shared():
    shared = rec(1020, "Grand Theft Auto V", platforms=(PC, PS4))
    assert decide([3240220], {3240220: (shared,)}, known={271590: 1020})[3240220].resolution == (
        "shared_release"
    )
    # A different group, or the row itself, is not a second row.
    assert decide([3240220], {3240220: (shared,)}, known={271590: 7})[3240220].resolution == (
        "flagged"
    )
    assert decide([3240220], {3240220: (shared,)}, known={3240220: 1020})[3240220].resolution == (
        "flagged"
    )


def test_two_editions_of_one_parent_share_a_release_but_a_remaster_is_its_own_game():
    goty = rec(80, "X GOTY", platforms=(PC,), version_parent=77)
    deluxe = rec(81, "X Deluxe", platforms=(PC,), version_parent=77)
    parent = rec(77, "X", platforms=(PC, PS4))
    shared = decide([1, 2], {1: (goty,), 2: (deluxe,)}, {77: parent})
    assert [d.resolution for d in shared.values()] == ["shared_release", "shared_release"]
    original = rec(10, "Y", platforms=(PS4,))
    remaster = rec(11, "Y Remastered", platforms=(PC, PS5), game_type=9)
    apart = decide([3, 4], {3: (original,), 4: (remaster,)})
    assert [(d.resolution, d.labels) for d in apart.values()] == [
        ("flagged", ("PS4",)),
        ("flagged", ("PS5",)),
    ]


def test_game_owned_by_a_native_row_is_native_owned():
    decision = decide([620], {620: (rec(1234, platforms=(PS4,)),)}, native={1234})[620]
    assert decision.resolution == "native_owned" and decision.labels == ()
    # The group (an edition's parent) is checked too.
    edition = rec(80, platforms=(PC,), version_parent=1234)
    assert decide([620], {620: (edition,)}, native={1234})[620].resolution == "native_owned"


def test_playstation_platform_flags_the_row_with_labels():
    decision = decide([620], {620: (rec(5, platforms=(PC, PS4)),)})[620]
    assert (decision.resolution, decision.labels) == ("flagged", ("PS4",))
    assert decision.record is not None and decision.record.game_id == 5
    both = decide([620], {620: (rec(5, platforms=(PS5, PC, PS4)),)})[620]
    assert both.labels == ("PS4", "PS5")


def test_pc_only_is_not_on_playstation():
    decision = decide([620], {620: (rec(5, platforms=(PC,)),)})[620]
    assert decision.resolution == "not_on_playstation" and decision.labels == ()


def test_edition_uses_its_parents_platforms_and_cites_the_parent():
    goty = rec(80, "X GOTY", platforms=(PC,), version_parent=77)
    parent = rec(77, "X", platforms=(PC, PS4, PS5))
    decision = decide([620], {620: (goty,)}, {77: parent})[620]
    assert (decision.resolution, decision.labels) == ("flagged", ("PS4", "PS5"))
    assert decision.parent is not None and decision.parent.game_id == 77
    assert decision.record is not None and decision.record.game_id == 80


def test_edition_whose_parent_is_unknown_uses_only_its_own_platforms():
    goty = rec(80, platforms=(PC,), version_parent=77)
    decision = decide([620], {620: (goty,)}, {})[620]
    assert decision.resolution == "not_on_playstation" and decision.parent is None


def test_existing_different_igdb_id_is_ambiguous_and_never_overwritten():
    claim = {620: (rec(5, platforms=(PC, PS4)),)}
    assert decide([620], claim, existing={620: 999})[620].resolution == "ambiguous"
    # Whatever the platforms say: a row whose own canonical id disagrees is not trusted.
    pc_only = {620: (rec(5, platforms=(PC,)),)}
    assert decide([620], pc_only, existing={620: 999})[620].resolution == "ambiguous"
    # The same id, the edition's parent, or none at all is consistent.
    assert decide([620], claim, existing={620: 5})[620].resolution == "flagged"
    assert decide([620], claim, existing={620: None})[620].resolution == "flagged"
    goty = {620: (rec(80, platforms=(PC,), version_parent=77),)}
    parent = {77: rec(77, platforms=(PS4,))}
    assert decide([620], goty, parent, existing={620: 77})[620].resolution == "flagged"


# ---------------------------------------------------------------------------
# The pass against SQL
# ---------------------------------------------------------------------------


async def seed(factory, rows, *, platforms=None, igdb=None, checked=None):
    """rows: {app_id: name}. platforms/igdb: {app_id: value}. checked: {app_id: (resolution,
    datetime)} adds a provenance row."""
    async with factory.begin() as session:
        for app_id, name in rows.items():
            session.add(
                CatalogGame(
                    app_id=app_id,
                    name=name,
                    tags={"Action": 1},
                    metadata_status="ready",
                    platforms=(platforms or {}).get(app_id, []),
                    igdb_game_id=(igdb or {}).get(app_id),
                )
            )
        await session.flush()
        for app_id, (resolution, when) in (checked or {}).items():
            session.add(
                CatalogIgdbPlatform(
                    app_id=app_id, origin="steam_flag", resolution=resolution, checked_at=when
                )
            )


async def run(factory, client, *, now=NOW, refresh=False, limit=None):
    async with factory.begin() as session:
        return await run_flag_pass(session, client, now=now, refresh=refresh, limit=limit)


async def load(factory, app_id):
    async with factory() as session:
        return (
            await session.get(CatalogGame, app_id),
            await session.get(CatalogIgdbPlatform, app_id),
        )


async def test_flagged_row_gets_labels_identity_and_provenance(db_factory):
    await seed(db_factory, {620: "Portal 2"})
    client = FakeIGDB(claims={620: (rec(5, "Portal 2", platforms=(PC, PS4)),)})

    result = await run(db_factory, client)

    game, prov = await load(db_factory, 620)
    assert game.platforms == ["PC", "PS4"] and game.igdb_game_id == 5
    assert game.store_links == [] and game.playstation_catalog_id is None
    assert prov.origin == "steam_flag" and prov.resolution == "flagged"
    assert prov.added_platforms == ["PC", "PS4"] and prov.igdb_platforms == [6, 48]
    assert prov.igdb_game_id == 5 and prov.igdb_url == "https://www.igdb.com/games/game-5"
    assert prov.igdb_game_type == 0 and prov.checked_at == NOW
    assert prov.playstation_store_url is None and prov.withdrawn_reason is None
    assert result.counts == {"flagged": 1} and result.examples == {"flagged": ["Portal 2"]}
    assert result.changed == 1


async def test_registry_owned_row_is_recorded_without_asking_igdb(db_factory):
    registry_name = PLAYSTATION_CATALOG[0].name
    await seed(db_factory, {620: registry_name, 730: "Counter-Strike 2"})
    client = FakeIGDB(claims={730: (rec(5, platforms=(PC,)),)})

    result = await run(db_factory, client)

    assert client.lookups == [[730]]
    game, prov = await load(db_factory, 620)
    assert prov.resolution == "registry_owned" and game.platforms == []
    assert result.counts == {"registry_owned": 1, "not_on_playstation": 1}


async def test_registry_title_keys_cover_names_aliases_and_steam_names():
    keys = registry_title_keys()
    entry = next(e for e in PLAYSTATION_CATALOG if e.aliases and e.steam_names)
    assert title_key(entry.name) in keys
    assert all(title_key(a) in keys for a in entry.aliases)
    assert all(title_key(s) in keys for s in entry.steam_names)
    assert "" not in keys


async def test_a_later_run_that_drops_ps4_removes_only_the_label_it_added(db_factory):
    await seed(db_factory, {620: "Portal 2"})
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC, PS4, PS5)),)}))
    assert (await load(db_factory, 620))[0].platforms == ["PC", "PS4", "PS5"]

    later = NOW + REASK_AFTER + timedelta(days=1)
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC, PS5)),)}), now=later)
    game, prov = await load(db_factory, 620)
    assert game.platforms == ["PC", "PS5"] and prov.added_platforms == ["PC", "PS5"]

    later += REASK_AFTER + timedelta(days=1)
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC,)),)}), now=later)
    game, prov = await load(db_factory, 620)
    assert game.platforms == []  # the row started empty; the PC label was ours too
    assert prov.resolution == "not_on_playstation" and prov.added_platforms == []


async def test_a_label_the_row_already_had_is_never_claimed_or_removed(db_factory):
    await seed(db_factory, {620: "Portal 2"}, platforms={620: ["PC", "PS4"]})
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC, PS4)),)}))
    assert (await load(db_factory, 620))[1].added_platforms == []
    later = NOW + REASK_AFTER + timedelta(days=1)
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC,)),)}), now=later)
    assert (await load(db_factory, 620))[0].platforms == ["PC", "PS4"]


async def test_existing_different_igdb_id_is_kept_and_the_row_is_not_flagged(db_factory):
    await seed(db_factory, {620: "Portal 2"}, igdb={620: 999})
    client = FakeIGDB(claims={620: (rec(5, platforms=(PC, PS4)),)})

    result = await run(db_factory, client)

    game, prov = await load(db_factory, 620)
    assert game.igdb_game_id == 999 and game.platforms == []
    assert prov.resolution == "ambiguous" and prov.igdb_game_id == 5
    assert result.changed == 0


async def test_provenance_ages_are_respected_and_refresh_forces(db_factory):
    fresh = NOW - timedelta(days=10)
    stale = NOW - timedelta(days=31)
    await seed(
        db_factory,
        {1: "Fresh", 2: "Stale", 3: "Never"},
        checked={1: ("no_match", fresh), 2: ("no_match", stale)},
    )
    client = FakeIGDB()
    await run(db_factory, client)
    assert client.lookups == [[2, 3]]

    forced = FakeIGDB()
    await run(db_factory, forced, refresh=True)
    assert forced.lookups == [[1, 2, 3]]


async def test_native_owned_rows_are_due_on_every_run(db_factory):
    await seed(db_factory, {620: "Portal 2"}, checked={620: ("native_owned", NOW)})
    client = FakeIGDB(claims={620: (rec(5, platforms=(PC, PS4)),)})
    await run(db_factory, client)
    assert client.lookups == [[620]]
    assert (await load(db_factory, 620))[1].resolution == "flagged"


async def test_limit_caps_the_rows_asked_but_not_registry_owned_records(db_factory):
    await seed(db_factory, {1: "A", 2: "B", 3: "C", 4: PLAYSTATION_CATALOG[0].name})
    client = FakeIGDB()
    result = await run(db_factory, client, limit=2)
    assert client.lookups == [[1, 2]]
    assert result.counts == {"no_match": 2, "registry_owned": 1}


async def test_rows_with_a_registry_identity_or_a_native_key_are_not_candidates(db_factory):
    await seed(db_factory, {-5: "Native", 620: "Portal 2"})
    async with db_factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=730, name="Merged", playstation_catalog_id="playstation:merged", tags={}
            )
        )
    client = FakeIGDB()
    await run(db_factory, client)
    assert client.lookups == [[620]]


async def test_editions_are_flagged_from_their_parents_and_the_parent_is_cited(db_factory):
    await seed(db_factory, {620: "X GOTY"})
    goty = rec(80, "X GOTY", platforms=(PC,), version_parent=77)
    client = FakeIGDB(claims={620: (goty,)}, games=[rec(77, "X", platforms=(PC, PS4, PS5))])
    await run(db_factory, client)
    game, prov = await load(db_factory, 620)
    assert game.platforms == ["PC", "PS4", "PS5"] and game.igdb_game_id == 80
    assert prov.igdb_game_id == 80 and prov.igdb_parent_game_id == 77
    assert prov.igdb_platforms == [6, 48, 167] and client.id_lookups == [[77]]


async def test_a_game_a_registry_native_row_carries_is_native_owned_and_unflagged(db_factory):
    # A reviewed-registry native row. An IGDB-native row (`playstation:igdb-<id>`) is not an
    # owner: a Steam row resolving to its game proves it is on Steam and withdraws it
    # (test_playstation_igdb_duplicates.py).
    await seed(db_factory, {620: "Portal 2"})
    async with db_factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=-9,
                name="Native Five",
                tags={},
                igdb_game_id=5,
                playstation_catalog_id="playstation:native-five",
                platforms=["PS4"],
                metadata_status="ready",
            )
        )
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC, PS4)),)}))
    game, prov = await load(db_factory, 620)
    assert prov.resolution == "native_owned" and game.platforms == []


async def test_a_withdrawn_native_row_no_longer_owns_its_game(db_factory):
    await seed(db_factory, {620: "Portal 2"})
    async with db_factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=-9,
                name="Native Five",
                tags={},
                igdb_game_id=5,
                platforms=[],
                metadata_status="withdrawn",
            )
        )
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC, PS4)),)}))
    assert (await load(db_factory, 620))[1].resolution == "flagged"


async def test_a_checked_row_outside_the_batch_is_unflagged_when_a_new_edition_arrives(db_factory):
    await seed(db_factory, {271590: "GTA V Legacy"})
    shared = rec(1020, "Grand Theft Auto V", platforms=(PC, PS4))
    await run(db_factory, FakeIGDB(claims={271590: (shared,)}))

    await seed(db_factory, {3240220: "GTA V Enhanced"})
    client = FakeIGDB(claims={3240220: (shared,)})
    await run(db_factory, client, now=NOW + timedelta(days=2))

    assert client.lookups == [[3240220]]  # the first row was not asked again
    first_game, first = await load(db_factory, 271590)
    assert first.resolution == "shared_release" and first.added_platforms == []
    assert first_game.platforms == []
    assert first.checked_at == NOW  # its re-ask clock is untouched
    second_game, second = await load(db_factory, 3240220)
    assert second.resolution == "shared_release" and second_game.platforms == []


async def test_provenance_rows_are_one_per_checked_row(db_factory):
    await seed(db_factory, {1: "A", 2: "B"})
    await run(db_factory, FakeIGDB(claims={1: (rec(5, platforms=(PS4,)),)}))
    async with db_factory() as session:
        rows = (await session.scalars(select(CatalogIgdbPlatform).order_by("app_id"))).all()
    assert [(r.app_id, r.resolution) for r in rows] == [(1, "flagged"), (2, "no_match")]


# ---------------------------------------------------------------------------
# Review fixes: registry-owned games, the PC label, bulk writes
# ---------------------------------------------------------------------------


def test_a_game_the_registry_covers_is_native_owned_through_its_parent_or_its_own_name():
    registry = frozenset({"horizonforbiddenwest"})
    edition = rec(
        900, "Horizon Forbidden West: Complete Edition", platforms=(PC,), version_parent=700
    )
    parent = rec(700, "Horizon Forbidden West", platforms=(PC, PS4, PS5))
    decision = decide([620], {620: (edition,)}, {700: parent}, registry=registry)[620]
    assert decision.resolution == "native_owned" and decision.labels == ()
    # Without the registry key the same Steam row would be flagged (the bug).
    assert decide([620], {620: (edition,)}, {700: parent})[620].resolution == "flagged"
    # The claimed record's own name counts too (a Steam row named differently from IGDB).
    plain = rec(5, "Horizon Forbidden West", platforms=(PC, PS5))
    assert decide([620], {620: (plain,)}, registry=registry)[620].resolution == "native_owned"
    # An alternative name of the parent counts.
    aliased = rec(700, "Zero Dawn Two", alt=["Horizon Forbidden West"], platforms=(PC, PS4))
    assert decide([620], {620: (edition,)}, {700: aliased}, registry=registry)[620].resolution == (
        "native_owned"
    )


def test_registry_ownership_does_not_hide_a_shared_release_or_other_games():
    registry = frozenset({"horizonforbiddenwest"})
    other = rec(5, "Portal 2", platforms=(PC, PS4))
    assert decide([620], {620: (other,)}, registry=registry)[620].resolution == "flagged"


async def test_a_steam_edition_of_a_registry_game_is_native_owned_not_flagged(db_factory):
    await seed(db_factory, {2420110: "Horizon Forbidden West Complete Edition"})
    edition = rec(
        900, "Horizon Forbidden West: Complete Edition", platforms=(PC,), version_parent=700
    )
    parent = rec(700, "Horizon Forbidden West", platforms=(PC, PS4, PS5))
    client = FakeIGDB(claims={2420110: (edition,)}, games=[parent])

    result = await run(db_factory, client)

    game, prov = await load(db_factory, 2420110)
    assert prov.resolution == "native_owned" and game.platforms == [] and game.igdb_game_id is None
    assert prov.igdb_parent_game_id == 700 and prov.added_platforms == []
    assert result.counts == {"native_owned": 1} and result.changed == 0


async def test_a_previously_flagged_edition_of_a_registry_game_loses_its_label(db_factory):
    await seed(db_factory, {2420110: "Horizon Forbidden West Complete Edition"})
    # An earlier code version flagged it; the registry guard must take the label back.
    async with db_factory.begin() as session:
        row = await session.get(CatalogGame, 2420110)
        row.platforms = ["PC", "PS4", "PS5"]
        session.add(
            CatalogIgdbPlatform(
                app_id=2420110,
                origin="steam_flag",
                resolution="flagged",
                added_platforms=["PC", "PS4", "PS5"],
                checked_at=NOW - timedelta(days=40),
            )
        )
    edition = rec(
        900, "Horizon Forbidden West: Complete Edition", platforms=(PC,), version_parent=700
    )
    parent = rec(700, "Horizon Forbidden West", platforms=(PC, PS4, PS5))
    await run(db_factory, FakeIGDB(claims={2420110: (edition,)}, games=[parent]))
    game, prov = await load(db_factory, 2420110)
    assert game.platforms == [] and prov.resolution == "native_owned"


@pytest.mark.parametrize("start", [[], ["PC"], ["PS4"], ["PC", "PS5"], ["Other", "PC"]])
async def test_flag_then_unflag_restores_the_original_list_exactly(db_factory, start):
    await seed(db_factory, {620: "Portal 2"}, platforms={620: start})
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC, PS4)),)}))
    flagged = (await load(db_factory, 620))[0].platforms
    assert "PS4" in flagged and "PC" in flagged

    later = NOW + REASK_AFTER + timedelta(days=1)
    await run(db_factory, FakeIGDB(claims={620: (rec(5, platforms=(PC,)),)}), now=later)

    game, prov = await load(db_factory, 620)
    assert game.platforms == start
    assert prov.added_platforms == []


async def test_the_pc_label_is_recorded_only_when_the_command_added_it(db_factory):
    await seed(db_factory, {620: "Portal 2", 730: "Counter Strike"}, platforms={730: ["PC"]})
    claims = {
        620: (rec(5, platforms=(PC, PS4)),),
        730: (rec(6, platforms=(PC, PS4)),),
    }
    await run(db_factory, FakeIGDB(claims=claims))
    assert (await load(db_factory, 620))[1].added_platforms == ["PC", "PS4"]
    assert (await load(db_factory, 730))[1].added_platforms == ["PS4"]


async def test_changed_rows_are_written_with_bulk_updates_not_row_locks(db_factory):
    from sqlalchemy import event

    await seed(db_factory, {i: f"Game {i}" for i in range(1, 6)})
    # Rows carry a vector and a hash; a platform write must not touch either.
    async with db_factory.begin() as session:
        for app_id in range(1, 6):
            row = await session.get(CatalogGame, app_id)
            row.embedding = [0.5] + [0.0] * 383
            row.canonical_input_hash = f"hash-{app_id}"
            row.embedding_input_hash = f"hash-{app_id}"
            row.embedding_encoder_version = "v"
    before = {}
    async with db_factory() as session:
        for g in await session.scalars(select(CatalogGame)):
            before[g.app_id] = (g.updated_at, g.canonical_input_hash, list(g.embedding))
    statements: list[str] = []
    engine = db_factory.kw["bind"].sync_engine

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        claims = {i: (rec(100 + i, platforms=(PC, PS4)),) for i in range(1, 6)}
        result = await run(db_factory, FakeIGDB(claims=claims))
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert result.changed == 5
    updates = [s for s in statements if s.lstrip().upper().startswith("UPDATE CATALOG_GAMES")]
    assert len(updates) == 1  # one batched statement for five changed rows
    assert not [s for s in statements if "FOR UPDATE" in s.upper() and "catalog_games" in s]
    async with db_factory() as session:
        for g in await session.scalars(select(CatalogGame)):
            stamp, digest, vector = before[g.app_id]
            assert g.platforms == ["PC", "PS4"] and g.igdb_game_id == 100 + g.app_id
            assert g.updated_at != stamp  # written by the run
            assert g.canonical_input_hash == digest == g.embedding_input_hash
            assert list(g.embedding) == vector and g.embedding_encoder_version == "v"
