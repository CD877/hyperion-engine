from datetime import UTC, datetime, timedelta

import pytest

from hyperion.models.psn import PsnEvidence

NOW = datetime(2026, 10, 19, tzinfo=UTC)


def row(key, name, **changes):
    return PsnEvidence(
        kind="game",
        source_key=key,
        observed_at=NOW,
        data={
            "name": name,
            "category": "ps5_native_game",
            "playtime_seconds": 600,
            "lastPlayedDateTime": (NOW - timedelta(days=1)).isoformat(),
            **changes,
        },
    )


def test_unique_normalization_and_aliases_never_fuzzy_match_sequels_or_remakes():
    from hyperion.profile.connected import project_history

    rows = [
        row("a", "TEKKEN™Ⅷ"),
        row("b", "Horizon Zero Dawn™"),
        row("c", "The Last of Us Remastered"),
        row("d", "Tekken 6"),
        row("e", "Same Name"),
        row("f", "動画"),
        row("g", "Media", category="ps5_native_media_app"),
    ]
    result = project_history(
        rows,
        [
            (1, "Tekken VIII"),
            (1151640, "Horizon Zero Dawn Complete Edition"),
            (3, "The Last of Us Part I"),
            (4, "Same Name"),
            (5, "Same Name"),
            (6, ""),
            (7, "Media"),
        ],
    )
    assert {g.app_id for g in result.games} == {1, 1151640}
    assert result.matched_records == 2
    assert result.game_records == 6
    assert result.excluded_records == 1


def test_duplicate_platform_records_use_max_time_and_never_invent_recent_minutes():
    from hyperion.profile.connected import project_history

    result = project_history(
        [
            row("a", "Game", playtime_seconds=600),
            row("b", "Game", playtime_seconds=1200),
            row("c", "Game", playtime_seconds=None),
        ],
        [(1, "Game")],
    )
    game = result.games[0]
    assert game.playtime_minutes == 20
    assert game.last_played_at == NOW - timedelta(days=1)
    assert game.source_keys == ("a", "b", "c")


def test_missing_negative_and_future_dates_do_not_create_positive_recency():
    from hyperion.profile.connected import project_history

    result = project_history(
        [row("a", "Game", playtime_seconds=-1, lastPlayedDateTime="broken")], [(1, "Game")]
    )
    assert result.games[0].playtime_minutes == 0
    assert result.games[0].last_played_at is None
    assert result.games[0].recent_weight(NOW) == 0
    future = project_history(
        [row("b", "Game", lastPlayedDateTime=(NOW + timedelta(days=1)).isoformat())], [(1, "Game")]
    )
    assert future.games[0].recent_weight(NOW) == 0


def test_recency_filters_each_feed_even_when_sony_playtime_is_missing():
    from hyperion.models.owned_game import OwnedGame
    from hyperion.profile.connected import current_recent_sources, project_history
    from hyperion.profile.contracts import ProfileSourceContribution

    sources = (ProfileSourceContribution(1, 2, (), (), "a", 2),)
    steam = [OwnedGame(app_id=1, playtime_2weeks=60, updated_at=NOW - timedelta(days=2))]
    psn = project_history(
        [row("a", "A", playtime_seconds=None, lastPlayedDateTime=None), row("b", "B")],
        [(1, "A"), (2, "B")],
    )
    assert current_recent_sources(sources, steam, psn, NOW)[0].recent_weight == 0


def test_cached_source_recency_expires_at_each_boundary():
    from hyperion.profile.connected import current_recent_sources, project_history
    from hyperion.profile.contracts import ProfileSourceContribution

    observed = row("a", "A")
    observed.observed_at = NOW - timedelta(hours=24) + timedelta(minutes=1)
    played = row(
        "b", "B", lastPlayedDateTime=(NOW - timedelta(days=14) + timedelta(minutes=1)).isoformat()
    )
    psn = project_history([observed, played, row("c", "C")], [(1, "A"), (2, "B"), (3, "C")])
    sources = tuple(ProfileSourceContribution(i, 2, (), (), str(i), 2) for i in (1, 2, 3))
    assert all(s.recent_weight > 0 for s in current_recent_sources(sources, [], psn, NOW))
    later = current_recent_sources(sources, [], psn, NOW + timedelta(minutes=2))
    assert [s.recent_weight > 0 for s in later] == [False, False, True]


