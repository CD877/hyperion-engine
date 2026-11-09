"""Xbox title history joins conservatively and merges into one cross-platform history."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from hyperion.decision.facets import extract_facets
from hyperion.models.xbox import XboxEvidence
from hyperion.profile.connected import ConnectedGame, ConnectedHistory
from hyperion.profile.console_metadata import ConsoleTitleRecord
from hyperion.profile.xbox_history import merge_history, project_xbox, xbox_title_key

NOW = datetime(2026, 10, 20, tzinfo=UTC)
CATALOG = (
    (1245620, "ELDEN RING"),
    (1062090, "The Outer Worlds"),
    (976730, "Halo: The Master Chief Collection"),
    (10, "Duplicate Name"),
    (11, "Duplicate Name"),
    (-5, "Gears 5"),  # A PlayStation-native row is another release, never Xbox play.
    (211420, "DARK SOULS: Prepare To Die Edition"),
    (271590, "Grand Theft Auto V"),  # Two catalog rows share the exact name, as the live
    (3240220, "Grand Theft Auto V"),  # Legacy/Enhanced pair does by key.
)


def title(key, name, *, kind="Game", last=None, connection=None):
    return XboxEvidence(
        kind="title",
        source_key=key,
        connection_id=connection,
        observed_at=NOW,
        data={"name": name, "title_type": kind, "last_unlock": last},
    )


def stat(key, minutes, *, connection=None):
    return XboxEvidence(
        kind="stat",
        source_key=key,
        connection_id=connection,
        observed_at=NOW,
        data={"minutes_played": minutes},
    )


def test_the_same_title_on_two_identities_counts_once_with_summed_minutes_and_latest_unlock():
    # Two Xbox accounts of one person played the same game: one history entry, both plays.
    first, second = uuid4(), uuid4()
    projected = project_xbox(
        [
            title("1", "ELDEN RING", last=(NOW - timedelta(days=30)).isoformat(), connection=first),
            title("1", "ELDEN RING", last=(NOW - timedelta(days=2)).isoformat(), connection=second),
            title("9", "Hexic HD", connection=first),
            title("9", "Hexic HD", connection=second),
        ],
        [stat("1", 600, connection=first), stat("1", 100, connection=second)],
        CATALOG,
    )
    joined = {g.app_id: g for g in projected.games}
    assert set(joined) == {1245620}
    assert joined[1245620].playtime_minutes == 700
    assert joined[1245620].last_played_at == NOW - timedelta(days=2)
    assert len(joined[1245620].play_observations) == 2
    assert [s.name for s in projected.native_games] == ["Hexic HD"]
    assert projected.title_records == 2 and projected.matched_records == 1


def unlock(title_id, achievement_id, when):
    return XboxEvidence(
        kind="achievement",
        source_key=f"{title_id}:{achievement_id}",
        observed_at=NOW,
        data={"title_id": title_id, "unlocked": True, "time_unlocked": when.isoformat()},
    )


def test_titles_without_a_last_unlock_take_it_from_their_unlocked_achievements():
    # Xbox 360 history lists no per-title unlock time; the achievements themselves carry it.
    projected = project_xbox(
        [
            title("360", "ELDEN RING"),
            title("77", "Hexic HD"),
            title("2", "The Outer Worlds", last=(NOW - timedelta(days=1)).isoformat()),
        ],
        [],
        CATALOG,
        unlocks=[
            unlock("360", "1", NOW - timedelta(days=4000)),
            unlock("360", "2", NOW - timedelta(days=3650)),
            unlock("77", "5", NOW - timedelta(days=5000)),
            unlock("2", "9", NOW - timedelta(days=900)),
        ],
    )
    joined = {g.app_id: g for g in projected.games}
    assert joined[1245620].last_played_at == NOW - timedelta(days=3650)
    assert joined[1245620].play_observations == ((NOW, NOW - timedelta(days=3650)),)
    assert projected.native_games[0].last_played_at == NOW - timedelta(days=5000)
    # A title that reports its own last unlock keeps it; achievements never override it.
    assert joined[1062090].last_played_at == NOW - timedelta(days=1)


def test_store_suffixes_are_removed_before_an_exact_title_match():
    assert xbox_title_key("The Outer Worlds Windows 10") == xbox_title_key("The Outer Worlds")
    assert xbox_title_key("Gears of War: Ultimate Edition for Windows 10") == xbox_title_key(
        "Gears of War: Ultimate Edition"
    )
    assert xbox_title_key("Halo Wars 2") != xbox_title_key("Halo Wars")


def test_exact_unique_titles_join_with_minutes_and_last_unlock():
    last = (NOW - timedelta(days=3)).isoformat()
    projected = project_xbox(
        [title("1", "ELDEN RING", last=last), title("2", "The Outer Worlds Windows 10")],
        [stat("1", 17009)],
        CATALOG,
    )
    joined = {g.app_id: g for g in projected.games}
    assert set(joined) == {1245620, 1062090}
    assert joined[1245620].playtime_minutes == 17009
    assert joined[1245620].last_played_at == NOW - timedelta(days=3)
    assert joined[1245620].source_keys == ("xbox:1",)
    # Missing MinutesPlayed is unknown play time, recorded as zero minutes, not a claim.
    assert joined[1062090].playtime_minutes == 0
    assert projected.matched_records == 2 and projected.title_records == 2


def test_apps_are_ignored_and_unmatched_or_ambiguous_titles_stay_native():
    projected = project_xbox(
        [
            title("1", "Netflix", kind="App"),
            title("2", "Gears 5"),
            title("3", "Duplicate Name"),
            title("4", "Destiny", kind="DGame"),
        ],
        [stat("4", 526)],
        CATALOG,
    )
    assert projected.games == ()
    assert [s.name for s in projected.native_games] == ["Gears 5", "Duplicate Name", "Destiny"]
    assert all(s.platform == "xbox" for s in projected.native_games)
    assert projected.native_games[2].playtime_minutes == 526
    # An ambiguous exact title must not let discovery claim either game is unplayed.
    assert projected.uncertain_app_ids == frozenset({10, 11})
    assert projected.title_records == 3


def test_merge_sums_cross_platform_minutes_and_splits_membership():
    psn = ConnectedHistory(
        games=(
            ConnectedGame(1245620, 600, NOW - timedelta(days=9), NOW, ("game:ps5-elden",)),
            ConnectedGame(7, 60, None, NOW, ("game:ps5-other",)),
        ),
        uncertain_app_ids=frozenset({976730}),
    )
    xbox = project_xbox(
        [
            title("1", "ELDEN RING", last=(NOW - timedelta(days=1)).isoformat()),
            title("2", "Halo: The Master Chief Collection"),
        ],
        [stat("1", 1000), stat("2", 5713)],
        CATALOG,
    )
    merged = merge_history(psn, xbox)
    games = {g.app_id: g for g in merged.games}
    assert games[1245620].playtime_minutes == 1600
    assert games[1245620].last_played_at == NOW - timedelta(days=1)
    assert games[1245620].source_keys == ("game:ps5-elden", "xbox:1")
    assert merged.playstation_app_ids == frozenset({1245620, 7})
    assert merged.xbox_app_ids == frozenset({1245620, 976730})
    # A title now positively joined from Xbox is no longer uncertain membership.
    assert 976730 not in merged.uncertain_app_ids
    assert merge_history(psn, project_xbox([], [], CATALOG)) is psn


def record(key, *, resolution="matched", name=None, steam=(), tags=("RPG", "Fantasy")):
    return ConsoleTitleRecord(
        "xbox",
        xbox_title_key(key),
        resolution,
        igdb_name=name or key,
        igdb_url="https://www.igdb.com/games/x",
        igdb_game_id=1,
        steam_app_ids=tuple(steam),
        tags=tags,
    )


def metadata(*records):
    return {(r.platform_family, r.title_key): r for r in records}


def test_record_with_one_catalog_steam_release_joins_that_row():
    projected = project_xbox(
        [title("1", "DARK SOULS")],
        [stat("1", 90)],
        CATALOG,
        console_metadata=metadata(record("DARK SOULS", steam=(211420, 570940))),
    )
    assert [g.app_id for g in projected.games] == [211420]
    assert projected.matched_by_igdb == 1 and projected.native_games == ()
    assert projected.matched_records == 0  # name joins only
    game = projected.games[0]
    assert game.playtime_minutes == 90 and game.xbox_minutes == 90
    assert game.source_keys == ("xbox:1",)


def test_record_without_a_catalog_release_becomes_a_tagged_native_with_the_igdb_name():
    projected = project_xbox(
        [title("2", "Halo 3")],
        [],
        CATALOG,
        console_metadata=metadata(
            record("Halo 3", name="Halo 3", tags=("Shooter", "Sci-fi", "First-Person"))
        ),
    )
    native = projected.native_games[0]
    assert native.name == "Halo 3" and native.tags == ("Shooter", "Sci-fi", "First-Person")
    assert native.source_id == "xbox:" + xbox_title_key("Halo 3")
    assert native.metadata_source_urls == ("https://www.igdb.com/games/x",)
    assert projected.tagged_native == 1 and projected.matched_by_igdb == 0


def test_a_tagged_native_takes_the_igdb_name_but_keeps_the_provider_identity():
    projected = project_xbox(
        [title("7", "TC's GRAW")],
        [],
        CATALOG,
        console_metadata=metadata(
            record(
                "TC's GRAW",
                name="Tom Clancy's Ghost Recon Advanced Warfighter",
                resolution="aliased",
            )
        ),
    )
    native = projected.native_games[0]
    assert native.name == "Tom Clancy's Ghost Recon Advanced Warfighter"
    assert native.source_id == "xbox:" + xbox_title_key("TC's GRAW")
    assert native.source_keys == ("xbox:7",)


def test_native_facets_come_from_the_existing_rules_over_the_cited_tags():
    projected = project_xbox(
        [title("8", "SuperStreetFighter2THD")],
        [],
        CATALOG,
        console_metadata=metadata(
            record(
                "SuperStreetFighter2THD",
                name="Super Street Fighter II Turbo HD Remix",
                tags=("Fighting", "Arcade"),
            )
        ),
    )
    native = projected.native_games[0]
    assert "traditional_2d_fighter" in native.facets
    assert native.facets == tuple(extract_facets(dict.fromkeys(native.tags, 1), native.name))


def test_several_catalog_releases_never_join_and_name_hits_stay_uncertain():
    projected = project_xbox(
        [title("3", "Grand Theft Auto V")],
        [],
        CATALOG,
        console_metadata=metadata(record("Grand Theft Auto V", steam=(271590, 3240220))),
    )
    assert projected.games == ()
    assert projected.uncertain_app_ids == frozenset({271590, 3240220})
    assert projected.native_games[0].tags == ("RPG", "Fantasy")


def test_single_catalog_release_among_name_hits_joins_it_and_clears_the_other():
    projected = project_xbox(
        [title("4", "Duplicate Name")],
        [],
        CATALOG,
        console_metadata=metadata(record("Duplicate Name", steam=(10,))),
    )
    assert [g.app_id for g in projected.games] == [10]
    assert projected.uncertain_app_ids == frozenset() and projected.matched_by_igdb == 1


def test_negative_catalog_ids_and_unidentified_records_change_nothing():
    projected = project_xbox(
        [title("5", "Gears 5"), title("6", "Hexic HD")],
        [],
        CATALOG,
        console_metadata=metadata(
            record("Gears 5", steam=(-5,)),
            record("Hexic HD", resolution="no_match", tags=()),
        ),
    )
    # The PlayStation-native row is never a Steam release; the matched record is a tagged
    # native, and a no_match record leaves the title exactly as it was.
    assert projected.games == ()
    assert [n.tags for n in projected.native_games] == [("RPG", "Fantasy"), ()]
    assert projected.native_games[1].name == "Hexic HD"
    assert projected.native_games[1].metadata_source_urls == ()


def test_an_exact_name_join_outranks_the_record():
    projected = project_xbox(
        [title("9", "ELDEN RING")],
        [],
        CATALOG,
        console_metadata=metadata(record("ELDEN RING", steam=(211420,))),
    )
    assert [g.app_id for g in projected.games] == [1245620]
    assert projected.matched_records == 1 and projected.matched_by_igdb == 0


def test_a_title_on_two_identities_uses_one_record_and_sums_minutes():
    one, two = uuid4(), uuid4()
    projected = project_xbox(
        [title("360", "DARK SOULS", connection=one), title("360", "DARK SOULS", connection=two)],
        [stat("360", 30, connection=one), stat("360", 60, connection=two)],
        CATALOG,
        console_metadata=metadata(record("DARK SOULS", steam=(211420,))),
    )
    assert [(g.app_id, g.playtime_minutes) for g in projected.games] == [(211420, 90)]
    assert projected.matched_by_igdb == 1


def test_an_empty_record_map_leaves_every_title_as_before():
    plain = project_xbox([title("2", "Halo 3")], [], CATALOG)
    empty = project_xbox([title("2", "Halo 3")], [], CATALOG, console_metadata={})
    assert plain == empty
    assert plain.native_games[0].tags == () and plain.tagged_native == 0


def test_merge_history_carries_the_console_counts():
    merged = merge_history(
        ConnectedHistory(),
        project_xbox(
            [title("2", "Halo 3"), title("6", "Hexic HD"), title("1", "ELDEN RING")],
            [],
            CATALOG,
            console_metadata=metadata(record("Halo 3")),
        ),
    )
    assert (
        merged.xbox_matched_by_name,
        merged.xbox_matched_by_igdb,
        merged.xbox_tagged_native,
        merged.xbox_untagged_native,
    ) == (1, 0, 1, 1)


def test_merge_with_an_igdb_join_counts_it_and_sums_with_psn_minutes():
    psn = ConnectedHistory(games=(ConnectedGame(211420, 600, None, NOW, ("game:ps3-ds",)),))
    xbox = project_xbox(
        [title("1", "DARK SOULS")],
        [stat("1", 90)],
        CATALOG,
        console_metadata=metadata(record("DARK SOULS", steam=(211420,))),
    )
    merged = merge_history(psn, xbox)
    assert merged.games[0].playtime_minutes == 690 and merged.xbox_matched_by_igdb == 1
    assert merged.xbox_app_ids == frozenset({211420})


def test_a_record_naming_a_different_row_joins_it_and_leaves_same_named_rows_uncertain():
    catalog = ((10, "Prey"), (11, "Prey"), (3970, "Prey (2006)"))
    projected = project_xbox(
        [title("12", "Prey")],
        [stat("12", 45)],
        catalog,
        console_metadata=metadata(record("Prey", steam=(3970,))),
    )
    assert [g.app_id for g in projected.games] == [3970] and projected.matched_by_igdb == 1
    # The two same-named rows were uncertain before the record existed; the record names a
    # third row, so nothing says which of them was played and they must stay uncertain.
    assert projected.uncertain_app_ids == frozenset({10, 11})
    merged = merge_history(ConnectedHistory(), projected)
    assert merged.uncertain_app_ids == frozenset({10, 11})
    assert merged.app_ids == frozenset({3970})


# --- PlayStation-native rows an Xbox title's IGDB game is published as ---------------------


def igdb_game_record(name, game_id, *, steam=(), resolution="matched"):
    return ConsoleTitleRecord(
        "xbox",
        xbox_title_key(name),
        resolution,
        igdb_name=name,
        igdb_url="https://www.igdb.com/games/x",
        igdb_game_id=game_id,
        steam_app_ids=tuple(steam),
        tags=("RPG", "Fantasy"),
    )


def test_xbox_play_of_a_ps_native_game_only_keeps_that_row_out_of_discovery():
    projected = project_xbox(
        [title("1", "Stardust Odyssey")],
        [stat("1", 90)],
        CATALOG,
        console_metadata=metadata(igdb_game_record("Stardust Odyssey", 1234)),
        native_igdb={1234: (-900,)},
    )
    # Never Xbox play: no join, no minutes, no library; only the uncertain mark.
    assert projected.games == ()
    assert projected.uncertain_app_ids == frozenset({-900})
    assert [n.name for n in projected.native_games] == ["Stardust Odyssey"]
    merged = merge_history(ConnectedHistory(), projected)
    assert -900 in merged.uncertain_app_ids
    assert -900 not in merged.xbox_app_ids and -900 not in merged.app_ids
    assert merged.playstation_app_ids == frozenset()


def test_every_native_row_the_game_carries_is_marked():
    projected = project_xbox(
        [title("1", "Stardust Odyssey")],
        [],
        CATALOG,
        console_metadata=metadata(igdb_game_record("Stardust Odyssey", 1234)),
        native_igdb={1234: (-900, -901)},
    )
    assert projected.uncertain_app_ids == frozenset({-900, -901})


def test_a_steam_join_or_a_name_join_leaves_native_rows_unmarked():
    cited = project_xbox(
        [title("1", "DARK SOULS")],
        [],
        CATALOG,
        console_metadata=metadata(igdb_game_record("DARK SOULS", 1234, steam=(211420,))),
        native_igdb={1234: (-900,)},
    )
    assert [g.app_id for g in cited.games] == [211420]
    assert cited.uncertain_app_ids == frozenset()
    named = project_xbox(
        [title("1", "ELDEN RING")],
        [],
        CATALOG,
        console_metadata=metadata(igdb_game_record("ELDEN RING", 1234)),
        native_igdb={1234: (-900,)},
    )
    assert [g.app_id for g in named.games] == [1245620]
    assert named.uncertain_app_ids == frozenset()


def test_without_an_identified_record_or_a_map_nothing_is_marked():
    title_rows = [title("1", "Stardust Odyssey")]
    for records in (
        {},
        metadata(igdb_game_record("Stardust Odyssey", 1234, resolution="no_match")),
        metadata(igdb_game_record("Stardust Odyssey", 1234, resolution="ambiguous")),
    ):
        projected = project_xbox(
            title_rows, [], CATALOG, console_metadata=records, native_igdb={1234: (-900,)}
        )
        assert projected.uncertain_app_ids == frozenset()
    with_record = metadata(igdb_game_record("Stardust Odyssey", 1234))
    assert (
        project_xbox(title_rows, [], CATALOG, console_metadata=with_record).uncertain_app_ids
        == frozenset()
    )
    assert (
        project_xbox(
            title_rows, [], CATALOG, console_metadata=with_record, native_igdb={999: (-900,)}
        ).uncertain_app_ids
        == frozenset()
    )
