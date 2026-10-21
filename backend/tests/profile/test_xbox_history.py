"""Xbox title history joins conservatively and merges into one cross-platform history."""

from datetime import UTC, datetime, timedelta

from hyperion.models.xbox import XboxEvidence
from hyperion.profile.connected import ConnectedGame, ConnectedHistory
from hyperion.profile.xbox_history import merge_history, project_xbox, xbox_title_key

NOW = datetime(2026, 10, 20, tzinfo=UTC)
CATALOG = (
    (1245620, "ELDEN RING"),
    (1062090, "The Outer Worlds"),
    (976730, "Halo: The Master Chief Collection"),
    (10, "Duplicate Name"),
    (11, "Duplicate Name"),
    (-5, "Gears 5"),  # A PlayStation-native row is another release, never Xbox play.
)


def title(key, name, *, kind="Game", last=None):
    return XboxEvidence(
        kind="title",
        source_key=key,
        observed_at=NOW,
        data={"name": name, "title_type": kind, "last_unlock": last},
    )


def stat(key, minutes):
    return XboxEvidence(
        kind="stat", source_key=key, observed_at=NOW, data={"minutes_played": minutes}
    )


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
