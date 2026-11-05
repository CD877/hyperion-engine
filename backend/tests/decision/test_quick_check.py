"""Quick-check candidates are chosen from observations and only ever asked about."""

import importlib.util
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from hyperion.decision import quick_check
from hyperion.decision.quick_check import (
    Flagged,
    ask_order,
    barely_started,
    choose,
    classify_answer,
    flagged_from_evidence,
    looks_like_not_a_game,
    tally,
)
from hyperion.preferences.contracts import UserGameState
from hyperion.profile.trajectory import (
    GameFacts,
    game_trajectory,
    trajectory_archetype,
    trajectory_ref,
)

NOW = datetime(2026, 11, 5, tzinfo=UTC)
LONG_AGO = NOW - timedelta(days=200)


def ref(app=10, *, hours=None, last_played=LONG_AGO, hltb=None, hours_by_source=None, name="Game"):
    """A real `game_trajectory` ref, the snapshot's own shape."""
    by_source = {"steam": hours} if hours_by_source is None else hours_by_source
    facts = GameFacts(f"app:{app}", app, name, (), hltb, by_source, last_played, None)
    t = game_trajectory(facts, [], [], [], as_of=NOW)
    return trajectory_ref(t, trajectory_archetype(t))


def flagged(*refs):
    return flagged_from_evidence(refs, NOW)


def test_little_play_and_long_idle_is_flagged():
    [one] = flagged(ref(10, hours=1.5, name="Chrono"))
    assert (one.app_id, one.name, one.hours, one.last_played) == (10, "Chrono", 1.5, LONG_AGO)


def test_exactly_two_hours_and_ninety_days_still_flag():
    assert flagged(ref(10, hours=2.0, last_played=NOW - timedelta(days=90)))
    assert not flagged(ref(10, hours=2.01))
    assert not flagged(ref(10, hours=1.0, last_played=NOW - timedelta(days=89)))


def test_a_completion_record_or_an_uncertain_join_never_flags():
    plain = ref(10, hours=1.0)
    assert flagged(plain)
    assert (
        plain.detail["has_completion_record"] is False and plain.detail["uncertain_join"] is False
    )
    for field in ("has_completion_record", "uncertain_join"):
        assert not flagged(replace(plain, detail={**plain.detail, field: True}))


def test_zero_and_unknown_hours_never_flag():
    assert not flagged(ref(10, hours=0.0))  # unplayed is a different state
    assert not flagged(ref(11, hours_by_source={}))  # unknown
    assert not flagged(ref(12, hours=None, hours_by_source={"steam": 0.0}))


def test_unknown_last_played_never_flags():
    assert not flagged(ref(10, hours=1.0, last_played=None))


def test_a_short_game_is_not_flagged_for_being_short():
    assert not flagged(ref(10, hours=1.0, hltb=2.0))  # half its main length
    assert not flagged(ref(11, hours=1.0, hltb=1.5))
    assert flagged(ref(12, hours=1.0, hltb=2.5))  # well under half
    assert flagged(ref(13, hours=1.0, hltb=None))  # HLTB unknown does not block


def test_a_game_with_hours_on_another_platform_merges_above_the_cap():
    # FINAL FANTASY VII: minutes on Steam, forty hours on PlayStation.
    assert not flagged(ref(10, hours_by_source={"steam": 0.1, "psn": 40.0}))
    # The larger of Steam and the consoles, never their sum: PC telemetry repeats Steam.
    [one] = flagged(ref(11, hours_by_source={"steam": 1.2, "psn": 1.1}))
    assert one.hours == 1.2


def test_an_xbox_title_with_absent_minutes_played_is_not_flagged():
    # Absent MinutesPlayed stays 0.0 and hours_total reads zero as unknown.
    assert not flagged(ref(10, hours_by_source={"xbox": 0.0}))


