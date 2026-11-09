"""PSN records bind to Hyperion identities only as far as source evidence supports."""

from datetime import UTC, datetime

from hyperion.models.psn import PsnEvidence
from hyperion.profile.connected import project_connected
from hyperion.psn.identities import SourceBinding, classify_sources

NOW = datetime(2026, 10, 19, tzinfo=UTC)
CATALOG = [
    (-10, "Until Dawn", "playstation:until-dawn-2015"),
    (2172010, "Until Dawn", None),
    (814380, "Sekiro: Shadows Die Twice - GOTY Edition", "playstation:sekiro-shadows-die-twice"),
    (2215430, "Ghost of Tsushima DIRECTOR'S CUT", "playstation:ghost-of-tsushima-directors-cut"),
    (
        1659420,
        "UNCHARTED: Legacy of Thieves Collection",
        "playstation:uncharted-legacy-of-thieves-collection",
    ),
    (-20, "Dragon Age: Inquisition", "playstation:dragon-age-inquisition"),
    (208650, "Batman: Arkham Knight", None),
    (-30, "FIFA 15", "playstation:fifa-15"),
    (1174180, "Red Dead Redemption 2", "playstation:red-dead-redemption-2"),
    (1091500, "Cyberpunk 2077", "playstation:cyberpunk-2077"),
]


def game(key, name, category):
    return PsnEvidence(
        kind="game",
        source_key=key,
        observed_at=NOW,
        data={"titleId": key, "name": name, "category": category, "playtime_seconds": 600},
    )


def trophy_set(key, name, platform):
    return PsnEvidence(
        kind="title",
        source_key=key,
        observed_at=NOW,
        data={"trophyTitleName": name, "trophyTitlePlatform": platform},
    )


GAMES = [
    game("CUSA01913_00", "Until Dawn™", "ps4_game"),
    game("PPSA99999_00", "Until Dawn", "ps5_native_game"),
    game("CUSA13801_00", "Sekiro™: Shadows Die Twice", "ps4_game"),
    game("CUSA13323_00", "Ghost of Tsushima", "ps4_game"),
    game("CUSA00917_00", "UNCHARTED: Legacy of Thieves Collection", "ps4_game"),
    game("CUSA00503_00", "Dragon Age™: Inquisition", "unknown"),
    game("CUSA00135_00", "BATMAN™: ARKHAM KNIGHT", "ps4_game"),
    game("CUSA08519_00", "Red Dead Redemption 2", "unknown"),
    game("PPSA04027_00", "Cyberpunk 2077", "ps5_native_game"),
    game("CUSA16579_00", "Cyberpunk 2077", "ps4_game"),
    game("CUSA00001_00", "Video Service", "ps4_videoservice_web_app"),
    game("CUSA77777_00", "Obscure Indie", "ps4_game"),
]
TITLES = [
    trophy_set("trophy:NPWR07290_00", "Until Dawn", "PS4"),
    trophy_set("trophy:NPWR15120_00", "Ghost of Tsushima", "PS4"),
    trophy_set("trophy:NPWR07028_00", "Uncharted 4: A Thief’s End™", "PS4"),
    trophy_set("trophy:NPWR06965_00", "FIFA 15", "PS4"),
    trophy_set("trophy:NPWR00001_00", "Old Cross-Buy", "PS3,PSVITA"),
    trophy_set("trophy2:NPWR00002_00", "Cyberpunk 2077", "PS4,PS5"),
    trophy_set("trophy:NPWR00003_00", "Sekiro: Shadows Die Twice", "PS4"),
    trophy_set("trophy:NPWR00004_00", "BATMAN™: ARKHAM KNIGHT", "PS4"),
]


def classified():
    return classify_sources(project_connected([*GAMES, *TITLES], CATALOG))


def summary(binding: SourceBinding):
    return binding.status, binding.app_id, binding.platform, binding.candidates


def test_original_and_remake_with_the_same_name_stay_separate():
    bindings = classified()
    assert summary(bindings[("game", "CUSA01913_00")]) == ("release", -10, "PS4", ())
    # A PS5 record named Until Dawn is the remake: only a title-level game match.
    assert summary(bindings[("game", "PPSA99999_00")]) == ("title_match", 2172010, None, ())
    assert summary(bindings[("title", "trophy:NPWR07290_00")]) == ("release", -10, "PS4", ())