def test_same_named_until_dawn_original_is_not_the_pc_rebuild():
    from hyperion.profile.connected import project_history

    original = project_history(
        [row("a", "Until Dawn™", category="ps4_game")], [(2172010, "Until Dawn™")]
    )
    rebuilt = project_history(
        [row("b", "Until Dawn™", category="ps5_native_game")], [(2172010, "Until Dawn™")]
    )
    assert not original.games
    assert rebuilt.app_ids == frozenset({2172010})


def test_console_titles_and_verified_unknown_categories_are_all_represented():
    from hyperion.profile.connected import project_history

    history = project_history(
        [
            row("blood-us", "Bloodborne", playtime_seconds=3600),
            row("blood-eu", "Bloodborne™", playtime_seconds=7200),
            row("unknown", "Dragon Age: Inquisition", category="unknown"),
            row("unknown-catalog", "Catalog-only game", category="unknown"),
            row("future", "Future console exclusive"),
            row("media", "Netflix", category="ps5_native_media_app"),
            row("unknown-app", "Unknown utility", category="unknown"),
        ],
        [(101, "Dragon Age: Inquisition"), (102, "Catalog-only game")],
    )
    assert history.game_records == 5
    assert history.matched_records == 2
    assert len(getattr(history, "native_games", ())) == 2
    bloodborne = next(g for g in history.native_games if g.name == "Bloodborne")
    assert bloodborne.playtime_minutes == 120
    assert bloodborne.source_keys == ("blood-eu", "blood-us")
    assert bloodborne.platform == "playstation"
    assert bloodborne.metadata_source_urls
    assert "Action RPG" in bloodborne.tags
    future = next(g for g in history.native_games if g.name == "Future console exclusive")
    assert future.tags == () and future.metadata_source_urls == ()
    assert history.excluded_records == 2


def test_original_until_dawn_keeps_its_native_identity_instead_of_pc_remake():
    from hyperion.profile.connected import project_history

    history = project_history(
        [row("original", "Until Dawn", category="ps4_game")], [(2172010, "Until Dawn")]
    )
    assert not history.games
    assert len(getattr(history, "native_games", ())) == 1
    assert history.native_games[0].name == "Until Dawn"


def test_trophy_only_sources_are_native_and_do_not_inflate_game_endpoint_records():
    from hyperion.profile.connected import project_history
    from hyperion.profile.playstation_trophies import supplemental_game_rows
    from tests.profile.test_playstation_trophies import title

    extra = supplemental_game_rows([], [title("FIFA 15"), title("Until Dawn", "PS3")])
    history = project_history(extra, [(2172010, "Until Dawn")])
    assert len(history.native_games) == 2
    assert history.game_records == 0
    assert history.excluded_records == 0
    assert history.trophy_only_games == 2
    assert not history.games
    assert all(g.playtime_minutes == 0 and g.last_played_at is None for g in history.native_games)


def test_video_service_and_non_game_apps_are_media_even_when_names_match_games():
    from hyperion.profile.connected import project_history

    history = project_history(
        [
            row("video", "YouTube", category="ps4_videoservice_web_app"),
            row("music", "Spotify", category="ps4_nongame_mini_app"),
            row("known-game-name", "Bloodborne", category="ps4_videoservice_web_app"),
        ],
        [(1, "YouTube"), (2, "Spotify")],
    )
    assert history.media_records == 3
    assert history.game_records == 0 and not history.native_games and not history.games


