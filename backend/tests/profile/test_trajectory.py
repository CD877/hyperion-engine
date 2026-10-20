"""Pure play-trajectory computations over fixed-date fixtures; no DB, no encoder."""

from datetime import UTC, datetime, timedelta

import pytest

from hyperion.profile.trajectory import (
    ARCHETYPE_COPY,
    ARCHETYPES,
    DefinedAchievement,
    GameFacts,
    MeasuredPlay,
    UnlockEvent,
    game_trajectory,
    play_sequence,
    rarity_percentile,
    series_stem,
    spearman,
    trajectory_archetype,
    trajectory_observations,
    valid_events,
)

NOW = datetime(2026, 10, 19, tzinfo=UTC)
D = timedelta(days=1)


def ev(key, at, rate=None, source="steam", text=None):
    return UnlockEvent(source, key, at, rate, None, text)


def facts(key="app:1", **kw):
    base = dict(
        app_id=1,
        name="Game",
        facets=("traditional_2d_fighter",),
        hltb_main_hours=10.0,
        hours_by_source={"steam": 100.0},
        last_played=NOW,
        first_played=None,
    )
    return GameFacts(key, **{**base, **kw})


def test_rarity_percentile_rarest_is_zero():
    assert rarity_percentile(2.0, [2.0, 10.0, 50.0, 90.0]) == 0.0
    assert rarity_percentile(90.0, [2.0, 10.0, 50.0, 90.0]) == 75.0


def test_valid_events_rejects_future_naive_epoch_and_duplicates():
    kept, rejected = valid_events(
        [
            ev("app:1", NOW),
            ev("app:1", NOW),
            ev("app:1", NOW + D),
            ev("app:1", datetime(1970, 1, 1, tzinfo=UTC)),
            ev("app:1", NOW.replace(tzinfo=None)),
        ],
        NOW,
    )
    assert len(kept) == 1 and rejected == 4


def test_simultaneous_unlocks_of_different_entries_are_both_kept():
    # Civ V unlocked six achievements in the same second; they are six events, not one.
    a = UnlockEvent("steam", "app:1", NOW, 50.0, None, None, (), "ACH_A")
    b = UnlockEvent("steam", "app:1", NOW, 10.0, None, None, (), "ACH_B")
    kept, rejected = valid_events([a, b, a], NOW)
    assert len(kept) == 2 and rejected == 1


def test_front_loaded_fighter_numbers():
    # 9 of 10 achievements in 8 days, common first, last played 1992 days after the last one
    rates = [90, 80, 70, 60, 50, 40, 30, 20, 10, 5]
    events = [ev("app:1", NOW - 2000 * D + i * D, r) for i, r in enumerate(rates[:9])]
    defined = [DefinedAchievement("steam", "app:1", r) for r in rates]
    t = game_trajectory(facts(), events, defined, [], as_of=NOW)
    assert t.earn_ratio_by_source == {"steam": 0.9}
    assert t.unlock_span_days == 8 and t.tail_days == 1992
    assert t.rarity_rank_corr == -1.0 and t.depth_percentile == 10.0
    assert t.rare_early_share == 0.0 and t.hours_per_main == 10.0


def test_measured_sessions_come_only_from_provider_counts():
    m = MeasuredPlay("psn", "app:1", 31165, 309, NOW - 3000 * D, NOW, ())
    t = game_trajectory(facts(hours_by_source={"psn": 519.4}), [], [], [m], as_of=NOW)
    assert t.session_count == 309 and round(t.mean_session_minutes, 1) == 100.9
    t2 = game_trajectory(
        facts(),
        [ev("app:1", NOW - D), ev("app:1", NOW - D + timedelta(hours=1))],
        [],
        [],
        as_of=NOW,
    )
    assert t2.session_count is None and t2.mean_session_minutes is None


def test_zero_playtime_with_unlocks_leaves_hours_unknown():
    t = game_trajectory(
        facts(hours_by_source={"steam": 0.0}), [ev("app:1", NOW - D)], [], [], as_of=NOW
    )
    assert t.hours_total is None and t.hours_per_main is None


def test_two_sources_keep_ratios_apart_and_hours_max():
    events = [ev("app:1", NOW - 3 * D, 50, "steam"), ev("app:1", NOW - 2 * D, 50, "psn")]
    defined = [
        DefinedAchievement("steam", "app:1", 50),
        DefinedAchievement("steam", "app:1", 10),
        DefinedAchievement("psn", "app:1", 50),
    ]
    t = game_trajectory(
        facts(hours_by_source={"steam": 100.0, "psn": 227.0}), events, defined, [], as_of=NOW
    )
    assert t.earn_ratio_by_source == {"steam": 0.5, "psn": 1.0}
    assert t.hours_total == 227.0 and t.sources == ("psn", "steam")