def test_base_editions_bind_only_their_own_reviewed_release_or_the_parent_game():
    bindings = classified()
    # Reviewed PS4 base release, never the Steam GOTY edition.
    assert summary(bindings[("game", "CUSA13801_00")]) == ("release", 814380, "PS4", ())
    assert summary(bindings[("title", "trophy:NPWR00003_00")]) == ("release", 814380, "PS4", ())
    # A base game aliased to a Director's Cut shares only the parent game.
    assert summary(bindings[("game", "CUSA13323_00")]) == ("game", 2215430, None, ())
    assert summary(bindings[("title", "trophy:NPWR15120_00")]) == ("game", 2215430, None, ())


def test_conflicting_sony_evidence_stays_explicitly_uncertain():
    bindings = classified()
    assert summary(bindings[("game", "CUSA00917_00")]) == ("uncertain", None, None, (1659420,))
    assert summary(bindings[("game", "CUSA00503_00")]) == ("uncertain", None, None, (-20,))
    # A trophy set represented by an uncertain package inherits the uncertainty.
    assert summary(bindings[("title", "trophy:NPWR07028_00")]) == (
        "uncertain",
        None,
        None,
        (1659420,),
    )


def test_title_matches_platform_releases_media_and_unmatched_sources():
    bindings = classified()
    assert summary(bindings[("game", "CUSA00135_00")]) == ("title_match", 208650, None, ())
    assert summary(bindings[("title", "trophy:NPWR00004_00")]) == ("title_match", 208650, None, ())
    # Sony left the category unknown; the CUSA title ID is PS4 platform evidence.
    assert summary(bindings[("game", "CUSA08519_00")]) == ("release", 1174180, "PS4", ())
    assert summary(bindings[("game", "PPSA04027_00")]) == ("release", 1091500, "PS5", ())
    assert summary(bindings[("game", "CUSA16579_00")]) == ("release", 1091500, "PS4", ())
    assert summary(bindings[("game", "CUSA00001_00")])[0] == "excluded"
    assert summary(bindings[("game", "CUSA77777_00")]) == ("unmatched", None, None, ())


def test_trophy_sets_bind_releases_only_with_single_platform_evidence():
    bindings = classified()
    assert summary(bindings[("title", "trophy:NPWR06965_00")]) == ("release", -30, "PS4", ())
    # One set spanning PS4 and PS5 releases keeps only the shared game.
    assert summary(bindings[("title", "trophy2:NPWR00002_00")]) == ("game", 1091500, None, ())
    assert summary(bindings[("title", "trophy:NPWR00001_00")]) == ("unmatched", None, None, ())


def test_classification_reuses_the_profile_projection_unchanged():
    from hyperion.profile.connected import project_history
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    projection = project_connected([*GAMES, *TITLES], CATALOG)
    names = [(app, name) for app, name, _ in CATALOG]
    ids = {alias: app for app, _, alias in CATALOG if alias}
    first = project_history(GAMES, names, playstation_ids=ids)
    extra = supplemental_game_rows(GAMES, TITLES, known_game_keys=first.source_keys)
    assert projection.history == project_history([*GAMES, *extra], names, playstation_ids=ids)
    assert set(classified()) == {("game", g.source_key) for g in GAMES} | {
        ("title", t.source_key) for t in TITLES
    }


def bind(rows, catalog):
    return classify_sources(project_connected(rows, catalog))


def test_contradicting_sony_title_platform_stays_uncertain_even_when_taste_joins():
    catalog = [CATALOG[4]]  # Legacy of Thieves: reviewed PS5-only, merged with Steam.
    record = game("CUSA00918_00", "UNCHARTED: Legacy of Thieves Collection", "unknown")
    projection = project_connected([record], catalog)
    # Taste keeps the reviewed Steam-name join; identity claims less than taste.
    assert projection.history.app_ids == {1659420}
    assert summary(classify_sources(projection)[("game", "CUSA00918_00")]) == (
        "uncertain",
        None,
        None,
        (1659420,),
    )


