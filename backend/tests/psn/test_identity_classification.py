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
