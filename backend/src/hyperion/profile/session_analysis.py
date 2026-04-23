"""Infer behavioural signals from achievement unlock_time streams.

Steam's Web API doesn't expose per-session start/end timestamps, but it does
give us `unlock_time` on every achievement the player has earned. A burst of
unlocks in one evening — gap-then-cluster-then-gap — implies an actual play
session. Clustering those timestamps lets us replace the hardcoded 45-min
session constant in the existing profile builder with *real* per-player data.

All functions here are pure and take plain dataclasses / dicts as input so
they're cheap to unit-test without a DB. The caller (profile.builder) is
responsible for loading the `(app_id, unlock_time)` tuples from Postgres.

Design choices:

- Cluster threshold: achievements within the same session should unlock within
  a few hours of each other. We use 3h — longer than a coffee break, shorter
  than a typical wake cycle. False negatives (a real session that stretches
  across a 4h gap) are OK; the next session still gets counted, just separately.
- Minimum events per session: 1 — a single unlock still anchors a session
  position in time even if we can't infer its length. For duration math we
  discount single-unlock sessions.
- Session length estimate: duration between first and last unlock in the
  cluster, plus a half-cluster-threshold tail for the tail activity we didn't
  observe (i.e. you kept playing after the last unlock of the evening). This
  biases slightly high but empirically matches self-reported session lengths
  better than the raw first-to-last span for games with sparse achievements.
"""

from __future__ import annotations

import logging
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

log = logging.getLogger(__name__)

# Cluster two unlocks into the same session if they're within this gap.
_SESSION_GAP = timedelta(hours=3)
# Tail added to each session's observed span to account for post-last-unlock play.
_SESSION_TAIL = timedelta(minutes=45)
# Sessions with a span shorter than this are treated as single-event sessions
# and contribute a fixed floor to duration stats instead of their noisy span.
_SINGLE_EVENT_THRESHOLD = timedelta(minutes=5)
# Floor duration we attribute to single-event sessions when estimating length.
_SINGLE_EVENT_FLOOR = timedelta(minutes=30)


@dataclass(frozen=True)
class InferredSession:
    """One inferred play session for a single game."""

    app_id: int
    started_at: datetime
    ended_at: datetime
    unlocks: int

    @property
    def duration(self) -> timedelta:
        span = self.ended_at - self.started_at
        if span < _SINGLE_EVENT_THRESHOLD:
            return _SINGLE_EVENT_FLOOR
        return span + _SESSION_TAIL


@dataclass
class BehaviouralTraits:
    """Per-player behavioural signature derived from clustered unlock timestamps."""

    total_sessions: int = 0
    total_session_hours: float = 0.0
    median_session_hours: float = 0.0
    p90_session_hours: float = 0.0
    # std(session_hours) / mean(session_hours). High = spiky/bingeable, low = steady.
    binge_coefficient: float = 0.0
    # Achievements unlocked per hour of *inferred* play. Discriminates completionists
    # who grind (low) from completionists who breeze (high).
    achievement_velocity: float = 0.0
    # Day-of-week distribution (7 floats summing to 1.0; index 0 = Monday).
    weekday_distribution: list[float] = field(default_factory=lambda: [0.0] * 7)
    # Hour-of-day distribution (24 floats summing to 1.0; index 0 = 00:00).
    # Note: timestamps are UTC — a downstream consumer would shift to the player's
    # local TZ for UX, but the underlying signal is the same shape.
    hour_distribution: list[float] = field(default_factory=lambda: [0.0] * 24)
    # Per-game completion-curve archetype, aggregated across all games.
    # Rough enum: "rushed" | "steady" | "back-loaded" | "dropped" | "unknown"
    dominant_curve_shape: str = "unknown"
    # Per-game {app_id: curve_shape}. Exposed for downstream scorers / UI.
    completion_curves: dict[int, str] = field(default_factory=dict)
    # Per-game "chase gap" in days: last unlock → last known play. Big number = dropped.
    chase_gaps_days: dict[int, int] = field(default_factory=dict)


def cluster_sessions(
    events: list[tuple[int, datetime]],
    gap: timedelta = _SESSION_GAP,
) -> list[InferredSession]:
    """Group (app_id, unlock_time) events into per-game sessions.

    Events within `gap` of each other AND in the same game cluster into one
    session. Output is sorted by session start time.
    """
    if not events:
        return []

    # Bucket by game so cross-game concurrent play doesn't confuse clustering.
    by_game: dict[int, list[datetime]] = defaultdict(list)
    for app_id, ts in events:
        by_game[app_id].append(ts)

    sessions: list[InferredSession] = []
    for app_id, stamps in by_game.items():
        stamps.sort()
        cluster_start = stamps[0]
        cluster_end = stamps[0]
        cluster_count = 1
        for ts in stamps[1:]:
            if ts - cluster_end <= gap:
                cluster_end = ts
                cluster_count += 1
                continue
            sessions.append(
                InferredSession(
                    app_id=app_id,
                    started_at=cluster_start,
                    ended_at=cluster_end,
                    unlocks=cluster_count,
                )
            )
            cluster_start = ts
            cluster_end = ts
            cluster_count = 1
        sessions.append(
            InferredSession(
                app_id=app_id,
                started_at=cluster_start,
                ended_at=cluster_end,
                unlocks=cluster_count,
            )
        )

    sessions.sort(key=lambda s: s.started_at)
    return sessions


