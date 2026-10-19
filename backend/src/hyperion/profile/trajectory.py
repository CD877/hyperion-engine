"""Play trajectories from observed unlock events and provider-measured play.

Pure functions over frozen dataclasses. Every number here is observed or
provider-reported: unlock timestamps, provider earn rates, provider session
counts and durations, reported playtime. Nothing infers a session from an
unlock cluster, and no field claims difficulty, completion or abandonment.
`as_of` is always passed in; no wall clock.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.profile.session_analysis import cluster_sessions

GameKey = str  # "app:<steam app id>" or an external source_id such as "playstation:<identity>"


@dataclass(frozen=True)
class UnlockEvent:
    source: str
    game_key: GameKey
    at: datetime
    rarity_pct: float | None  # provider global earn rate, 0-100
    tier: str | None
    text: str | None
    labels: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "labels", tuple(self.labels))


@dataclass(frozen=True)
class DefinedAchievement:
    """One defined entry (earned or not), for within-game percentiles and ratios."""

    source: str
    game_key: GameKey
    rarity_pct: float | None


@dataclass(frozen=True)
class MeasuredPlay:
    source: str
    game_key: GameKey
    total_minutes: int | None
    session_count: int | None
    first_played: datetime | None
    last_played: datetime | None
    # (start, end, minutes): Steam sync deltas only. A window is never a session.
    windows: tuple[tuple[datetime, datetime, int], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "windows", tuple(tuple(w) for w in self.windows))


@dataclass(frozen=True)
class GameFacts:
    game_key: GameKey
    app_id: int | None
    name: str
    facets: tuple[str, ...]
    hltb_main_hours: float | None
    hours_by_source: ImmutableMapping[str, float]  # reported hours per platform; may be empty
    last_played: datetime | None
    first_played: datetime | None  # provider first-played when known (PSN); else None

    def __post_init__(self) -> None:
        object.__setattr__(self, "facets", tuple(self.facets))
        object.__setattr__(self, "hours_by_source", freeze_mapping(dict(self.hours_by_source)))


@dataclass(frozen=True)
class GameTrajectory:
    game_key: GameKey
    app_id: int | None
    name: str
    facets: tuple[str, ...]
    sources: tuple[str, ...]
    defined_by_source: ImmutableMapping[str, int]
    earned_by_source: ImmutableMapping[str, int]
    earn_ratio_by_source: ImmutableMapping[str, float]  # only sources with defined > 0
    first_unlock_at: datetime | None
    last_unlock_at: datetime | None
    unlock_span_days: int | None
    tail_days: int | None  # last_played - last_unlock_at
    hours_total: float | None  # max over hours_by_source; None when no source reports > 0
    hours_per_main: float | None
    rarity_rank_corr: float | None  # Spearman(order index, within-game percentile)
    rare_early_share: float | None  # first third of unlocks with percentile <= 20
    depth_percentile: float | None  # min percentile among earned
    mean_session_minutes: float | None  # provider counts only
    session_count: int | None
    first_play_at: datetime | None  # min(first_played, first_unlock_at)
    burst_starts: tuple[datetime, ...]  # 3h same-game bursts; never sessions
    mode_label_counts: ImmutableMapping[str, int]
    percentiles_in_order: tuple[float | None, ...]

    def __post_init__(self) -> None:
        for name in ("facets", "sources", "burst_starts", "percentiles_in_order"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        for name in (
            "defined_by_source",
            "earned_by_source",
            "earn_ratio_by_source",
            "mode_label_counts",
        ):
            object.__setattr__(self, name, freeze_mapping(dict(getattr(self, name))))


def valid_events(
    events: Sequence[UnlockEvent], as_of: datetime
) -> tuple[tuple[UnlockEvent, ...], int]:
    """Keep tz-aware events from 2009 up to `as_of`, deduplicated; return kept and rejected."""
    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    seen: dict[tuple[str, GameKey, datetime, str | None], UnlockEvent] = {}
    for event in events:
        if event.at.utcoffset() is None or event.at.year < 2009 or event.at > as_of:
            continue
        stamp = event.at.astimezone(UTC)
        key = (event.source, event.game_key, stamp, event.text)
        if key not in seen:
            seen[key] = UnlockEvent(
                event.source,
                event.game_key,
                stamp,
                event.rarity_pct,
                event.tier,
                event.text,
                event.labels,
            )
    kept = tuple(sorted(seen.values(), key=lambda e: (e.game_key, e.at, e.source)))
    return kept, len(events) - len(kept)


def rarity_percentile(rate: float, rates_in_game: Sequence[float]) -> float:
    """Within-game percentile of an earn rate; the rarest entry is 0."""
    return 100.0 * sum(1 for r in rates_in_game if r < rate) / len(rates_in_game)


def _ranks(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Spearman rank correlation; None under five points or zero variance."""
    if len(xs) != len(ys) or len(xs) < 5:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None