@pytest.mark.parametrize("catalog", [[], [(1, "Bloodborne")]])
def test_duplicate_rows_cannot_combine_separate_timestamps_into_fresh_recent_play(catalog):
    from hyperion.profile.connected import project_history

    recent_but_expired = row(
        "a", "Bloodborne", lastPlayedDateTime=(NOW - timedelta(days=2)).isoformat()
    )
    recent_but_expired.observed_at = NOW - timedelta(hours=25)
    fresh_but_old = row(
        "b", "Bloodborne", lastPlayedDateTime=(NOW - timedelta(days=60)).isoformat()
    )
    history = project_history([recent_but_expired, fresh_but_old], catalog)
    weight = (
        history.games[0].recent_weight if catalog else history.native_games[0].current_recent_weight
    )
    assert weight(NOW) == 0


@pytest.mark.parametrize("catalog", [[], [(1, "Bloodborne")]])
def test_each_duplicate_recent_observation_expires_at_its_own_capture_boundary(catalog):
    from hyperion.profile.connected import project_history

    recent = row("a", "Bloodborne", lastPlayedDateTime=(NOW - timedelta(days=2)).isoformat())
    recent.observed_at = NOW - timedelta(hours=23)
    fresh_but_old = row(
        "b", "Bloodborne", lastPlayedDateTime=(NOW - timedelta(days=60)).isoformat()
    )
    history = project_history([recent, fresh_but_old], catalog)
    weight = (
        history.games[0].recent_weight if catalog else history.native_games[0].current_recent_weight
    )
    assert weight(NOW) > 0
    assert weight(NOW + timedelta(hours=2)) == 0


@pytest.mark.parametrize("category", [None, "unknown"])
def test_published_unknown_and_ps4_records_coalesce_without_extra_hours(category):
    from hyperion.profile.connected import project_history

    rows = [
        row("unknown", "Resident Evil Revelations 2", category=category, playtime_seconds=7200),
        row("ps4", "Resident Evil Revelations 2", category="ps4_game", playtime_seconds=14400),
    ]
    catalog = [(287290, "Resident Evil Revelations 2")]
    before = project_history(rows, catalog)
    after = project_history(
        rows,
        catalog,
        playstation_ids={"playstation:resident-evil-revelations-2": 287290},
    )
    assert after == before
    assert after.app_ids == frozenset({287290})
    assert not after.native_games
    assert after.matched_records == 2
    assert after.games[0].source_keys == ("ps4", "unknown")
    assert after.games[0].playtime_minutes == 240


@pytest.mark.parametrize("category", [None, "unknown"])
@pytest.mark.parametrize(
    ("name", "identity", "app_id"),
    [
        ("GUILTY GEAR -STRIVE-", "guilty-gear-strive", 1384160),
        ("Red Dead Redemption 2", "red-dead-redemption-2", 1174180),
        ("GreedFall", "greedfall", 606880),
    ],
)
def test_published_unknown_category_preserves_reviewed_exact_steam_match(
    category, name, identity, app_id
):
    from hyperion.profile.connected import project_history

    history = project_history(
        [row("unknown", name, category=category)],
        [(app_id, name)],
        playstation_ids={f"playstation:{identity}": app_id},
    )
    assert history.app_ids == frozenset({app_id})
    assert not history.native_games


@pytest.mark.parametrize(
    ("name", "identity", "catalog", "published_id"),
    [
        ("GreedFall", "greedfall", [(606880, "GreedFall")], 999),
        ("GreedFall", "greedfall", [(606880, "GreedFall"), (999, "GreedFall")], 606880),
        ("GreedFall", "greedfall", [(-999, "GreedFall")], -999),
        (
            "Dragon Age: Inquisition",
            "dragon-age-inquisition",
            [(999, "Dragon Age: Inquisition")],
            999,
        ),
        ("Until Dawn", "until-dawn-2015", [(2172010, "Until Dawn")], -999),
    ],
)
def test_unknown_category_needs_unique_exact_positive_published_same_release(
    name, identity, catalog, published_id
):
    from hyperion.profile.connected import project_history

    history = project_history(
        [row("unknown", name, category="unknown")],
        catalog,
        playstation_ids={f"playstation:{identity}": published_id},
    )
    assert not history.games
    assert len(history.native_games) == 1


