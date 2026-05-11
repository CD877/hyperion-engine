"""Snapshot-based playtime analytics.

`playtime_snapshots` accumulates one row per (steam_id, app_id, snapshot_at)
on every Steam ingestion (see `ingestion/store.py`). Each row carries
`playtime_forever` at the time of capture. Diffing consecutive snapshots
for the same (steam_id, app_id) reveals how much was actually played
*between* those captures — the only retrospective per-game weekly signal
we have for non-achievement games.

Design choices:

- **Pure-function core.** All transformations operate on lists of `Snapshot`
  dataclasses, not on DB rows. Tests use synthetic fixtures; no Postgres
  required. The thin DB-fetch helpers live in this module but call into the
  pure functions for any aggregation.

- **Snapshots may not be evenly spaced.** Users will run `just snapshot`
  irregularly — weekly nominally, sometimes daily, sometimes monthly. The
  diff layer doesn't try to align to calendar weeks; it just produces
  consecutive-pair deltas. A separate bucketing helper aggregates those
  deltas into ISO-week buckets when callers want a calendar view.

- **Decreasing playtime is a data error, not a feature.** Steam's
  `playtime_forever` is monotonic, so a negative diff means the user
  re-imported a different library or Steam returned bad data. We clamp
  to zero with a debug log rather than letting bad data propagate.

- **No PlayerProfile integration yet.** The user has 1 snapshot to date —
  the analytical layer can't produce useful output until ~3+ snapshots
  accumulate. We ship the analytics now so future features (richer Mood
  centroid, taste-drift detection, "what you were into in July") can
  consume it immediately once data is there. Cold-start callers should
  check `weeks_covered` before relying on results.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.playtime_snapshot import PlaytimeSnapshot

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Snapshot:
    """A single row from playtime_snapshots, narrowed to what diff math needs."""

    app_id: int
    snapshot_at: datetime
    playtime_forever: int  # minutes


@dataclass(frozen=True)
class SnapshotDiff:
    """Playtime change for one app between two consecutive snapshots."""

    app_id: int
    from_time: datetime
    to_time: datetime
    delta_minutes: int


@dataclass(frozen=True)
class WeeklyBucket:
    """Per-game playtime aggregated into an ISO-week bucket.

    `iso_year_week` is "(year, week_of_year)" for stable identity across
    year boundaries (week 52 of 2025 and week 1 of 2026 are distinct).
    `playtime_minutes` maps app_id -> minutes played in this week.
    """

    iso_year_week: tuple[int, int]
    week_start: datetime  # Monday 00:00 UTC of this ISO week
    playtime_minutes: dict[int, int]


# --- Pure transformations -----------------------------------------------


def compute_diffs(snapshots: list[Snapshot]) -> list[SnapshotDiff]:
    """Pair consecutive snapshots per app and emit playtime deltas.

    Snapshots can arrive in any order; we group by app_id and sort by time
    within each group. Apps with only one snapshot produce no diffs (need
    two points to make a difference).

    Negative deltas clamp to zero — `playtime_forever` is monotonic in
    Steam's data model, so a decrease means the source disagreed with
    itself (rare, but seen e.g. when family-share lending revokes hours).
    """
    by_app: dict[int, list[Snapshot]] = {}
    for s in snapshots:
        by_app.setdefault(s.app_id, []).append(s)

    diffs: list[SnapshotDiff] = []
    for app_id, group in by_app.items():
        group.sort(key=lambda s: s.snapshot_at)
        for prev, curr in zip(group, group[1:], strict=False):
            delta = curr.playtime_forever - prev.playtime_forever
            if delta < 0:
                log.debug(
                    "snapshots: negative delta for app_id=%s "
                    "(%d -> %d minutes); clamping to 0",
                    app_id,
                    prev.playtime_forever,
                    curr.playtime_forever,
                )
                delta = 0
            if delta == 0:
                # Zero-delta diffs are valid signal ("user didn't play this
                # week") but they bloat output without adding information for
                # most callers. Drop them; callers that need explicit zeros
                # can re-derive from the app_id set.
                continue
            diffs.append(
                SnapshotDiff(
                    app_id=app_id,
                    from_time=prev.snapshot_at,
                    to_time=curr.snapshot_at,
                    delta_minutes=delta,
                )
            )
    return diffs


def bucket_diffs_by_week(diffs: list[SnapshotDiff]) -> list[WeeklyBucket]:
    """Group diffs by the ISO week of their `to_time` and sum per app.

    Diffs are attributed to the week they were *observed in* — i.e. the
    end-time of the snapshot pair. A diff spanning two weeks gets counted
    in the later week. This is a deliberate simplification: pro-rating
    across calendar weeks would require linear-interpolating play, which
    we have no basis for (the user may have played all 10 hours on the
    last day). Whole-bucket attribution to the latest week is honest:
    it says "by this date, this much had been played since the last
    snapshot," not "exactly this much was played in this week."
    """
    by_week: dict[tuple[int, int], dict[int, int]] = {}
    week_starts: dict[tuple[int, int], datetime] = {}

    for d in diffs:
        iso = d.to_time.isocalendar()
        key = (iso.year, iso.week)
        by_week.setdefault(key, {})
        by_week[key][d.app_id] = by_week[key].get(d.app_id, 0) + d.delta_minutes
        if key not in week_starts:
            # Monday 00:00 UTC of this ISO week.
            week_starts[key] = _iso_week_start(iso.year, iso.week)

    return sorted(
        (
            WeeklyBucket(
                iso_year_week=key,
                week_start=week_starts[key],
                playtime_minutes=playtimes,
            )
            for key, playtimes in by_week.items()
        ),
        key=lambda b: b.week_start,
    )


def recent_playtime_emphasis(
    snapshots: list[Snapshot],
    *,
    now: datetime,
    weeks: int = 4,
) -> dict[int, int]:
    """Sum per-game playtime deltas in the trailing `weeks` window.

    Use case: Mood scoring wants "what's the user actively into?" over a
    horizon longer than Steam's 2-week window but shorter than lifetime.
    Returns {app_id: minutes_played_in_window}. Empty when no diffs land
    in the window — caller should fall back to `playtime_2weeks` or
    lifetime taste in that case.
    """
    cutoff = now - timedelta(weeks=weeks)
    diffs = compute_diffs(snapshots)
    out: dict[int, int] = {}
    for d in diffs:
        if d.to_time >= cutoff:
            out[d.app_id] = out.get(d.app_id, 0) + d.delta_minutes
    return out


def coverage_weeks(snapshots: list[Snapshot]) -> float:
    """Estimate how many weeks of history exist across all snapshots.

    Useful for cold-start gating: callers should only trust analytical
    output when coverage exceeds some threshold (3+ weeks for diffs to
    be meaningful, 8+ weeks for seasonal drift detection).
    """
    if not snapshots:
        return 0.0
    times = sorted(s.snapshot_at for s in snapshots)
    span = times[-1] - times[0]
    return span.total_seconds() / (7 * 24 * 3600)


# --- DB fetch -----------------------------------------------------------


async def fetch_snapshots(
    session: AsyncSession,
    steam_id: int,
    *,
    since: datetime | None = None,
) -> list[Snapshot]:
    """Read all snapshots for a steam_id, optionally limited to `since` onwards.

    Returns lightweight `Snapshot` dataclasses — drops the surrogate id,
    `playtime_2weeks`, and `rtime_last_played` columns. Callers that need
    those should query the model directly.
    """
    stmt = select(
        PlaytimeSnapshot.app_id,
        PlaytimeSnapshot.snapshot_at,
        PlaytimeSnapshot.playtime_forever,
    ).where(PlaytimeSnapshot.steam_id == steam_id)
    if since is not None:
        stmt = stmt.where(PlaytimeSnapshot.snapshot_at >= since)
    stmt = stmt.order_by(PlaytimeSnapshot.snapshot_at)

    rows = (await session.execute(stmt)).all()
    return [
        Snapshot(app_id=r.app_id, snapshot_at=r.snapshot_at, playtime_forever=r.playtime_forever)
        for r in rows
    ]


# --- helpers ------------------------------------------------------------


def _iso_week_start(iso_year: int, iso_week: int) -> datetime:
    """Monday 00:00 UTC of the given ISO week.

    `datetime.fromisocalendar` returns naive — re-attach UTC since the
    rest of the system uses tz-aware timestamps.
    """
    from datetime import UTC

    return datetime.fromisocalendar(iso_year, iso_week, 1).replace(tzinfo=UTC)