def test_rows_without_a_catalog_identity_or_other_kinds_are_ignored():
    native = ref(10, hours=1.0)
    assert native.detail["app_id"] == 10
    detail = dict(native.detail, app_id=None)
    assert barely_started(detail, NOW) is None
    assert barely_started({}, NOW) is None
    assert barely_started(dict(native.detail, last_played_at="not a date"), NOW) is None
    assert barely_started(dict(native.detail, last_played_at="2026-01-01T00:00:00"), NOW) is None
    other = replace(native, kind="observed_play")
    assert flagged_from_evidence([other], NOW) == []


@pytest.mark.parametrize(
    "name",
    [
        "Street Fighter V NEW CFN Beta",
        "Some Game Demo",
        "Some Game: Playtest",
        "Valheim Dedicated Server",
        "Some Mod-Tools Editor",
        "Source SDK Base 2013",
        "Unigine Heaven Benchmark",
        "Level Editor",
        "KINGDOM HEARTS III + Re Mind (DLC)",
    ],
)
def test_betas_demos_servers_and_tools_are_recognised_by_name(name):
    assert looks_like_not_a_game(name, {})


@pytest.mark.parametrize("name", ["Betaville", "Demon's Souls", "Serverless", "Final Fantasy VII"])
def test_ordinary_names_are_not_mistaken(name):
    assert not looks_like_not_a_game(name, {})


def test_software_tags_mark_a_tool():
    assert looks_like_not_a_game("Borderless Gaming", {"Utilities": 90, "Software": 80})
    assert not looks_like_not_a_game("Borderless Gaming", {"Action": 90})


def pool(*apps):
    return [Flagged(a, f"g{a}", 1.0, LONG_AGO) for a in apps]


def rules(**changes):
    base = dict(
        answered=(),
        picked=(),
        catalog={a: (f"Catalog {a}", {}) for a in range(1, 40)},
    )
    base.update(changes)
    return base


def asked(steam_id, flagged_games, **changes):
    return [f.app_id for f in choose(steam_id, flagged_games, **rules(**changes))]


def test_each_request_time_rule_removes_the_game():
    games = pool(1, 2, 3, 4, 5, 6, 7)
    assert asked(101, games, limit=7) and len(asked(101, games, limit=7)) == 7
    for rule in ("answered", "picked"):
        kept = asked(101, games, limit=7, **{rule: [3]})
        assert 3 not in kept and len(kept) == 6, rule


def test_a_game_outside_the_catalog_or_that_looks_like_a_tool_is_not_asked():
    games = pool(1, 2, 3)
    catalog = {1: ("Chrono Trigger", {}), 2: ("Some Beta", {}), 3: ("Mod Utility", {"Software": 1})}
    assert asked(101, games, limit=9, catalog=catalog) == [1]
    assert asked(101, pool(1, 99), limit=9, catalog=catalog) == [1]


def test_at_most_three_are_asked_by_default():
    assert len(asked(101, pool(*range(1, 15)))) == 3
    assert len(quick_check.choose(101, pool(*range(1, 15)), **rules())) == 3


def test_the_catalog_name_replaces_the_snapshot_name():
    [one] = choose(101, [Flagged(5, "5", 1.0, LONG_AGO)], **rules(catalog={5: ("Doom", {})}))
    assert one.name == "Doom"


def test_the_three_asked_are_stable_across_reloads_and_follow_the_account():
    games = pool(*range(1, 15))
    first = asked(101, games)
    assert first == asked(101, list(reversed(games)))
    assert first == asked(101, games)
    assert first != asked(202, games)
    # Answering one promotes the next in the same fixed order.
    after = asked(101, games, answered=[first[0]])
    assert after[:2] == first[1:] and len(after) == 3


def test_the_order_is_hashed_not_sorted_by_hours_or_app_id():
    order = ask_order(101, range(1, 40))
    assert order != sorted(order)
    assert sorted(order) == list(range(1, 40))