def test_registry_fallback_keeps_reviewed_external_evidence_without_false_release_membership():
    from hyperion.catalog.playstation_registry import lookup_playstation_catalog
    from hyperion.preferences.contracts import PreferencesOut
    from hyperion.profile.affinity import project_affinity
    from hyperion.profile.connected import project_history
    from hyperion.profile.playstation_metadata import lookup_playstation_metadata

    name = "UNCHARTED: Legacy of Thieves Collection"
    entry = lookup_playstation_catalog(name)
    assert entry is not None and entry.platforms == ("PS5",)
    assert lookup_playstation_metadata(name) is None
    history = project_history(
        [row("sony-ps4", name, category="ps4_game", playtime_seconds=7200)],
        [(1659420, name)],
        playstation_ids={entry.catalog_id: 1659420},
    )
    assert not history.games and not history.app_ids
    assert len(history.native_games) == 1
    source = history.native_games[0]
    assert source.tags == entry.tags
    assert source.metadata_source_urls == entry.source_urls
    affinity = project_affinity(
        (),
        {},
        game_states={},
        preferences=PreferencesOut(),
        expected_encoder_version=None,
        external_sources=history.native_games,
    )
    assert not affinity.supporting_app_ids
    assert affinity.supporting_external_ids == (source.source_id,)
    assert any("Action" in anchor.tags for anchor in affinity.anchors)
    assert affinity.evidence[0].app_ids == ()


def console_record(name, *, key=None, resolution="matched", tags=("RPG", "Fantasy"), url=None):
    from hyperion.profile.connected import title_key
    from hyperion.profile.console_metadata import ConsoleTitleRecord

    return ConsoleTitleRecord(
        "playstation",
        key or title_key(name),
        resolution,
        igdb_name=name,
        igdb_url=url or "https://www.igdb.com/games/" + title_key(name),
        igdb_game_id=2,
        tags=tuple(tags),
    )


def records(*items):
    return {(item.platform_family, item.title_key): item for item in items}


def test_psn_native_without_reviewed_metadata_takes_the_console_record():
    from hyperion.profile.connected import project_history

    rec = console_record("Resistance 3")
    history = project_history(
        [row("a", "Resistance 3", category="ps4_game")],
        [(1, "Other")],
        console_metadata=records(rec),
    )
    native = history.native_games[0]
    assert native.tags == ("RPG", "Fantasy")
    assert native.metadata_source_urls == (rec.igdb_url,)
    assert native.name == "Resistance 3"
    assert native.facets == ()  # no facet rule fires for these tags and this name
    assert history.games == ()  # no new PSN join


def test_reviewed_metadata_outranks_the_console_record():
    from hyperion.profile.connected import project_history

    rec = console_record("Bloodborne", tags=("Action",))
    history = project_history(
        [row("b", "Bloodborne", category="ps4_game")], [], console_metadata=records(rec)
    )
    assert history.native_games[0].tags == ("Action RPG", "RPG", "Souls-like", "Horror")


def test_unidentified_console_records_change_nothing_for_playstation():
    from hyperion.profile.connected import project_history

    for resolution in ("no_match", "ambiguous"):
        rec = console_record("Resistance 3", resolution=resolution, tags=())
        history = project_history(
            [row("a", "Resistance 3", category="ps4_game")],
            [],
            console_metadata=records(rec),
        )
        assert history.native_games[0].tags == ()
        assert history.native_games[0].metadata_source_urls == ()


