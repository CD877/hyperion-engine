"""Xbox play reaches the trajectory under its own name, never as PlayStation."""

from datetime import UTC, datetime
from types import SimpleNamespace

from hyperion.models.xbox import XboxEvidence
from hyperion.profile.connected import ConnectedGame, ConnectedHistory, ConnectedProjection
from hyperion.profile.external import ExternalGameSource
from hyperion.profile.trajectory import (
    GameFacts,
    UnlockEvent,
    game_trajectory,
    valid_events,
)
from hyperion.profile.trajectory_sources import (
    connected_game_facts,
    xbox_game_keys,
    xbox_unlock_events,
)
from hyperion.profile.xbox_history import XboxProjection, merge_history, project_xbox

NOW = datetime(2026, 11, 5, tzinfo=UTC)
PLAYED = datetime(2022, 3, 28, tzinfo=UTC)


def achievement(title, entry, *, unlocked=True, at="2022-03-28T00:39:38+00:00", connection=None):
    return XboxEvidence(
        kind="achievement",
        source_key=f"{title}:{entry}",
        connection_id=connection,
        observed_at=NOW,
        data={
            "title_id": title,
            "name": f"Achievement {entry}",
            "description": "Do the thing",
            "unlocked": unlocked,
            "time_unlocked": at,
            "rarity": None,
        },
    )


def native(source_id, platform, keys, minutes=60.0):
    return ExternalGameSource(
        source_id=source_id,
        platform=platform,
        name=source_id,
        tags=(),
        facets=(),
        playtime_minutes=minutes,
        source_keys=keys,
        observed_at=NOW,
    )


def facts_for(*games, natives=()):
    projection = ConnectedProjection(history=ConnectedHistory(games=games, native_games=natives))
    feature = SimpleNamespace(name="Game", facets=(), hltb_main_hours=None)
    apps = {game.app_id: feature for game in games}
    return {f.game_key: f for f in connected_game_facts(projection, (), apps)}


def test_an_xbox_game_is_labelled_xbox_not_playstation():
    elden = ConnectedGame(1245620, 17009.0, PLAYED, NOW, ("xbox:1892245301",), (), 17009.0)
    facts = facts_for(elden)["app:1245620"]
    assert dict(facts.hours_by_source) == {"xbox": 17009.0 / 60}


def test_a_game_on_both_consoles_splits_its_hours_by_platform():
    both = ConnectedGame(10, 300.0, PLAYED, NOW, ("CUSA1_00", "xbox:7"), (), 120.0)
    assert dict(facts_for(both)["app:10"].hours_by_source) == {"psn": 3.0, "xbox": 2.0}


def test_native_titles_keep_their_platform():
    facts = facts_for(
        natives=(
            native("xbox:halo", "xbox", ("xbox:9",)),
            native("playstation:ratchet", "playstation", ("CUSA9_00",)),
        )
    )
    assert dict(facts["xbox:halo"].hours_by_source) == {"xbox": 1.0}
    assert dict(facts["playstation:ratchet"].hours_by_source) == {"psn": 1.0}


def test_merge_keeps_the_xbox_share_of_a_game_also_on_playstation():
    playstation = ConnectedGame(10, 180.0, PLAYED, NOW, ("CUSA1_00",))
    xbox = ConnectedGame(10, 120.0, PLAYED, NOW, ("xbox:7",), (), 120.0)
    merged = merge_history(ConnectedHistory(games=(playstation,)), XboxProjection(games=(xbox,)))
    assert merged.games[0].playtime_minutes == 300.0
    assert merged.games[0].xbox_minutes == 120.0


def test_consoles_sum_and_steam_takes_the_larger_side():
    facts = GameFacts(
        "app:1", 1, "G", (), None, {"psn": 3.0, "xbox": 2.0, "steam": 4.0}, None, None
    )
    assert game_trajectory(facts, (), (), (), as_of=NOW).hours_total == 5.0
    facts = GameFacts(
        "app:1", 1, "G", (), None, {"psn": 3.0, "xbox": 2.0, "steam": 9.0}, None, None
    )
    assert game_trajectory(facts, (), (), (), as_of=NOW).hours_total == 9.0
    facts = GameFacts("app:1", 1, "G", (), None, {"xbox": 0.0}, None, None)
    assert game_trajectory(facts, (), (), (), as_of=NOW).hours_total is None