def game_trajectory(
    facts: GameFacts,
    events: Sequence[UnlockEvent],
    defined: Sequence[DefinedAchievement],
    measured: Sequence[MeasuredPlay],
    *,
    as_of: datetime,
) -> GameTrajectory:
    """Observed numbers for one game; inputs are already filtered to `facts.game_key`."""
    ordered = sorted(events, key=lambda e: (e.at, e.source))
    sources = sorted(
        {e.source for e in ordered}
        | {d.source for d in defined}
        | {m.source for m in measured}
        | set(facts.hours_by_source)
    )
    defined_by_source = Counter(d.source for d in defined)
    earned_by_source = Counter(e.source for e in ordered)
    earn_ratio_by_source = {
        source: min(1.0, earned_by_source.get(source, 0) / count)
        for source, count in defined_by_source.items()
        if count > 0
    }
    first_unlock = ordered[0].at if ordered else None
    last_unlock = ordered[-1].at if ordered else None
    span_days = (
        (last_unlock - first_unlock).days
        if first_unlock is not None and last_unlock is not None
        else None
    )
    tail_days = (
        max(0, (facts.last_played - last_unlock).days)
        if facts.last_played is not None and last_unlock is not None
        else None
    )
    positive_hours = [h for h in facts.hours_by_source.values() if h > 0]
    hours_total = max(positive_hours) if positive_hours else None
    hours_per_main = (
        hours_total / facts.hltb_main_hours
        if hours_total is not None and facts.hltb_main_hours
        else None
    )
    rates_by_source: dict[str, list[float]] = {}
    for d in defined:
        if d.rarity_pct is not None:
            rates_by_source.setdefault(d.source, []).append(d.rarity_pct)
    percentiles = tuple(
        rarity_percentile(e.rarity_pct, rates_by_source[e.source])
        if e.rarity_pct is not None and rates_by_source.get(e.source)
        else None
        for e in ordered
    )
    rated = [(i, p) for i, p in enumerate(percentiles) if p is not None]
    rank_corr = spearman([float(i) for i, _ in rated], [p for _, p in rated])
    first_third = [p for p in percentiles[: max(1, len(ordered) // 3)] if p is not None]
    rare_early = sum(1 for p in first_third if p <= 20) / len(first_third) if first_third else None
    depth = min((p for _, p in rated), default=None)
    counted = [m for m in measured if m.session_count is not None and m.total_minutes is not None]
    session_count = sum(m.session_count or 0 for m in measured if m.session_count is not None)
    mean_session = (
        sum(m.total_minutes or 0 for m in counted) / sum(m.session_count or 0 for m in counted)
        if counted and sum(m.session_count or 0 for m in counted) > 0
        else None
    )
    starts = [s for s in (facts.first_played, first_unlock) if s is not None]
    starts.extend(m.first_played for m in measured if m.first_played is not None)
    return GameTrajectory(
        game_key=facts.game_key,
        app_id=facts.app_id,
        name=facts.name,
        facets=facts.facets,
        sources=tuple(sources),
        defined_by_source=dict(defined_by_source),
        earned_by_source=dict(earned_by_source),
        earn_ratio_by_source=earn_ratio_by_source,
        first_unlock_at=first_unlock,
        last_unlock_at=last_unlock,
        unlock_span_days=span_days,
        tail_days=tail_days,
        hours_total=hours_total,
        hours_per_main=hours_per_main,
        rarity_rank_corr=rank_corr,
        rare_early_share=rare_early,
        depth_percentile=depth,
        mean_session_minutes=mean_session,
        session_count=session_count if any(m.session_count is not None for m in measured) else None,
        first_play_at=min(starts) if starts else None,
        burst_starts=tuple(b.started_at for b in cluster_sessions([(0, e.at) for e in ordered])),
        mode_label_counts=dict(Counter(label for e in ordered for label in e.labels)),
        percentiles_in_order=percentiles,
    )