def test_the_cited_name_replaces_the_provider_spelling_and_the_trophy_suffix_stays():
    from hyperion.profile.connected import project_history, title_key

    rec = console_record("Dragon Age: Origins", key=title_key("DRAGON AGE ORIGINS PS3"))
    history = project_history(
        [
            row(
                "trophy-title:NPWR1_00",
                "DRAGON AGE ORIGINS PS3",
                category="psn_trophy_game",
                trophyTitlePlatform="PS3",
            )
        ],
        [],
        console_metadata=records(rec),
    )
    native = history.native_games[0]
    assert native.name == "Dragon Age: Origins" and native.tags == ("RPG", "Fantasy")
    assert native.source_id == (
        "playstation:" + title_key("Dragon Age: Origins") + ":trophy:" + title_key("PS3")
    )


def test_a_group_with_two_provider_spellings_uses_whichever_has_a_record():
    from hyperion.profile.connected import project_history

    rec = console_record("Resistance 3", key="resistance3ps3")
    history = project_history(
        [
            row("a", "Resistance 3", category="ps4_game"),
            row("b", "Resistance 3 PS3", category="ps4_game"),
        ],
        [],
        console_metadata=records(rec),
    )
    # Both spellings share the IGDB name's identity; the one with a record supplies the tags.
    assert [n.tags for n in history.native_games] == [("RPG", "Fantasy")]


def test_project_connected_threads_the_map_through_both_passes():
    from hyperion.profile.connected import project_connected

    rec = console_record("Resistance 3")
    projection = project_connected(
        [row("a", "Resistance 3", category="ps4_game")],
        [(1, "Other", None)],
        console_metadata=records(rec),
    )
    assert projection.history.native_games[0].tags == ("RPG", "Fantasy")
    assert (
        project_connected([row("a", "Resistance 3", category="ps4_game")], [(1, "Other", None)])
        .history.native_games[0]
        .tags
        == ()
    )


def test_edition_alias_keys_is_a_public_frozenset_of_title_keys():
    from hyperion.profile.connected import edition_alias_keys, title_key

    keys = edition_alias_keys()
    assert isinstance(keys, frozenset)
    assert title_key("Horizon Zero Dawn") in keys and title_key("Nioh") in keys
    assert title_key("Bloodborne") not in keys


# ---------------------------------------------------------------------------
# Joins to IGDB-native rows and IGDB-linked Steam rows (PlayStation catalog expansion)
# ---------------------------------------------------------------------------


def igdb_record(name, game_id=1234, *, steam=(), resolution="matched"):
    from hyperion.profile.connected import title_key
    from hyperion.profile.console_metadata import ConsoleTitleRecord

    return ConsoleTitleRecord(
        "playstation",
        title_key(name),
        resolution,
        igdb_name=name,
        igdb_url="https://www.igdb.com/games/" + title_key(name),
        igdb_game_id=game_id,
        steam_app_ids=tuple(steam),
        tags=("RPG", "Fantasy"),
    )


def project_igdb(rows, catalog, *, record=None, native_igdb=None, platforms=None, ids=None):
    from hyperion.profile.connected import project_history

    decisions = []
    history = project_history(
        rows,
        catalog,
        playstation_ids=ids,
        decisions=decisions,
        console_metadata=records(record) if record else None,
        native_igdb=native_igdb,
        catalog_platforms=platforms,
    )
    return history, {d.source_key: d for d in decisions}


def trophy_only(key, name, platform):
    return row(
        "trophy-title:" + key, name, category="psn_trophy_game", trophyTitlePlatform=platform
    )