ANSWER_STATES = {
    "still_want_to_play": UserGameState(1, note="Quick check: want to play"),
    "skipped": UserGameState(2, note="Quick check: skipped"),
    "played_elsewhere": UserGameState(3, status="played_elsewhere"),
    "finished": UserGameState(4, status="completed"),
    "not_really_a_game": UserGameState(5, excluded=True),
    "not_for_me": UserGameState(6, enjoyment="not_for_me"),
}


def test_every_answer_reads_back_as_itself():
    for label, state in ANSWER_STATES.items():
        assert classify_answer(state) == label
    assert classify_answer(UserGameState(7, status="playing")) == "other"
    assert classify_answer(UserGameState(8, note="something else")) == "other"


def test_the_tally_counts_flagged_answered_mix_and_false_positives():
    states = {s.app_id: s for s in ANSWER_STATES.values()}
    states[99] = UserGameState(99, status="completed")  # answered, but never flagged
    counts = tally(range(1, 11), states)
    assert counts["flagged"] == 10 and counts["answered"] == 6 and counts["unanswered"] == 4
    assert counts["response_rate"] == 0.6
    assert counts["answers"] == {
        "not_for_me": 1,
        "not_really_a_game": 1,
        "finished": 1,
        "played_elsewhere": 1,
        "still_want_to_play": 1,
        "skipped": 1,
        "other": 0,
    }
    assert counts["false_positives"] == {
        "played_elsewhere": 1,
        "finished": 1,
        "not_really_a_game": 1,
    }
    assert counts["false_positive_share"] == 0.5


def test_an_empty_tally_has_no_rates():
    counts = tally([], {})
    assert counts["response_rate"] is None and counts["false_positive_share"] is None


def test_the_script_report_lists_each_flagged_game_with_its_answer():
    path = Path(__file__).resolve().parents[2] / "scripts/quick_check_tally.py"
    spec = importlib.util.spec_from_file_location("quick_check_tally", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    games = [Flagged(1, "Chrono Trigger", 1.0, LONG_AGO), Flagged(2, "Doom", 1.5, LONG_AGO)]
    report = module.tally_report(games, {2: UserGameState(2, status="played_elsewhere")}, NOW)
    assert "flagged: 2" in report and "response rate: 50%" in report
    assert "false-positive share of answers: 100%" in report
    assert "Chrono Trigger" in report and "played_elsewhere" in report


def test_the_builder_records_completion_and_uncertain_joins_on_the_trajectory():
    from hyperion.models.catalog_game import CatalogGame
    from hyperion.models.owned_game import OwnedGame
    from hyperion.preferences.contracts import PreferencesOut
    from hyperion.profile.builder import build_profile_from_data
    from hyperion.profile.trajectory_sources import TrajectoryInputs

    games = [
        OwnedGame(app_id=i, playtime_forever=60, rtime_last_played=LONG_AGO, updated_at=NOW)
        for i in (1, 2, 3)
    ]
    catalog = [
        CatalogGame(app_id=i, name=f"Game {i}", tags={"Action": 10}, positive=100, negative=0)
        for i in (1, 2, 3)
    ]
    result = build_profile_from_data(
        1,
        games,
        [],
        catalog,
        [],
        as_of=NOW,
        declared_inputs=PreferencesOut(),
        expected_encoder_version=None,
        current_owned_app_ids=None,
        tag_idf={},
        trajectory_inputs=TrajectoryInputs(
            completion_app_ids=frozenset({1}), uncertain_app_ids=frozenset({2})
        ),
    )
    found = flagged_from_evidence(result.profile.evidence, NOW)
    assert [f.app_id for f in found] == [3]
    by_app = {
        r.detail["app_id"]: r.detail for r in result.profile.evidence if r.kind == "game_trajectory"
    }
    assert by_app[1]["has_completion_record"] is True and by_app[1]["uncertain_join"] is False
    assert by_app[2]["uncertain_join"] is True and by_app[2]["has_completion_record"] is False