def test_xbox_rows_become_events_and_a_full_defined_list():
    rows = [
        achievement("7", "1"),
        achievement("7", "2", unlocked=False, at=None),
        achievement("7", "3", at=None),  # earned, time quarantined
        achievement("99", "1"),  # a title the history does not hold
    ]
    events, defined = xbox_unlock_events(rows, {"7": "app:10"})
    assert [(e.source, e.game_key, e.entry) for e in events] == [("xbox", "app:10", "7:1")]
    assert len(defined) == 3 and {d.source for d in defined} == {"xbox"}
    assert [d.earned_undated for d in defined] == [False, False, True]
    facts = GameFacts("app:10", 10, "G", (), None, {"xbox": 5.0}, None, None)
    trajectory = game_trajectory(facts, events, defined, (), as_of=NOW)
    assert trajectory.earned_by_source == {"xbox": 2}
    assert trajectory.earn_ratio_by_source["xbox"] == 2 / 3


def test_the_same_achievement_on_two_identities_counts_once_at_its_earliest_unlock():
    rows = [
        achievement("7", "1", at="2021-01-01T00:00:00+00:00"),
        achievement("7", "1", at="2020-01-01T00:00:00+00:00"),
        achievement("7", "2", unlocked=False, at=None),
        achievement("7", "2", at="2021-06-01T00:00:00+00:00"),
    ]
    events, defined = xbox_unlock_events(rows, {"7": "app:10"})
    assert len(defined) == 2 and not any(d.earned_undated for d in defined)
    assert [e.at.year for e in events] == [2020, 2021]


def test_xbox_game_keys_cover_joined_and_native_titles():
    projection = ConnectedProjection(
        history=ConnectedHistory(
            games=(ConnectedGame(10, 1.0, None, NOW, ("CUSA1_00", "xbox:7"), (), 1.0),),
            native_games=(native("xbox:halo", "xbox", ("xbox:9",)),),
        )
    )
    assert xbox_game_keys(projection) == {"7": "app:10", "9": "xbox:halo"}


def test_xbox_360_unlocks_before_2009_are_kept_and_other_sources_still_floor():
    early = datetime(2007, 6, 1, tzinfo=UTC)
    events = [
        UnlockEvent("xbox", "app:1", early, None, None, None, (), "1"),
        UnlockEvent("psn", "app:1", early, None, None, None, (), "2"),
        UnlockEvent("steam", "app:1", early, None, None, None, (), "3"),
    ]
    kept, rejected = valid_events(events, NOW)
    assert [e.source for e in kept] == ["xbox"] and rejected == 2


def test_xbox_360_last_played_dates_a_title_with_no_timed_unlock():
    title = XboxEvidence(
        kind="title",
        source_key="7",
        observed_at=NOW,
        data={
            "name": "Old Game",
            "title_type": "Game",
            "last_unlock": None,
            "last_played": "2014-10-11T15:52:36+00:00",
        },
    )
    projected = project_xbox([title], [], [(10, "Old Game")])
    assert projected.games[0].last_played_at == datetime(2014, 10, 11, 15, 52, 36, tzinfo=UTC)


def test_a_game_whose_earned_achievements_are_all_undated_has_no_unlock_span():
    rows = [achievement("7", "1", at=None), achievement("7", "2", at=None)]
    events, defined = xbox_unlock_events(rows, {"7": "app:10"})
    facts = GameFacts("app:10", 10, "G", (), None, {"xbox": 5.0}, None, None)
    trajectory = game_trajectory(facts, events, defined, (), as_of=NOW)
    assert trajectory.earned_by_source == {"xbox": 2}
    assert dict(trajectory.unlock_span_days_by_source) == {}