def test_psn_platform_ok_is_the_registrys_subset_rule():
    from hyperion.profile.connected import psn_platform_ok

    ps4, ps5, both = frozenset({"PS4"}), frozenset({"PS5"}), frozenset({"PS4", "PS5"})
    assert psn_platform_ok("ps4_game", False, set(), ps4)
    assert not psn_platform_ok("ps4_game", False, set(), ps5)
    assert psn_platform_ok("ps5_native_game", False, set(), both)
    assert not psn_platform_ok("ps5_native_game", False, set(), ps4)
    # A trophy set joins only when everything it lists is among the row's platforms.
    assert psn_platform_ok("psn_trophy_game", True, {"PS4"}, ps4)
    assert psn_platform_ok("psn_trophy_game", True, {"PS4", "PS5"}, both)
    assert not psn_platform_ok("psn_trophy_game", True, {"PS3", "PS4"}, ps4)
    assert not psn_platform_ok("psn_trophy_game", True, {"PS4"}, ps5)
    assert not psn_platform_ok("psn_trophy_game", True, set(), both)
    # Anything else (PC, unknown, no category) proves nothing.
    for category in ("pspc_game", "unknown", None, "ps4_videoservice_web_app", 5):
        assert not psn_platform_ok(category, False, set(), both)


def test_ps4_title_joins_the_native_row_by_igdb_id_with_its_evidenced_platform():
    history, decisions = project_igdb(
        [row("a", "Bloodborne", category="ps4_game")],
        [(-900, "Stardust Odyssey")],
        record=igdb_record("Bloodborne"),
        native_igdb={1234: (-900,)},
        platforms={-900: frozenset({"PS4"})},
    )
    assert [g.app_id for g in history.games] == [-900]
    assert history.native_games == () and history.uncertain_app_ids == frozenset()
    decision = decisions["a"]
    assert (decision.outcome, decision.basis, decision.app_id, decision.platform) == (
        "joined",
        "igdb_release",
        -900,
        "PS4",
    )


def test_ps5_title_joins_a_cross_gen_native_row_on_ps5():
    history, decisions = project_igdb(
        [row("a", "Stardust Odyssey", category="ps5_native_game")],
        [(-900, "Stardust Odyssey Dx")],
        record=igdb_record("Stardust Odyssey"),
        native_igdb={1234: (-900,)},
        platforms={-900: frozenset({"PS4", "PS5"})},
    )
    assert [g.app_id for g in history.games] == [-900]
    assert (decisions["a"].basis, decisions["a"].platform) == ("igdb_release", "PS5")


def test_a_row_without_the_titles_platform_is_uncertain_not_joined():
    history, decisions = project_igdb(
        [row("a", "Stardust Odyssey", category="ps4_game")],
        [(-900, "Stardust Odyssey Dx")],
        record=igdb_record("Stardust Odyssey"),
        native_igdb={1234: (-900,)},
        platforms={-900: frozenset({"PS5"})},
    )
    assert history.games == () and history.uncertain_app_ids == frozenset({-900})
    decision = decisions["a"]
    assert (decision.outcome, decision.basis, decision.candidates) == (
        "native",
        "platform_conflict",
        (-900,),
    )
    assert len(history.native_games) == 1  # the title still counts as a native source


def test_trophy_sets_follow_the_subset_rule_on_native_rows():
    catalog = [(-900, "Stardust Odyssey Dx")]
    kwargs = {
        "record": igdb_record("Stardust Odyssey"),
        "native_igdb": {1234: (-900,)},
        "platforms": {-900: frozenset({"PS4"})},
    }
    shared, _ = project_igdb([trophy_only("t1", "Stardust Odyssey", "PS3,PS4")], catalog, **kwargs)
    assert shared.games == () and shared.uncertain_app_ids == frozenset({-900})
    single, decisions = project_igdb(
        [trophy_only("t1", "Stardust Odyssey", "PS4")], catalog, **kwargs
    )
    assert [g.app_id for g in single.games] == [-900]
    assert (decisions["trophy-title:t1"].basis, decisions["trophy-title:t1"].platform) == (
        "igdb_release",
        "PS4",
    )
    other = {**kwargs, "platforms": {-900: frozenset({"PS5"})}}
    wrong, _ = project_igdb([trophy_only("t1", "Stardust Odyssey", "PS4")], catalog, **other)
    assert wrong.games == () and wrong.uncertain_app_ids == frozenset({-900})


