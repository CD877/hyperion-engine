"""Pure play-trajectory computations over fixed-date fixtures; no DB, no encoder."""

from datetime import UTC, datetime, timedelta

from hyperion.profile.trajectory import (
    DefinedAchievement,
    GameFacts,
    MeasuredPlay,
    UnlockEvent,
    game_trajectory,
    rarity_percentile,
    spearman,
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
