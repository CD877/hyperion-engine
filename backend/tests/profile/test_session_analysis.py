"""Unit tests for profile.session_analysis — behavioural trait inference."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hyperion.profile.session_analysis import (
    classify_completion_curve,
    cluster_sessions,
    compute_behavioural_traits,
)


def _t(y: int, m: int, d: int, h: int = 20, minute: int = 0) -> datetime:
    return datetime(y, m, d, h, minute, tzinfo=UTC)


class TestClusterSessions:
    def test_empty_events(self) -> None:
        assert cluster_sessions([]) == []

    def test_tight_cluster_becomes_one_session(self) -> None:
        events = [
            (1, _t(2024, 1, 1, 20, 0)),
            (1, _t(2024, 1, 1, 20, 45)),
            (1, _t(2024, 1, 1, 22, 10)),
        ]
        sessions = cluster_sessions(events)
        assert len(sessions) == 1
        assert sessions[0].unlocks == 3
        assert sessions[0].started_at == _t(2024, 1, 1, 20, 0)
        assert sessions[0].ended_at == _t(2024, 1, 1, 22, 10)

    def test_large_gap_splits_sessions(self) -> None:
        events = [
            (1, _t(2024, 1, 1, 20, 0)),
            (1, _t(2024, 1, 1, 20, 30)),
            (1, _t(2024, 1, 3, 19, 0)),  # 2-day gap
        ]
        sessions = cluster_sessions(events)
        assert len(sessions) == 2

    def test_different_games_never_merge(self) -> None:
        events = [
            (1, _t(2024, 1, 1, 20, 0)),
            (2, _t(2024, 1, 1, 20, 15)),  # 15 min later, different game
        ]
        sessions = cluster_sessions(events)
        assert len(sessions) == 2
        # One session per game
        assert {s.app_id for s in sessions} == {1, 2}

    def test_sessions_sorted_by_start(self) -> None:
        events = [
            (2, _t(2024, 1, 5, 20, 0)),  # later game
            (1, _t(2024, 1, 1, 20, 0)),  # earlier game
        ]
        sessions = cluster_sessions(events)
        assert sessions[0].started_at < sessions[1].started_at

    def test_single_event_burst_has_zero_observed_span(self) -> None:
        events = [(1, _t(2024, 1, 1, 20, 0))]
        sessions = cluster_sessions(events)
        assert len(sessions) == 1
        # The observed span is zero; no floor or inferred session duration.
        assert sessions[0].duration == timedelta(0)


class TestCompletionCurve:
    def test_early_unlocks_do_not_establish_completion(self) -> None:
        # 8 unlocks in first day, 1 unlock 30 days later — 80%+ in first quarter
        stamps = [_t(2024, 1, 1, 20, i * 5) for i in range(8)] + [_t(2024, 2, 1, 20, 0)]
        assert classify_completion_curve(stamps) == "unknown"

    def test_late_unlocks_do_not_establish_completion(self) -> None:
        # One unlock early, then 8 at the end
        stamps = [_t(2024, 1, 1, 20, 0)] + [_t(2024, 6, 1, 20, i * 5) for i in range(8)]
        assert classify_completion_curve(stamps) == "unknown"

    def test_uniform_unlocks_do_not_establish_completion(self) -> None:
        # Roughly uniform across 6 months
        stamps = [_t(2024, month, 15, 20, 0) for month in range(1, 7)]
        assert classify_completion_curve(stamps) == "unknown"

    def test_unlock_gap_does_not_establish_drop(self) -> None:
        # Unlocks cluster in January, then player kept playing until July
        # without unlocking anything — classic "gave up on achievements".
        stamps = [_t(2024, 1, 1, 20, i) for i in range(5)]
        last_played = _t(2024, 7, 1)
        assert classify_completion_curve(stamps, last_played=last_played) == "unknown"

    def test_few_events_returns_unknown(self) -> None:
        assert classify_completion_curve([_t(2024, 1, 1)]) == "unknown"
        assert classify_completion_curve([_t(2024, 1, 1), _t(2024, 1, 2)]) == "unknown"


class TestBehaviouralTraits:
    def test_empty_events(self) -> None:
        traits = compute_behavioural_traits([])
        assert traits.total_sessions == 0
        assert traits.binge_coefficient == 0.0
        assert traits.dominant_curve_shape == "unknown"

    def test_unlock_spans_do_not_establish_binge_behavior(self) -> None:
        # Three 5-hour sessions and ten 15-minute sessions: very spiky distribution
        sessions_events = []
        # Long binges — many unlocks across 5 hours each
        for day in range(3):
            for minute in range(0, 300, 10):
                sessions_events.append((1, _t(2024, 1, day + 1, 12, 0) + timedelta(minutes=minute)))
        # Short 15-min bursts on later days — 1 unlock each to hit the single-event floor
        for day in range(4, 14):
            sessions_events.append((2, _t(2024, 1, day, 20, 0)))

        traits = compute_behavioural_traits(sessions_events)
        assert traits.binge_coefficient == 0.0
        assert traits.observed_spans_seconds.count(0.0) == 10

    def test_steady_user_has_low_binge_coefficient(self) -> None:
        # Ten sessions of ~equal ~2h length
        sessions_events = []
        for day in range(1, 11):
            # 6 unlocks spaced 20 min apart = ~2h session
            for i in range(6):
                sessions_events.append((1, _t(2024, 2, day, 19, 0) + timedelta(minutes=20 * i)))

        traits = compute_behavioural_traits(sessions_events)
        assert traits.binge_coefficient < 0.3

    def test_no_achievement_velocity_without_measured_hours(self) -> None:
        events = [(1, _t(2024, 1, 1, 20, i * 5)) for i in range(6)]  # 6 in one session
        traits = compute_behavioural_traits(events)
        assert traits.achievement_velocity == 0
        assert traits.observed_spans_seconds == (1500.0,)

    def test_weekday_distribution_sums_to_one(self) -> None:
        events = [(1, _t(2024, 1, 1, 20, i * 5)) for i in range(4)]
        traits = compute_behavioural_traits(events)
        assert abs(sum(traits.weekday_distribution) - 1.0) < 1e-6

    def test_hour_distribution_sums_to_one(self) -> None:
        events = [(1, _t(2024, 1, 1, 20, i * 5)) for i in range(4)]
        traits = compute_behavioural_traits(events)
        assert abs(sum(traits.hour_distribution) - 1.0) < 1e-6

    def test_gap_does_not_propagate_drop(self) -> None:
        stamps = [_t(2024, 1, 1, 20, i * 5) for i in range(5)]
        events = [(1, s) for s in stamps]
        last_played = {1: _t(2024, 12, 31)}  # kept playing for almost a year after unlocks stopped

        traits = compute_behavioural_traits(events, last_played)
        assert traits.completion_curves == {}
        assert traits.chase_gaps_days == {}
        assert traits.dominant_curve_shape == "unknown"