def test_a_trophy_set_listing_two_platforms_joins_the_game_without_a_release():
    history, decisions = project_igdb(
        [trophy_only("t1", "Stardust Odyssey", "PS4,PS5")],
        [(-900, "Stardust Odyssey Dx")],
        record=igdb_record("Stardust Odyssey"),
        native_igdb={1234: (-900,)},
        platforms={-900: frozenset({"PS4", "PS5"})},
    )
    assert [g.app_id for g in history.games] == [-900]
    decision = decisions["trophy-title:t1"]
    assert (decision.basis, decision.platform) == ("igdb_game", None)


def test_a_title_the_catalog_names_differently_joins_the_steam_row_the_record_cites():
    catalog = [(271590, "Grand Theft Auto V")]
    record = igdb_record("GTA Five", game_id=1020, steam=(271590,))
    history, decisions = project_igdb(
        [row("a", "GTA Five", category="ps4_game")], catalog, record=record
    )
    assert [g.app_id for g in history.games] == [271590]
    assert (decisions["a"].outcome, decisions["a"].basis, decisions["a"].app_id) == (
        "joined",
        "igdb_steam_release",
        271590,
    )
    assert decisions["a"].platform is None


def test_a_trophy_only_title_never_takes_the_steam_join():
    record = igdb_record("GTA Five", game_id=1020, steam=(271590,))
    history, _ = project_igdb(
        [trophy_only("t1", "GTA Five", "PS4")], [(271590, "Grand Theft Auto V")], record=record
    )
    assert history.games == () and len(history.native_games) == 1


def test_two_native_rows_for_one_igdb_game_are_both_uncertain():
    history, decisions = project_igdb(
        [row("a", "Stardust Odyssey", category="ps4_game")],
        [(-900, "Dx One"), (-901, "Dx Two")],
        record=igdb_record("Stardust Odyssey"),
        native_igdb={1234: (-900, -901)},
        platforms={-900: frozenset({"PS4"}), -901: frozenset({"PS4"})},
    )
    assert history.games == () and history.uncertain_app_ids == frozenset({-900, -901})
    assert (decisions["a"].outcome, decisions["a"].basis) == ("native", "ambiguous_igdb")
    assert decisions["a"].candidates == (-901, -900)  # sorted app ids


def test_an_exact_name_hit_on_an_igdb_native_row_must_pass_the_platform_rule():
    catalog = [(-900, "Bloodborne")]
    kwargs = {"native_igdb": {1234: (-900,)}}
    history, decisions = project_igdb(
        [row("a", "Bloodborne", category="ps4_game")],
        catalog,
        platforms={-900: frozenset({"PS5"})},
        **kwargs,
    )
    assert history.games == () and history.uncertain_app_ids == frozenset({-900})
    assert (decisions["a"].outcome, decisions["a"].basis) == ("native", "platform_conflict")
    ok, ok_decisions = project_igdb(
        [row("a", "Bloodborne", category="ps4_game")],
        catalog,
        platforms={-900: frozenset({"PS4", "PS5"})},
        **kwargs,
    )
    assert [g.app_id for g in ok.games] == [-900]
    assert ok_decisions["a"].basis == "exact_title"


def test_exact_name_hits_on_ordinary_rows_are_untouched_by_the_platform_rule():
    history, _ = project_igdb(
        [row("a", "Game", category="ps4_game")],
        [(1, "Game")],
        native_igdb={1234: (-900,)},
        platforms={-900: frozenset({"PS5"})},
    )
    assert [g.app_id for g in history.games] == [1]


def test_a_single_exact_steam_name_hit_is_never_overridden_by_the_record():
    record = igdb_record("Game", game_id=7, steam=(2,))
    history, decisions = project_igdb(
        [row("a", "Game", category="ps4_game")], [(1, "Game"), (2, "Other Name")], record=record
    )
    assert [g.app_id for g in history.games] == [1] and decisions["a"].basis == "exact_title"