def test_spearman_needs_five_points():
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) is None
    assert spearman([1, 2, 3, 4, 5], [5, 4, 3, 2, 1]) == -1.0


# --- archetypes (shapes from the spec, section 2.1) ---


def build(events, defined, hours=100.0, hltb=10.0, last_played=NOW, measured=()):
    return game_trajectory(
        facts(hours_by_source={"steam": hours}, hltb_main_hours=hltb, last_played=last_played),
        events,
        defined,
        list(measured),
        as_of=NOW,
    )


def test_tekken_shape_is_front_loaded_long_tail():
    rates = list(range(95, 5, -2))[:42]  # 42 defined
    events = [
        ev("app:1", NOW - 1947 * D + timedelta(hours=8 * i), r) for i, r in enumerate(rates[:38])
    ]
    call = trajectory_archetype(
        build(events, [DefinedAchievement("steam", "app:1", r) for r in rates], hours=124.8)
    )
    assert call.label == "front_loaded_long_tail"
    assert call.fired["tail_days"] >= 180 and call.fired["unlock_span_days"] <= 60


def test_telltale_shape_is_linear_paced():
    rates = [90 - i for i in range(48)]
    events = [
        ev("app:1", NOW - 353 * D + (i // 8) * 60 * D + timedelta(minutes=10 * (i % 8)), rates[i])
        for i in range(47)
    ]
    call = trajectory_archetype(
        build(
            events,
            [DefinedAchievement("steam", "app:1", r) for r in rates],
            hours=20.0,
            hltb=12.0,
            last_played=NOW - 1 * D,
        )
    )
    assert call.label == "linear_paced"


def test_civ_vi_shape_is_return_deepening():
    launch = [
        ev("app:1", NOW - 2500 * D + i * D, r) for i, r in enumerate([74, 73, 69, 64, 60, 49])
    ]
    comeback = [ev("app:1", NOW - 300 * D + i * D, r) for i, r in enumerate([8, 7, 4, 3, 2, 10])]
    defined = [DefinedAchievement("steam", "app:1", i * 100 / 320) for i in range(1, 321)]
    call = trajectory_archetype(build(launch + comeback, defined, hours=732.6, hltb=None))
    assert call.label == "return_deepening"


def test_bg3_shape_is_slow_burn():
    rates = [60 - i for i in range(54)]
    events = [ev("app:1", NOW - 280 * D + i * 14 * D, rates[i]) for i in range(20)]
    call = trajectory_archetype(
        build(
            events,
            [DefinedAchievement("steam", "app:1", r) for r in rates],
            hours=427.0,
            hltb=73.0,
        )
    )
    assert call.label == "slow_burn"


def test_single_touch_requires_known_low_hours():
    t = build([ev("app:1", NOW - D)], [DefinedAchievement("steam", "app:1", 50)], hours=1.0)
    assert trajectory_archetype(t).label == "single_touch"
    unknown_hours = build(
        [ev("app:1", NOW - D)], [DefinedAchievement("steam", "app:1", 50)], hours=0.0
    )
    assert trajectory_archetype(unknown_hours).label == "unknown"


def test_no_forbidden_archetype_names():
    assert not {"dropped", "bounced", "abandoned"} & set(ARCHETYPES)


def test_front_loaded_uses_per_source_span_and_defined_floor():
    # Tekken 7: the Steam list done in two weeks, PSN trophies trickling in years later.
    rates = list(range(95, 5, -2))[:42]
    steam = [
        ev("app:1", NOW - 1947 * D + timedelta(hours=8 * i), r) for i, r in enumerate(rates[:38])
    ]
    psn = [ev("app:1", NOW - 1500 * D + i * 140 * D, 50, "psn") for i in range(8)]
    defined = [DefinedAchievement("steam", "app:1", r) for r in rates]
    defined += [DefinedAchievement("psn", "app:1", 50)] * 43
    t = game_trajectory(
        facts(hours_by_source={"steam": 124.8, "psn": 20.0}), steam + psn, defined, [], as_of=NOW
    )
    call = trajectory_archetype(t)
    assert call.label == "front_loaded_long_tail"
    assert call.fired["source"] == "steam" and call.fired["unlock_span_days"] <= 14
    # Borderless Gaming: one of two achievements on a utility is not a finished list.
    tool = build(
        [ev("app:1", NOW - 369 * D)], [DefinedAchievement("steam", "app:1", 50)] * 2, 190.6
    )
    assert trajectory_archetype(tool).label == "unknown"


def test_street_fighter_v_shape_front_loaded_within_150_days():
    rates = [90 - i for i in range(45)]
    events = [ev("app:1", NOW - 907 * D + i * 3.5 * D, rates[i]) for i in range(39)]  # 133 days
    call = trajectory_archetype(
        build(events, [DefinedAchievement("steam", "app:1", r) for r in rates], 243.2, 3.0)
    )
    assert call.label == "front_loaded_long_tail"


def test_linear_paced_allows_same_day_sittings():
    # Walking Dead S2: eleven sittings, four of them a week or more apart, some same-day.
    offsets = [0, 7, 32, 39, 39.5, 40, 49, 52, 57, 57.5, 58]
    rates = [90 - i for i in range(44)]
    events = [
        ev("app:1", NOW - 353 * D + offset * D + timedelta(minutes=10 * j), rates[b * 4 + j])
        for b, offset in enumerate(offsets)
        for j in range(4)
    ]
    last_played = max(e.at for e in events)
    call = trajectory_archetype(
        build(
            events,
            [DefinedAchievement("steam", "app:1", r) for r in rates],
            23.9,
            None,
            last_played=last_played,
        )
    )
    assert call.label == "linear_paced"


# --- cross-game sequence ---


@pytest.mark.parametrize(
    ("name", "stem"),
    [
        ("Resident Evil 0", "resident evil"),
        ("Resident Evil Revelations 2", "resident evil"),
        ("Resident Evil 7 Biohazard", "resident evil"),
        ("Ultra Street Fighter IV", "street fighter"),
        ("Street Fighter 6", "street fighter"),
        ("The Walking Dead: Season Two", "walking dead"),
        ("Game of Thrones - A Telltale Games Series", "game thrones"),
        ("FINAL FANTASY X/X-2 HD Remaster", "final fantasy"),
        ("Sid Meier’s Civilization VI", "sid meier"),
        ("Bastion", "bastion"),
        ("Marvel's Spider-Man 2", "marvel spider"),
    ],
)
def test_series_stem(name, stem):
    assert series_stem(name) == stem


def test_resident_evil_run_and_timeline():
    names = [
        "Resident Evil 0",
        "Resident Evil Revelations",
        "Resident Evil 5",
        "Resident Evil Revelations 2",
        "Resident Evil 7 Biohazard",
        "Bastion",
    ]
    starts = [
        NOW - 3700 * D,
        NOW - 3650 * D,
        NOW - 3630 * D,
        NOW - 3615 * D,
        NOW - 3530 * D,
        NOW - 3510 * D,
    ]
    ts = [
        game_trajectory(
            facts(f"app:{i}", app_id=i, name=n),
            [ev(f"app:{i}", s, 50)],
            [DefinedAchievement("steam", f"app:{i}", 50)],
            [],
            as_of=NOW,
        )
        for i, (n, s) in enumerate(zip(names, starts, strict=True))
    ]
    seq = play_sequence(ts)
    assert [r.stem for r in seq.franchise_runs] == ["resident evil"]
    assert len(seq.franchise_runs[0].game_keys) == 5
    assert seq.gap_days[0] == 0 and seq.gap_days[1] == 50
    assert sum(seq.first_plays_by_year_source.values()) == 6
    assert all(src == "steam" for _, src in seq.first_plays_by_year_source)


def test_run_breaks_after_a_year():
    ts = [
        game_trajectory(
            facts(f"app:{i}", app_id=i, name=f"Final Fantasy {i}"),
            [ev(f"app:{i}", NOW - gap * D, 50)],
            [],
            [],
            as_of=NOW,
        )
        for i, gap in enumerate([3000, 2900, 1000])
    ]
    assert [len(r.game_keys) for r in play_sequence(ts).franchise_runs] == [2]


def test_cross_platform_game_is_one_new_game_under_its_first_platform():
    # Tekken 7: the Steam list in 2017, PSN trophies from 2021. One new game, started on
    # Steam in 2017; never a new PlayStation game of 2017.
    steam = [ev("app:1", datetime(2017, 6, 3, tzinfo=UTC), 50, "steam")]
    psn = [ev("app:1", datetime(2021, 2, 1, tzinfo=UTC), 50, "psn")]
    t = game_trajectory(
        facts(hours_by_source={"steam": 100.0, "psn": 20.0}), steam + psn, [], [], as_of=NOW
    )
    assert t.first_play_by_source == {
        "steam": datetime(2017, 6, 3, tzinfo=UTC),
        "psn": datetime(2021, 2, 1, tzinfo=UTC),
    }
    assert dict(play_sequence([t]).first_plays_by_year_source) == {(2017, "steam"): 1}
    # Provider first-played counts for its own source: PSN measured 2018 precedes a 2019 unlock.
    m = MeasuredPlay("psn", "app:2", 600, 4, datetime(2018, 5, 1, tzinfo=UTC), NOW, ())
    t2 = game_trajectory(
        facts("app:2", app_id=2, hours_by_source={"steam": 3.0, "psn": 10.0}),
        [ev("app:2", datetime(2019, 1, 1, tzinfo=UTC), 50, "steam")],
        [],
        [m],
        as_of=NOW,
    )
    assert t2.first_play_by_source["psn"] == datetime(2018, 5, 1, tzinfo=UTC)
    assert dict(play_sequence([t2]).first_plays_by_year_source) == {(2018, "psn"): 1}


# --- player-level observations ---


def observations_by_id(refs):
    return {r.evidence_id: r for r in refs}


def test_measured_and_window_observations():
    m = MeasuredPlay("psn", "app:1", 31165, 309, NOW - 3000 * D, NOW, ())
    t = game_trajectory(facts(hours_by_source={"psn": 519.4}), [], [], [m], as_of=NOW)
    refs = observations_by_id(
        trajectory_observations(
            [t],
            {t.game_key: trajectory_archetype(t)},
            play_sequence([t]),
            as_of=NOW,
            steam_windows=[(NOW - 2 * D, NOW - D, 90)],
            window_history_days=12,
            rejected_events=0,
            unmapped_trophy_events=0,
        )
    )
    assert refs["measured_mean_session_minutes"].detail["value"] == 100.9
    assert refs["measured_mean_session_minutes"].detail["source_class"] == "measured"
    assert refs["measured_session_count"].detail["value"] == 309
    assert refs["steam_play_windows"].detail["value"] is None
    assert "Fewer than 30 days of sync history" in refs["steam_play_windows"].detail["limitations"]
    assert refs["adoption_days_since_release"].detail["value"] is None


def test_window_median_after_thirty_days():
    refs = observations_by_id(
        trajectory_observations(
            [],
            {},
            play_sequence([]),
            as_of=NOW,
            steam_windows=[
                (NOW - 3 * D, NOW - 2 * D, 30),
                (NOW - 2 * D, NOW - D, 90),
                (NOW - D, NOW, 60),
            ],
            window_history_days=45,
            rejected_events=0,
            unmapped_trophy_events=0,
        )
    )
    assert refs["steam_play_windows"].detail["value"] == 3
    assert refs["steam_play_window_median_minutes"].detail["value"] == 60


def test_archetype_mix_and_franchise_run_observations():
    rates = list(range(95, 5, -2))[:42]

    def fighter(i):
        events = [
            ev(f"app:{i}", NOW - 1947 * D + timedelta(hours=8 * j), r)
            for j, r in enumerate(rates[:38])
        ]
        return game_trajectory(
            facts(
                f"app:{i}", app_id=i, name=f"Street Fighter {i}", hours_by_source={"steam": 124.8}
            ),
            events,
            [DefinedAchievement("steam", f"app:{i}", r) for r in rates],
            [],
            as_of=NOW,
        )

    ts = [fighter(1), fighter(2)]
    calls = {t.game_key: trajectory_archetype(t) for t in ts}
    refs = observations_by_id(
        trajectory_observations(
            ts,
            calls,
            play_sequence(ts),
            as_of=NOW,
            steam_windows=[],
            window_history_days=None,
            rejected_events=0,
            unmapped_trophy_events=0,
        )
    )
    mix = refs["archetype_mix:traditional_2d_fighter:front_loaded_long_tail"]
    assert mix.detail["value"] == 2
    assert refs["archetype_mix:all:front_loaded_long_tail"].detail["value"] == 2
    assert refs["archetype_games_classified"].detail["value"] == 2
    assert refs["franchise_run:1"].detail["value"] == 2 and refs["franchise_run:1"].app_ids == (
        1,
        2,
    )
    assert ARCHETYPE_COPY["front_loaded_long_tail"] in mix.detail["label"]


def test_mode_lift_needs_ten_defined_and_text():
    from dataclasses import replace

    defined = [DefinedAchievement("psn", "app:1", 50)] * 12
    # Adapters (Task 7) set event.labels; here they are set directly.
    labelled = [
        replace(
            ev("app:1", NOW - i * D, 50, "psn", "Win a ranked match"),
            labels=("online-competitive",),
        )
        for i in range(6)
    ]
    t = game_trajectory(facts(), labelled, defined, [], as_of=NOW)
    refs = observations_by_id(
        trajectory_observations(
            [t],
            {t.game_key: trajectory_archetype(t)},
            play_sequence([t]),
            as_of=NOW,
            steam_windows=[],
            window_history_days=None,
            rejected_events=0,
            unmapped_trophy_events=0,
            defined_labels={"app:1": {"online-competitive": 3}},
        )
    )
    # earned share 6/6 vs defined share 3/12
    assert refs["mode_lift:online-competitive"].detail["value"] == 4.0