def test_same_name_catalog_rows_are_explicitly_ambiguous_not_unmatched():
    catalog = [(3837340, "FINAL FANTASY VII", None), (39140, "FINAL FANTASY VII", None)]
    bindings = bind([game("CUSA88888_00", "FINAL FANTASY VII", "ps4_game")], catalog)
    assert summary(bindings[("game", "CUSA88888_00")]) == (
        "uncertain",
        None,
        None,
        (39140, 3837340),
    )


def test_trophy_only_sets_shared_with_other_platforms_bind_only_the_game():
    catalog = [
        (1649240, "Returnal", "playstation:returnal"),
        (-40, "Tearaway Unfolded", "playstation:tearaway-unfolded"),
    ]
    bindings = bind(
        [
            trophy_set("trophy2:NPWR20000_00", "Returnal", "PS5,PSPC"),
            trophy_set("trophy:NPWR20001_00", "Tearaway Unfolded", "PS4,PSVITA"),
        ],
        catalog,
    )
    assert summary(bindings[("title", "trophy2:NPWR20000_00")]) == ("game", 1649240, None, ())
    assert summary(bindings[("title", "trophy:NPWR20001_00")]) == ("game", -40, None, ())


def test_igdb_joins_classify_as_release_game_and_game():
    from hyperion.profile.connected import title_key
    from hyperion.profile.console_metadata import ConsoleTitleRecord

    def record(name, game_id, steam=()):
        return ConsoleTitleRecord(
            "playstation",
            title_key(name),
            "matched",
            igdb_name=name,
            igdb_game_id=game_id,
            steam_app_ids=steam,
        )

    projection = project_connected(
        [
            game("CUSA1_00", "Native One", "ps4_game"),
            game("CUSA2_00", "Native Two", "ps4_game"),
            game("CUSA3_00", "GTA Five", "ps4_game"),
            trophy_set("trophy:NPWR1_00", "Native Three", "PS4,PS5"),
        ],
        [
            (-900, "Dx One", None),
            (-901, "Dx Two", None),
            (-902, "Dx Three", None),
            (271590, "Grand Theft Auto V", None),
        ],
        console_metadata={
            (r.platform_family, r.title_key): r
            for r in (
                record("Native One", 1),
                record("Native Two", 2),
                record("GTA Five", 3, (271590,)),
                record("Native Three", 4),
            )
        },
        native_igdb={1: (-900,), 2: (-901,), 4: (-902,)},
        catalog_platforms={
            -900: frozenset({"PS4"}),
            -901: frozenset({"PS4", "PS5"}),
            -902: frozenset({"PS4", "PS5"}),
        },
    )
    bindings = classify_sources(projection)
    assert summary(bindings[("game", "CUSA1_00")]) == ("release", -900, "PS4", ())
    assert summary(bindings[("game", "CUSA2_00")]) == ("release", -901, "PS4", ())
    assert summary(bindings[("game", "CUSA3_00")]) == ("game", 271590, None, ())
    # Two platforms listed: the game, never a release.
    assert summary(bindings[("title", "trophy:NPWR1_00")]) == ("game", -902, None, ())
    assert {b.basis for b in bindings.values() if b.app_id is not None} >= {
        "igdb_release",
        "igdb_steam_release",
        "igdb_game",
    }


def test_a_platform_conflict_with_a_native_row_stays_uncertain():
    from hyperion.profile.connected import title_key
    from hyperion.profile.console_metadata import ConsoleTitleRecord

    record = ConsoleTitleRecord(
        "playstation",
        title_key("Native One"),
        "matched",
        igdb_name="Native One",
        igdb_game_id=1,
    )
    projection = project_connected(
        [game("CUSA1_00", "Native One", "ps4_game")],
        [(-900, "Dx One", None)],
        console_metadata={(record.platform_family, record.title_key): record},
        native_igdb={1: (-900,)},
        catalog_platforms={-900: frozenset({"PS5"})},
    )
    assert summary(classify_sources(projection)[("game", "CUSA1_00")]) == (
        "uncertain",
        None,
        None,
        (-900,),
    )