def test_the_steam_join_settles_several_same_named_rows_and_keeps_the_others_uncertain():
    catalog = [(1, "GTA Five"), (2, "GTA Five"), (271590, "Grand Theft Auto V")]
    record = igdb_record("GTA Five", game_id=1020, steam=(271590,))
    history, _ = project_igdb([row("a", "GTA Five", category="ps4_game")], catalog, record=record)
    assert [g.app_id for g in history.games] == [271590]
    assert history.uncertain_app_ids == frozenset({1, 2})  # nothing says which was played
    cited = igdb_record("GTA Five", game_id=1020, steam=(1,))
    settled, _ = project_igdb([row("a", "GTA Five", category="ps4_game")], catalog, record=cited)
    assert [g.app_id for g in settled.games] == [1]
    assert settled.uncertain_app_ids == frozenset()  # the record names one of them


def test_a_record_naming_two_catalog_steam_rows_joins_nothing():
    record = igdb_record("GTA Five", game_id=1020, steam=(271590, 3240220))
    history, _ = project_igdb(
        [row("a", "GTA Five", category="ps4_game")],
        [(271590, "Legacy"), (3240220, "Enhanced")],
        record=record,
    )
    assert history.games == ()


def test_unidentified_records_and_records_without_an_igdb_id_join_nothing():
    for record in (
        igdb_record("GTA Five", game_id=1020, steam=(271590,), resolution="ambiguous"),
        igdb_record("GTA Five", game_id=1020, steam=(271590,), resolution="no_match"),
    ):
        history, _ = project_igdb(
            [row("a", "GTA Five", category="ps4_game")],
            [(271590, "Grand Theft Auto V")],
            record=record,
        )
        assert history.games == ()
    keyed = igdb_record("Stardust Odyssey", game_id=None)
    history, _ = project_igdb(
        [row("a", "Stardust Odyssey", category="ps4_game")],
        [(-900, "Dx")],
        record=keyed,
        native_igdb={1234: (-900,)},
        platforms={-900: frozenset({"PS4"})},
    )
    assert history.games == ()


def test_a_published_registry_title_keeps_its_registry_join_over_the_igdb_one():
    history, decisions = project_igdb(
        [row("a", "Bloodborne", category="ps4_game")],
        [(-5, "Bloodborne"), (-900, "Other")],
        record=igdb_record("Bloodborne"),
        native_igdb={1234: (-900,)},
        platforms={-5: frozenset({"PS4"}), -900: frozenset({"PS4"})},
        ids={"playstation:bloodborne": -5},
    )
    assert [g.app_id for g in history.games] == [-5]
    assert decisions["a"].basis == "reviewed_release"


def test_without_the_new_maps_nothing_changes():
    history, _ = project_igdb(
        [row("a", "Stardust Odyssey", category="ps4_game")],
        [(-900, "Dx")],
        record=igdb_record("Stardust Odyssey"),
    )
    assert history.games == () and history.uncertain_app_ids == frozenset()


def test_project_connected_threads_the_maps_through_both_passes():
    from hyperion.models.psn import PsnEvidence
    from hyperion.profile.connected import project_connected

    title = PsnEvidence(
        kind="title",
        source_key="trophy:NPWR1_00",
        observed_at=NOW,
        data={"trophyTitleName": "Stardust Odyssey", "trophyTitlePlatform": "PS4"},
    )
    projection = project_connected(
        [title],
        [(-900, "Dx", None)],
        console_metadata=records(igdb_record("Stardust Odyssey")),
        native_igdb={1234: (-900,)},
        catalog_platforms={-900: frozenset({"PS4"})},
    )
    assert [g.app_id for g in projection.history.games] == [-900]
    assert projection.decisions["trophy-title:trophy:NPWR1_00"].basis == "igdb_release"