def classify_completion_curve(
    app_unlocks: list[datetime],
    first_played: datetime | None = None,
    last_played: datetime | None = None,
) -> str:
    """Classify how a player's achievement unlocks are distributed across the
    game's engagement span.

    Returns one of: "rushed" | "steady" | "back-loaded" | "dropped" | "unknown"

    - rushed:      80%+ of unlocks in the first 25% of the span
    - back-loaded: 80%+ of unlocks in the last 25%
    - steady:     unlocks spread roughly uniformly
    - dropped:    the player stopped playing well after their last unlock,
                  implying they gave up partway. Requires `last_played`.
    - unknown:    too few data points or missing span
    """
    if len(app_unlocks) < 3:
        return "unknown"

    stamps = sorted(app_unlocks)
    start = stamps[0]
    end = stamps[-1]
    span = (end - start).total_seconds()
    if span <= 0:
        return "unknown"

    # Dropped: very long gap between last unlock and last_played timestamp
    # (we know player kept playing without unlocking anything).
    if last_played is not None:
        post_gap = (last_played - end).total_seconds()
        if post_gap > span * 2 and post_gap > 60 * 60 * 24 * 30:  # >30 days & >2x span
            return "dropped"

    first_quarter_end = start + timedelta(seconds=span * 0.25)
    last_quarter_start = start + timedelta(seconds=span * 0.75)

    first_quarter = sum(1 for t in stamps if t <= first_quarter_end)
    last_quarter = sum(1 for t in stamps if t >= last_quarter_start)
    total = len(stamps)

    if first_quarter / total >= 0.8:
        return "rushed"
    if last_quarter / total >= 0.8:
        return "back-loaded"
    return "steady"


def compute_behavioural_traits(
    events: list[tuple[int, datetime]],
    last_played_by_app: dict[int, datetime] | None = None,
) -> BehaviouralTraits:
    """Top-level entry point. Given all (app_id, unlock_time) rows for a player,
    return the full behavioural signature.
    """
    last_played_by_app = last_played_by_app or {}
    if not events:
        return BehaviouralTraits()

    sessions = cluster_sessions(events)
    if not sessions:
        return BehaviouralTraits()

    # Length distribution (in hours)
    lengths_h = [s.duration.total_seconds() / 3600.0 for s in sessions]
    total_hours = sum(lengths_h)
    median_h = statistics.median(lengths_h)
    # p90 via sorted list (stdlib has quantiles but this is fine for ≤ few thousand)
    sorted_lens = sorted(lengths_h)
    p90_h = sorted_lens[min(len(sorted_lens) - 1, int(len(sorted_lens) * 0.9))]

    binge_coef = 0.0
    if len(lengths_h) >= 2 and statistics.mean(lengths_h) > 0:
        binge_coef = statistics.pstdev(lengths_h) / statistics.mean(lengths_h)

    total_unlocks = sum(s.unlocks for s in sessions)
    achievement_velocity = total_unlocks / total_hours if total_hours > 0 else 0.0

    # Day-of-week + hour-of-day distributions (weighted by session duration, not
    # unlock count — a 6-hour Saturday session is a stronger signal than a
    # 30-min Tuesday one even if both fired one achievement).
    weekday_weights = [0.0] * 7
    hour_weights = [0.0] * 24
    for s in sessions:
        w = s.duration.total_seconds() / 3600.0
        weekday_weights[s.started_at.weekday()] += w
        hour_weights[s.started_at.hour] += w

    def _normalise(xs: list[float]) -> list[float]:
        total = sum(xs)
        if total <= 0:
            return xs
        return [x / total for x in xs]

    weekday_dist = _normalise(weekday_weights)
    hour_dist = _normalise(hour_weights)

    # Per-game completion curves
    by_app: dict[int, list[datetime]] = defaultdict(list)
    for app_id, ts in events:
        by_app[app_id].append(ts)

    completion_curves: dict[int, str] = {}
    chase_gaps_days: dict[int, int] = {}
    curve_counter: Counter[str] = Counter()
    for app_id, stamps in by_app.items():
        curve = classify_completion_curve(
            stamps, last_played=last_played_by_app.get(app_id)
        )
        completion_curves[app_id] = curve
        if curve != "unknown":
            curve_counter[curve] += 1
        last_unlock = max(stamps)
        last_played = last_played_by_app.get(app_id)
        if last_played is not None:
            chase_gaps_days[app_id] = max(0, (last_played - last_unlock).days)

    # Dominant curve excludes "unknown" to avoid trivially-labelled-unknown games
    # overpowering the signal for players with lots of non-achievement games.
    dominant = (
        curve_counter.most_common(1)[0][0] if curve_counter else "unknown"
    )

    return BehaviouralTraits(
        total_sessions=len(sessions),
        total_session_hours=round(total_hours, 2),
        median_session_hours=round(median_h, 3),
        p90_session_hours=round(p90_h, 3),
        binge_coefficient=round(binge_coef, 3),
        achievement_velocity=round(achievement_velocity, 3),
        weekday_distribution=[round(x, 4) for x in weekday_dist],
        hour_distribution=[round(x, 4) for x in hour_dist],
        dominant_curve_shape=dominant,
        completion_curves=completion_curves,
        chase_gaps_days=chase_gaps_days,
    )
