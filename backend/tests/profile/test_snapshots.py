"""Unit tests for snapshot analytics (pure functions; no DB)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from hyperion.profile.snapshots import (
    Snapshot,
    SnapshotDiff,
    bucket_diffs_by_week,
    compute_diffs,
    coverage_weeks,
    recent_playtime_emphasis,
)


def _at(date: str) -> datetime:
    """Helper: parse '2026-04-25T12:00' as UTC datetime."""
    return datetime.fromisoformat(date).replace(tzinfo=UTC)


class TestComputeDiffs:
    def test_empty_input(self) -> None:
        assert compute_diffs([]) == []

    def test_single_snapshot_emits_no_diff(self) -> None:
        # Need at least two points to make a difference.
        snaps = [Snapshot(app_id=42, snapshot_at=_at("2026-04-20T00:00"), playtime_forever=100)]
        assert compute_diffs(snaps) == []

    def test_consecutive_pair_emits_one_diff(self) -> None:
        snaps = [
            Snapshot(app_id=42, snapshot_at=_at("2026-04-20T00:00"), playtime_forever=100),
            Snapshot(app_id=42, snapshot_at=_at("2026-04-27T00:00"), playtime_forever=160),
        ]
        diffs = compute_diffs(snaps)
        assert diffs == [
            SnapshotDiff(
                app_id=42,
                from_time=_at("2026-04-20T00:00"),
                to_time=_at("2026-04-27T00:00"),
                delta_minutes=60,
            )
        ]

    def test_groups_by_app_id_then_orders_within(self) -> None:
        # Two apps interleaved chronologically; each should produce one diff
        # using its own pairwise sort, regardless of input ordering.
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-04-27"), playtime_forever=150),
            Snapshot(app_id=2, snapshot_at=_at("2026-04-20"), playtime_forever=80),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-20"), playtime_forever=100),
            Snapshot(app_id=2, snapshot_at=_at("2026-04-27"), playtime_forever=100),
        ]
        diffs = compute_diffs(snaps)
        deltas = {d.app_id: d.delta_minutes for d in diffs}
        assert deltas == {1: 50, 2: 20}

    def test_zero_delta_dropped(self) -> None:
        # User didn't play — no signal worth carrying.
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-04-20"), playtime_forever=100),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-27"), playtime_forever=100),
        ]
        assert compute_diffs(snaps) == []

    def test_negative_delta_clamps_to_zero_and_drops(self) -> None:
        # Family-share revoke or Steam data hiccup. Clamped to 0, then
        # dropped by the zero-delta filter — defensive, never propagates.
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-04-20"), playtime_forever=100),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-27"), playtime_forever=80),
        ]
        assert compute_diffs(snaps) == []

    def test_multiple_diffs_per_app(self) -> None:
        # Three snapshots → two diffs for the same app.
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-04-20"), playtime_forever=100),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-27"), playtime_forever=160),
            Snapshot(app_id=1, snapshot_at=_at("2026-05-04"), playtime_forever=200),
        ]
        diffs = compute_diffs(snaps)
        assert [d.delta_minutes for d in diffs] == [60, 40]


class TestBucketDiffsByWeek:
    def test_empty_input(self) -> None:
        assert bucket_diffs_by_week([]) == []

    def test_single_diff_lands_in_to_time_week(self) -> None:
        # 2026-04-27 (Mon) is ISO 2026-W18. The to_time, not the from_time,
        # decides the bucket.
        diff = SnapshotDiff(
            app_id=1,
            from_time=_at("2026-04-20"),
            to_time=_at("2026-04-27"),
            delta_minutes=60,
        )
        buckets = bucket_diffs_by_week([diff])
        assert len(buckets) == 1
        assert buckets[0].iso_year_week == (2026, 18)
        assert buckets[0].playtime_minutes == {1: 60}

    def test_multiple_apps_same_week_aggregate(self) -> None:
        # Two apps, same to_time-week, sum independently per-app.
        diffs = [
            SnapshotDiff(
                app_id=1,
                from_time=_at("2026-04-20"),
                to_time=_at("2026-04-27"),
                delta_minutes=60,
            ),
            SnapshotDiff(
                app_id=2,
                from_time=_at("2026-04-20"),
                to_time=_at("2026-04-27"),
                delta_minutes=30,
            ),
        ]
        buckets = bucket_diffs_by_week(diffs)
        assert len(buckets) == 1
        assert buckets[0].playtime_minutes == {1: 60, 2: 30}

    def test_same_app_two_diffs_same_week_sum(self) -> None:
        # Two snapshots within one week (user ran `just snapshot` twice);
        # both diffs land in the same bucket, deltas add.
        diffs = [
            SnapshotDiff(
                app_id=1,
                from_time=_at("2026-04-27T08:00"),
                to_time=_at("2026-04-29T08:00"),
                delta_minutes=20,
            ),
            SnapshotDiff(
                app_id=1,
                from_time=_at("2026-04-29T08:00"),
                to_time=_at("2026-05-01T08:00"),
                delta_minutes=15,
            ),
        ]
        buckets = bucket_diffs_by_week(diffs)
        assert len(buckets) == 1
        assert buckets[0].playtime_minutes == {1: 35}

    def test_chronologically_sorted(self) -> None:
        # Two diffs in different weeks; output ordered by week_start.
        diffs = [
            SnapshotDiff(
                app_id=1,
                from_time=_at("2026-05-04"),
                to_time=_at("2026-05-11"),
                delta_minutes=20,
            ),
            SnapshotDiff(
                app_id=1,
                from_time=_at("2026-04-20"),
                to_time=_at("2026-04-27"),
                delta_minutes=60,
            ),
        ]
        buckets = bucket_diffs_by_week(diffs)
        assert [b.iso_year_week for b in buckets] == [(2026, 18), (2026, 20)]
        # week_start is Monday 00:00 UTC of that ISO week.
        assert buckets[0].week_start == _at("2026-04-27T00:00")
        assert buckets[0].week_start.tzinfo is UTC

    def test_year_boundary_buckets_distinct(self) -> None:
        # ISO week-52 of 2025 and week-1 of 2026 are different identities.
        diffs = [
            SnapshotDiff(
                app_id=1,
                from_time=_at("2025-12-22"),
                to_time=_at("2025-12-26"),
                delta_minutes=10,
            ),
            SnapshotDiff(
                app_id=1,
                from_time=_at("2025-12-29"),
                to_time=_at("2026-01-02"),
                delta_minutes=5,
            ),
        ]
        buckets = bucket_diffs_by_week(diffs)
        assert {b.iso_year_week for b in buckets} == {(2025, 52), (2026, 1)}


class TestRecentPlaytimeEmphasis:
    def test_empty_snapshots(self) -> None:
        assert recent_playtime_emphasis([], now=_at("2026-04-27"), weeks=4) == {}

    def test_within_window_counted(self) -> None:
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-04-20"), playtime_forever=100),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-27"), playtime_forever=160),
        ]
        out = recent_playtime_emphasis(snaps, now=_at("2026-04-28"), weeks=4)
        assert out == {1: 60}

    def test_outside_window_dropped(self) -> None:
        # Diff to_time is well before the 4-week cutoff.
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-01-01"), playtime_forever=100),
            Snapshot(app_id=1, snapshot_at=_at("2026-01-08"), playtime_forever=160),
        ]
        out = recent_playtime_emphasis(snaps, now=_at("2026-04-28"), weeks=4)
        assert out == {}

    def test_only_recent_window_partial(self) -> None:
        # Three diffs for one app spanning the cutoff:
        #   01-01 → 01-08 (Δ=60, to_time outside 4-week window — drop)
        #   01-08 → 04-20 (Δ=40, to_time inside — count)
        #   04-20 → 04-25 (Δ=40, to_time inside — count)
        # 4-week cutoff from 2026-04-28 = 2026-03-31; both later to_times pass.
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-01-01"), playtime_forever=100),
            Snapshot(app_id=1, snapshot_at=_at("2026-01-08"), playtime_forever=160),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-20"), playtime_forever=200),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-25"), playtime_forever=240),
        ]
        out = recent_playtime_emphasis(snaps, now=_at("2026-04-28"), weeks=4)
        assert out == {1: 80}


class TestCoverageWeeks:
    def test_empty(self) -> None:
        assert coverage_weeks([]) == 0.0

    def test_single_snapshot_zero_span(self) -> None:
        snaps = [Snapshot(app_id=1, snapshot_at=_at("2026-04-20"), playtime_forever=100)]
        assert coverage_weeks(snaps) == 0.0

    def test_two_weeks_apart(self) -> None:
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-04-13"), playtime_forever=100),
            Snapshot(app_id=1, snapshot_at=_at("2026-04-27"), playtime_forever=150),
        ]
        assert coverage_weeks(snaps) == pytest.approx(2.0)

    def test_uses_full_range_across_apps(self) -> None:
        # Min and max span across all apps, not within one app's history.
        snaps = [
            Snapshot(app_id=1, snapshot_at=_at("2026-04-13"), playtime_forever=100),
            Snapshot(app_id=2, snapshot_at=_at("2026-04-27"), playtime_forever=200),
        ]
        assert coverage_weeks(snaps) == pytest.approx(2.0)
