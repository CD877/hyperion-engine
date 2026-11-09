from hyperion.catalog.console_titles import (
    ACCEPTED_GAME_TYPES,
    PLAYSTATION_FAMILY_PLATFORMS,
    PSN_PLATFORM_IDS,
    XBOX_FAMILY_PLATFORMS,
    XBOX_PLATFORM_IDS,
    choose_record,
    key_for,
    platform_ids_for,
)
from hyperion.catalog.igdb import IGDBGameRecord
from hyperion.profile.connected import title_key
from hyperion.profile.console_aliases import (
    CONSOLE_ALIASES,
    CONSOLE_ALIASES_VERSION,
    alias_for,
    aliases_version,
)
from hyperion.profile.xbox_history import xbox_title_key


def rec(game_id, name, *, alt=(), game_type=0, platforms=(12,), steam=()):
    return IGDBGameRecord(
        game_id,
        name,
        f"https://www.igdb.com/games/{game_id}",
        tuple(alt),
        game_type,
        tuple(platforms),
        2007,
        (),
        (),
        (),
        (),
        (),
        tuple(steam),
    )


def test_exact_name_key_matches_and_dlc_is_ignored():
    r = choose_record(
        xbox_title_key("Halo 3"),
        [rec(1, "Halo 3"), rec(2, "Halo 3: Mythic Map Pack", game_type=1)],
        xbox_title_key,
    )
    assert (r.resolution, r.match_basis, r.record.game_id) == ("matched", "igdb_name", 1)
    assert r.candidate_ids == (1,)


def test_alternative_name_matches_with_its_own_basis():
    r = choose_record(
        xbox_title_key("GRAW"),
        [rec(3, "Tom Clancy's Ghost Recon Advanced Warfighter", alt=["GRAW"])],
        xbox_title_key,
    )
    assert (r.resolution, r.match_basis) == ("matched", "igdb_alternative_name")


def test_two_qualifying_games_are_ambiguous_and_nothing_breaks_the_tie():
    r = choose_record(
        title_key("Prey"),
        [rec(4, "Prey", platforms=(12,), steam=["3970"]), rec(5, "Prey", platforms=(49,))],
        title_key,
    )
    assert r.resolution == "ambiguous" and r.record is None and r.candidate_ids == (4, 5)
    assert r.match_basis is None


def test_the_same_game_returned_twice_is_not_a_tie():
    r = choose_record(title_key("Halo 3"), [rec(1, "Halo 3"), rec(1, "Halo 3")], title_key)
    assert r.resolution == "matched" and r.candidate_ids == (1,)


def test_similar_but_unequal_names_never_match():
    r = choose_record(
        xbox_title_key("Mass Effect 2"),
        [rec(6, "Mass Effect 2: Lair of the Shadow Broker", game_type=1), rec(7, "Mass Effect")],
        xbox_title_key,
    )
    assert r.resolution == "no_match" and r.record is None and r.candidate_ids == ()


def test_only_whole_game_types_qualify_and_a_missing_type_never_does():
    for game_type in (1, 2, 3, 5, 6, 7, 12, 13, 14, None):
        r = choose_record(title_key("Halo"), [rec(8, "Halo", game_type=game_type)], title_key)
        assert r.resolution == "no_match", game_type
    for game_type in ACCEPTED_GAME_TYPES:
        r = choose_record(title_key("Halo"), [rec(8, "Halo", game_type=game_type)], title_key)
        assert r.resolution == "matched", game_type
    # 4 is a standalone expansion (Miles Morales, The Lost Legacy): a game of its own.
    assert frozenset({0, 4, 8, 9, 10, 11}) == ACCEPTED_GAME_TYPES


def test_an_empty_provider_key_matches_nothing():
    assert choose_record("", [rec(9, "!!!")], title_key).resolution == "no_match"


def test_platform_ids_union_and_family_fallback():
    assert platform_ids_for("xbox", ["Xbox360", "Durango"]) == (12, 49)
    assert platform_ids_for("xbox", ["Xbox360", "Win32"]) == XBOX_FAMILY_PLATFORMS
    assert platform_ids_for("playstation", []) == PLAYSTATION_FAMILY_PLATFORMS
    assert platform_ids_for("xbox", ["Scarlett", "WindowsOneCore", "XboxOne"]) == (6, 49, 169)
    assert platform_ids_for("playstation", ["ps4_game", "PS3", "PSVITA"]) == (9, 46, 48)
    assert platform_ids_for("playstation", ["ps4_game", "pspc_game"]) == (
        PLAYSTATION_FAMILY_PLATFORMS
    )


def test_platform_tables_and_family_sets_match_the_spec():
    assert XBOX_FAMILY_PLATFORMS == (6, 11, 12, 49, 169)
    assert PLAYSTATION_FAMILY_PLATFORMS == (7, 8, 9, 38, 46, 48, 167)
    assert XBOX_PLATFORM_IDS == {
        "Xbox360": 12,
        "XboxOne": 49,
        "Durango": 49,
        "Scarlett": 169,
        "WindowsOneCore": 6,
    }
    assert PSN_PLATFORM_IDS["ps5_native_game"] == 167 and PSN_PLATFORM_IDS["PSP"] == 38


def test_key_function_per_family():
    assert key_for("xbox") is xbox_title_key and key_for("playstation") is title_key


def test_alias_file_entries_are_real_titles_and_versioned():
    assert alias_for("xbox", "TC's GRAW") == "Tom Clancy's Ghost Recon Advanced Warfighter"
    assert alias_for("xbox", "Halo 3") is None
    assert alias_for("playstation", "TC's GRAW") is None
    assert len(CONSOLE_ALIASES_VERSION) == 12
    assert len(CONSOLE_ALIASES) == 33
    assert all(
        family == "xbox" and name and full for (family, name), full in CONSOLE_ALIASES.items()
    )


def test_alias_lookup_ignores_case_and_punctuation_only():
    assert alias_for("xbox", "modern warfare 2") == "Call of Duty: Modern Warfare 2"
    assert alias_for("xbox", "Modern Warfare® 2") == "Call of Duty: Modern Warfare 2"
    assert alias_for("xbox", "TCs GRAW") == "Tom Clancy's Ghost Recon Advanced Warfighter"
    assert alias_for("xbox", "TC's GRAW 2") is None  # no fuzzy or sequel matching


def test_alias_version_is_content_addressed_and_order_independent():
    base = {("xbox", "A"): "Alpha", ("xbox", "B"): "Beta"}
    reordered = {("xbox", "B"): "Beta", ("xbox", "A"): "Alpha"}
    changed = {**base, ("xbox", "C"): "Gamma"}
    assert aliases_version(base) == aliases_version(reordered) != aliases_version(changed)
    assert aliases_version(CONSOLE_ALIASES) == CONSOLE_ALIASES_VERSION
