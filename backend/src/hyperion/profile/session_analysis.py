"""Observed same-game unlock bursts. Timestamps do not measure play sessions.

A burst groups adjacent unlocks within three hours. Its span is exactly the
first-to-last observed timestamp: no floor, no tail and no duration inference.
Legacy names remain import-compatible for old consumers; their inferred trait
slots stay inert. Inactivity or achievement gaps never establish dislike/drop.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass(frozen=True)
class UnlockBurst:
    app_id: int
    started_at: datetime
    ended_at: datetime
    unlocks: int

    @property
    def duration(self) -> timedelta:
        """Observed span only; retained legacy accessor, never session duration."""
        return self.ended_at - self.started_at


InferredSession = UnlockBurst


@dataclass
class BehaviouralTraits:
    total_sessions: int = 0
    total_session_hours: float = 0.0
    median_session_hours: float = 0.0
    p90_session_hours: float = 0.0
    binge_coefficient: float = 0.0
    achievement_velocity: float = 0.0
    weekday_distribution: list[float] = field(default_factory=lambda: [0.0] * 7)
    hour_distribution: list[float] = field(default_factory=lambda: [0.0] * 24)
    dominant_curve_shape: str = "unknown"
    completion_curves: dict[int, str] = field(default_factory=dict)
    chase_gaps_days: dict[int, int] = field(default_factory=dict)
    observed_spans_seconds: tuple[float, ...] = ()


def cluster_sessions(
    events: list[tuple[int, datetime]], gap: timedelta = timedelta(hours=3)
) -> list[UnlockBurst]:
    """Legacy function name: group same-game observed unlock bursts, not sessions."""
    by_game: dict[int, list[datetime]] = defaultdict(list)
    for app, stamp in events:
        by_game[app].append(stamp)
    bursts: list[UnlockBurst] = []
    for app, stamps in sorted(by_game.items()):
        stamps = sorted(set(stamps))
        start = end = stamps[0]
        count = 1
        for stamp in stamps[1:]:
            if stamp - end <= gap:
                end = stamp
                count += 1
            else:
                bursts.append(UnlockBurst(app, start, end, count))
                start = end = stamp
                count = 1
        bursts.append(UnlockBurst(app, start, end, count))
    return sorted(bursts, key=lambda burst: (burst.started_at, burst.app_id))


def classify_completion_curve(
    app_unlocks: list[datetime],
    first_played: datetime | None = None,
    last_played: datetime | None = None,
) -> str:
    """No completion or abandonment claim is supported by unlock timestamps."""
    return "unknown"


def compute_behavioural_traits(
    events: list[tuple[int, datetime]], last_played_by_app: dict[int, datetime] | None = None
) -> BehaviouralTraits:
    """Compatibility metadata: observed spans and event counts, no inferred traits."""
    bursts = cluster_sessions(events)
    weekdays, hours = [0.0] * 7, [0.0] * 24
    for _, stamp in set(events):
        weekdays[stamp.weekday()] += 1
        hours[stamp.hour] += 1
    count = sum(weekdays)
    return BehaviouralTraits(
        weekday_distribution=[v / count for v in weekdays] if count else weekdays,
        hour_distribution=[v / count for v in hours] if count else hours,
        observed_spans_seconds=tuple(b.duration.total_seconds() for b in bursts),
    )
