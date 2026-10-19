from datetime import UTC, datetime

import pytest

from hyperion.models.psn import PsnEvidence

NOW = datetime(2026, 10, 19, tzinfo=UTC)


def game(name, category="ps4_game"):
    return PsnEvidence(
        kind="game",
        source_key="game:" + name,
        data={"name": name, "category": category},
        observed_at=NOW,
    )


def title(name, platform="PS4"):
    return PsnEvidence(
        kind="title",
        source_key="trophy:" + name,
        data={
            "trophyTitleName": name,
            "trophyTitlePlatform": platform,
            "lastUpdatedDateTime": NOW.isoformat(),
            "earnedTrophies": {"bronze": 1},
        },
        observed_at=NOW,
    )


def test_trophy_only_game_survives_without_invented_playtime_or_recent_play():
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    original = title("FIFA 15")
    rows = supplemental_game_rows([game("FIFA 17")], [original])
    assert len(rows) == 1
    assert rows[0].source_key == "trophy-title:trophy:FIFA 15"
    assert rows[0].data["name"] == "FIFA 15"
    assert rows[0].data["playtime_seconds"] is None
    assert rows[0].data["lastPlayedDateTime"] is None
    assert rows[0].data["category"] == "psn_trophy_game"
    assert rows[0].observed_at == NOW
    assert original.kind == "title"


def test_trophy_names_and_collection_members_do_not_double_count_observed_games():
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    games = [
        game("Bloodborne™"),
        game("Guilty Gear Xrd -Revelator-"),
        game("Uncharted: The Nathan Drake Collection"),
        game("Crash Bandicoot N. Sane Trilogy"),
        game("UNCHARTED: Legacy of Thieves Collection"),
        game("DEATH STRANDING™", "ps5_native_game"),
        game("Ultra Street Fighter IV"),
    ]
    titles = [
        title("Bloodborne"),
        title("Guilty Gear Xrd -Revelator- Trophy"),
        title("Uncharted 2: Among Thieves™ Remastered"),
        title("Crash Bandicoot 2: Cortex Strikes Back"),
        title("Uncharted 4: A Thief’s End™"),
        title("DEATH STRANDING DIRECTOR'S CUT", "PS5"),
        title("SUPER STREET FIGHTER Ⅳ"),
    ]
    assert supplemental_game_rows(games, titles) == ()


def test_collection_member_and_distinct_remake_remain_when_not_already_represented():
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    rows = supplemental_game_rows(
        [game("The Last of Us Part I"), game("DEATH STRANDING™")],
        [
            title("Uncharted 2: Among Thieves™ Remastered"),
            title("The Last of Us Remastered"),
            title("DEATH STRANDING DIRECTOR'S CUT", "PS5"),
            title("A future Vita exclusive", "PSVITA"),
        ],
    )
    assert [r.data["name"] for r in rows] == [
        "Uncharted 2: Among Thieves™ Remastered",
        "The Last of Us Remastered",
        "DEATH STRANDING DIRECTOR'S CUT",
        "A future Vita exclusive",
    ]
    assert all(r.data["category"] == "psn_trophy_game" for r in rows)


def test_empty_trophy_titles_are_ignored_and_duplicate_source_keys_are_preserved():
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    second = title("FIFA 15", "PS3")
    second.source_key = "trophy:another-set"
    rows = supplemental_game_rows([], [title(""), title("FIFA 15"), second])
    assert len(rows) == 2
    assert len({r.source_key for r in rows}) == 2


@pytest.mark.parametrize(
    "name,category,platform",
    [
        ("Until Dawn", "ps5_native_game", "PS4"),
        ("Until Dawn", "ps4_game", "PS5"),
        ("God of War", "ps4_game", "PS3"),
    ],
)
def test_same_name_on_a_different_console_does_not_erase_distinct_trophy_history(
    name, category, platform
):
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    rows = supplemental_game_rows([game(name, category)], [title(name, platform)])
    assert len(rows) == 1
    assert rows[0].data["trophyTitlePlatform"] == platform


def test_unknown_category_uses_verified_game_identity_and_provider_platform_to_dedupe():
    from hyperion.profile.connected import project_history
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    observed = game("Catalog-only game", "unknown")
    observed.data["titleId"] = "CUSA12345_00"
    accepted = project_history([observed], [(1, "Catalog-only game")])
    assert (
        supplemental_game_rows(
            [observed], [title("Catalog-only game")], known_game_keys=accepted.source_keys
        )
        == ()
    )


def test_native_projection_does_not_merge_the_retained_trophy_original_with_its_remake():
    from hyperion.profile.connected import project_history
    from hyperion.profile.playstation_trophies import supplemental_game_rows

    remake = game("Until Dawn", "ps5_native_game")
    extra = supplemental_game_rows([remake], [title("Until Dawn", "PS4")])
    history = project_history([remake, *extra], [])
    assert len(history.native_games) == 2
    assert len({source.source_id for source in history.native_games}) == 2
