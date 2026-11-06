"""Play trajectories from observed unlock events and provider-measured play.

Pure functions over frozen dataclasses. Every number here is observed or
provider-reported: unlock timestamps, provider earn rates, provider session
counts and durations, reported playtime. Nothing infers a session from an
unlock cluster, and no field claims difficulty, completion or abandonment.
`as_of` is always passed in; no wall clock.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType

from hyperion.evidence import EvidenceRef
from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.profile.evidence import observation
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
    entry: str = ""  # achievement identity within the game (api_name / trophy key)

    def __post_init__(self) -> None:
        object.__setattr__(self, "labels", tuple(self.labels))


@dataclass(frozen=True)
class DefinedAchievement:
    """One defined entry (earned or not), for within-game percentiles and ratios."""

    source: str
    game_key: GameKey
    rarity_pct: float | None
    # Earned, but the provider gave no usable time, so no UnlockEvent exists for it.
    earned_undated: bool = False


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
    # Larger of Steam and the summed consoles, the rule behind taste weights: PlayStation
    # PC telemetry can repeat Steam minutes, consoles never repeat each other.
    # None when no source reports > 0.
    hours_total: float | None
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
    unlock_times: tuple[datetime, ...] = ()  # parallel to percentiles_in_order
    labelled_earned_by_source: ImmutableMapping[str, int] = MappingProxyType({})
    unlock_span_days_by_source: ImmutableMapping[str, int] = MappingProxyType({})
    # Earliest observed play per source: first unlock or provider first-played.
    first_play_by_source: Mapping[str, datetime] = MappingProxyType({})
    # Latest provider-reported last play across sources (None = never reported). Observed,
    # carried so the quick-check question can name how long a game has been idle.
    last_played_at: datetime | None = None
    # Request-independent facts the quick-check question needs; both change only with
    # ingestion, so they ride the snapshot. A cited completion record exists for the game /
    # its connected join is uncertain (the record may belong to another game).
    has_completion_record: bool = False
    uncertain_join: bool = False

    def __post_init__(self) -> None:
        for name in ("facets", "sources", "burst_starts", "percentiles_in_order", "unlock_times"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        for name in (
            "defined_by_source",
            "earned_by_source",
            "earn_ratio_by_source",
            "mode_label_counts",
            "labelled_earned_by_source",
            "unlock_span_days_by_source",
        ):
            object.__setattr__(self, name, freeze_mapping(dict(getattr(self, name))))
        # Datetime values are not JSON; freeze them as a read-only view instead.
        object.__setattr__(
            self, "first_play_by_source", MappingProxyType(dict(self.first_play_by_source))
        )


_EARLIEST_UNLOCK_YEAR = 2009
# Xbox 360 achievements date from the console's launch.
_EARLIEST_UNLOCK_YEAR_BY_SOURCE = {"xbox": 2005}


def valid_events(
    events: Sequence[UnlockEvent], as_of: datetime
) -> tuple[tuple[UnlockEvent, ...], int]:
    """Keep tz-aware events from the source's first year to `as_of`, deduplicated.

    Returns kept and rejected.
    """
    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    seen: dict[tuple[str, GameKey, datetime, str | None], UnlockEvent] = {}
    for event in events:
        earliest = _EARLIEST_UNLOCK_YEAR_BY_SOURCE.get(event.source, _EARLIEST_UNLOCK_YEAR)
        if event.at.utcoffset() is None or event.at.year < earliest or event.at > as_of:
            continue
        stamp = event.at.astimezone(UTC)
        # Several entries can unlock in the same second; only a repeated entry is a duplicate.
        key = (event.source, event.game_key, stamp, event.entry or event.text)
        if key not in seen:
            seen[key] = UnlockEvent(
                event.source,
                event.game_key,
                stamp,
                event.rarity_pct,
                event.tier,
                event.text,
                event.labels,
                event.entry,
            )
    kept = tuple(sorted(seen.values(), key=lambda e: (e.game_key, e.at, e.source, e.entry)))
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
    earned_by_source.update(d.source for d in defined if d.earned_undated)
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
    steam_hours = facts.hours_by_source.get("steam", 0.0)
    console_hours = sum(h for s, h in facts.hours_by_source.items() if s != "steam")
    hours_total = max(steam_hours, console_hours) or None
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
    first_play_by_source: dict[str, datetime] = {}
    for e in ordered:  # sorted by time, so the first event seen per source is its earliest
        first_play_by_source.setdefault(e.source, e.at)
    for m in measured:
        if m.first_played is None:
            continue
        current = first_play_by_source.get(m.source)
        if current is None or m.first_played < current:
            first_play_by_source[m.source] = m.first_played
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
        unlock_times=tuple(e.at for e in ordered),
        unlock_span_days_by_source={
            source: (
                max(e.at for e in ordered if e.source == source)
                - min(e.at for e in ordered if e.source == source)
            ).days
            for source in dict.fromkeys(e.source for e in ordered)
        },
        labelled_earned_by_source=dict(Counter(e.source for e in ordered if e.labels)),
        first_play_by_source=first_play_by_source,
        last_played_at=facts.last_played,
    )


# --- archetypes ---------------------------------------------------------------

ARCHETYPES: tuple[str, ...] = (
    "front_loaded_long_tail",
    "return_deepening",
    "linear_paced",
    "slow_burn",
    "single_touch",
    "unknown",
)

# Rule constants. Each comment names the real-library value that motivated it
# (author's Steam/PSN history, read 2026-10-19). Order of evaluation is the
# order of ARCHETYPES; the first rule that fires wins.
_RULES: dict[str, float | int] = {
    "front_loaded_ratio": 0.5,  # Tekken 7 90%, Guilty Gear Strive 56%, SFV 87%
    # Per source: the Steam list is judged on the Steam span even when PSN trophies for
    # the same game trickle in years later (Tekken 7). 150 d admits SFV at 140 d.
    "front_loaded_span_days": 150,  # Tekken 7 14 d, Strive 12 d, SFV 140 d
    "front_loaded_min_defined": 5,  # Borderless Gaming: 1 of 2 on a utility is not a list
    "front_loaded_tail_days": 180,  # Strive 1,530 d, Tekken 7 1,933 d, SFV 767 d
    "front_loaded_hours": 40,  # Strive 108 h, Tekken 7 125 h
    "front_loaded_sessions": 40,  # SF6 270 PSN sessions
    "return_gap_days": 365,  # Civ VI: launch Oct 2016, return Oct 2022
    "return_cluster_min_rated": 3,
    "linear_rank_corr": -0.8,  # Telltale Game of Thrones rho = -1.0
    "linear_ratio": 0.8,  # Game of Thrones 98%, Walking Dead S2 100%
    "linear_min_bursts": 4,  # six episodes, one sitting each
    "linear_burst_gap_days": 7,  # a wait of a week or more between sittings
    "linear_min_week_gaps": 3,  # Walking Dead S2: four week-plus waits among same-day sittings
    "slow_burn_hours_per_main": 2,  # Baldur's Gate 3 at 5.9x main
    "slow_burn_ratio": 0.5,  # BG3 37%
    "slow_burn_span_days": 90,  # BG3 280 d
    "single_touch_earned": 2,
    "single_touch_hours": 2,
}


@dataclass(frozen=True)
class ArchetypeCall:
    label: str
    rule_id: str
    fired: ImmutableMapping[str, float | int | str | None]

    def __post_init__(self) -> None:
        object.__setattr__(self, "fired", freeze_mapping(dict(self.fired)))


def _year_clusters(t: GameTrajectory) -> list[list[float]]:
    """Rated percentiles grouped wherever consecutive unlocks are more than a year apart."""
    clusters: list[list[float]] = []
    previous: datetime | None = None
    for stamp, percentile in zip(t.unlock_times, t.percentiles_in_order, strict=True):
        if previous is None or (stamp - previous).days > _RULES["return_gap_days"]:
            clusters.append([])
        if percentile is not None:
            clusters[-1].append(percentile)
        previous = stamp
    return clusters


def trajectory_archetype(t: GameTrajectory) -> ArchetypeCall:
    """First matching rule wins; `fired` lists every field the winning rule read."""
    ratios = tuple(t.earn_ratio_by_source.values())
    earned = sum(t.earned_by_source.values())
    finished_fast = [
        source
        for source, ratio in sorted(t.earn_ratio_by_source.items())
        if t.defined_by_source.get(source, 0) >= _RULES["front_loaded_min_defined"]
        and ratio >= _RULES["front_loaded_ratio"]
        and t.unlock_span_days_by_source.get(source) is not None
        and t.unlock_span_days_by_source[source] <= _RULES["front_loaded_span_days"]
    ]
    if (
        finished_fast
        and t.tail_days is not None
        and t.tail_days >= _RULES["front_loaded_tail_days"]
        and (
            (t.hours_total is not None and t.hours_total >= _RULES["front_loaded_hours"])
            or (t.session_count is not None and t.session_count >= _RULES["front_loaded_sessions"])
        )
    ):
        source = finished_fast[0]
        return ArchetypeCall(
            "front_loaded_long_tail",
            "front_loaded",
            {
                "source": source,
                "earn_ratio": t.earn_ratio_by_source[source],
                "defined": t.defined_by_source[source],
                "unlock_span_days": t.unlock_span_days_by_source[source],
                "tail_days": t.tail_days,
                "hours_total": t.hours_total,
                "session_count": t.session_count,
            },
        )
    clusters = [c for c in _year_clusters(t) if len(c) >= _RULES["return_cluster_min_rated"]]
    if len(clusters) >= 2:
        first, last = statistics.median(clusters[0]), statistics.median(clusters[-1])
        if last < first:
            return ArchetypeCall(
                "return_deepening",
                "return_deepening",
                {
                    "cluster_count": len(clusters),
                    "first_cluster_median_percentile": first,
                    "last_cluster_median_percentile": last,
                },
            )
    gaps = [(b - a).days for a, b in zip(t.burst_starts, t.burst_starts[1:], strict=False)]
    week_gaps = sum(1 for gap in gaps if gap >= _RULES["linear_burst_gap_days"])
    if (
        t.rarity_rank_corr is not None
        and t.rarity_rank_corr <= _RULES["linear_rank_corr"]
        and ratios
        and max(ratios) >= _RULES["linear_ratio"]
        and len(t.burst_starts) >= _RULES["linear_min_bursts"]
        and week_gaps >= _RULES["linear_min_week_gaps"]
    ):
        return ArchetypeCall(
            "linear_paced",
            "linear_paced",
            {
                "rarity_rank_corr": t.rarity_rank_corr,
                "earn_ratio_max": max(ratios),
                "burst_count": len(t.burst_starts),
                "week_gaps": week_gaps,
            },
        )
    if (
        t.hours_per_main is not None
        and t.hours_per_main >= _RULES["slow_burn_hours_per_main"]
        and ratios
        and max(ratios) < _RULES["slow_burn_ratio"]
        and t.unlock_span_days is not None
        and t.unlock_span_days >= _RULES["slow_burn_span_days"]
    ):
        return ArchetypeCall(
            "slow_burn",
            "slow_burn",
            {
                "hours_per_main": t.hours_per_main,
                "earn_ratio_max": max(ratios),
                "unlock_span_days": t.unlock_span_days,
            },
        )
    if (
        earned <= _RULES["single_touch_earned"]
        and t.hours_total is not None
        and t.hours_total < _RULES["single_touch_hours"]
    ):
        return ArchetypeCall(
            "single_touch", "single_touch", {"earned": earned, "hours_total": t.hours_total}
        )
    return ArchetypeCall("unknown", "none", {})


# --- cross-game sequence -------------------------------------------------------

# Name-stem series grouping is an interim, limited-strength key until IGDB series
# keys exist. It must never be presented as a verified series relationship.
_STEM_STOP = frozenset({"the", "a", "of", "and"})
_STEM_LEAD = frozenset({"ultra", "super", "ultimate", "hyper"})
_STEM_CUT = re.compile(r"[:(]| - | – ")
_RUN_GAP_DAYS = 365  # Resident Evil 0 -> 7: five entries inside six months


def series_stem(name: str) -> str:
    """First two meaningful tokens of a title; '' when the name has no ASCII tokens."""
    text = _STEM_CUT.split(name.casefold().replace("™", "").replace("®", ""), maxsplit=1)[0]
    # "s" alone is a possessive remnant ("Marvel's", "Meier’s"), never a series word.
    tokens = [t for t in re.split(r"[^0-9a-z]+", text) if t and t != "s" and t not in _STEM_STOP]
    while tokens and tokens[0] in _STEM_LEAD:
        tokens.pop(0)
    return " ".join(tokens[:2])


@dataclass(frozen=True)
class FranchiseRun:
    stem: str
    game_keys: tuple[GameKey, ...]
    names: tuple[str, ...]
    started: datetime
    ended: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "game_keys", tuple(self.game_keys))
        object.__setattr__(self, "names", tuple(self.names))


@dataclass(frozen=True)
class PlaySequence:
    starts: tuple[tuple[datetime, GameKey], ...]
    gap_days: tuple[int, ...]
    franchise_runs: tuple[FranchiseRun, ...]
    facet_transitions: Mapping[tuple[str, str], int]
    first_plays_by_year_source: Mapping[tuple[int, str], int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "starts", tuple(tuple(s) for s in self.starts))
        object.__setattr__(self, "gap_days", tuple(self.gap_days))
        object.__setattr__(self, "franchise_runs", tuple(self.franchise_runs))
        object.__setattr__(
            self, "facet_transitions", MappingProxyType(dict(self.facet_transitions))
        )
        object.__setattr__(
            self,
            "first_plays_by_year_source",
            MappingProxyType(dict(self.first_plays_by_year_source)),
        )


def _run(stem: str, chain: Sequence[tuple[datetime, GameTrajectory]]) -> FranchiseRun:
    return FranchiseRun(
        stem,
        tuple(t.game_key for _, t in chain),
        tuple(t.name for _, t in chain),
        chain[0][0],
        chain[-1][0],
    )


def play_sequence(trajectories: Sequence[GameTrajectory]) -> PlaySequence:
    """Order of first play across games, franchise runs by stem, yearly starts per source."""
    started = sorted(
        ((t.first_play_at, t) for t in trajectories if t.first_play_at is not None),
        key=lambda pair: (pair[0], pair[1].game_key),
    )
    gap_days = tuple(
        (stamp - started[i - 1][0]).days if i else 0 for i, (stamp, _) in enumerate(started)
    )
    transitions: Counter[tuple[str, str]] = Counter()
    for (_, a), (_, b) in zip(started, started[1:], strict=False):
        for facet_a in a.facets:
            for facet_b in b.facets:
                transitions[(facet_a, facet_b)] += 1
    by_stem: dict[str, list[tuple[datetime, GameTrajectory]]] = {}
    for stamp, t in started:
        stem = series_stem(t.name)
        if stem:
            by_stem.setdefault(stem, []).append((stamp, t))
    runs: list[FranchiseRun] = []
    for stem, members in sorted(by_stem.items()):
        chain = [members[0]]
        for previous, current in zip(members, members[1:], strict=False):
            if (current[0] - previous[0]).days <= _RUN_GAP_DAYS:
                chain.append(current)
                continue
            if len(chain) >= 2:
                runs.append(_run(stem, chain))
            chain = [current]
        if len(chain) >= 2:
            runs.append(_run(stem, chain))
    runs.sort(key=lambda r: (r.started, r.stem))
    # A game is new once: it counts under the source where it was first played. A game
    # owned on Steam and PlayStation is never a new game on both in its earliest year.
    yearly: Counter[tuple[int, str]] = Counter()
    for stamp, t in started:
        if t.first_play_by_source:
            source = min(t.first_play_by_source.items(), key=lambda item: (item[1], item[0]))[0]
            yearly[(stamp.year, source)] += 1
        else:
            for source in t.sources:
                yearly[(stamp.year, source)] += 1
    return PlaySequence(
        starts=tuple((stamp, t.game_key) for stamp, t in started),
        gap_days=gap_days,
        franchise_runs=tuple(runs),
        facet_transitions=dict(transitions),
        first_plays_by_year_source=dict(yearly),
    )


# --- player-level observations -------------------------------------------------

ARCHETYPE_COPY: Mapping[str, str] = MappingProxyType(
    {
        "front_loaded_long_tail": "finished the list fast, kept playing for years",
        "return_deepening": "came back later for the rare ones",
        "linear_paced": "played in order at a steady pace",
        "slow_burn": "long slow burn",
        "single_touch": "barely touched",
    }
)

_FACET_TOKENS = {
    "2d": "2D",
    "3d": "3D",
    "4x": "4X",
    "jrpg": "JRPG",
    "crpg": "CRPG",
    "rpg": "RPG",
    "rts": "RTS",
}
_SOURCE_NAMES = {"steam": "Steam", "psn": "PlayStation", "xbox": "Xbox"}
_WINDOW_HISTORY_MIN_DAYS = 30
_MODE_LIFT_MIN_DEFINED = 10
_MODE_LIFT_CAP = 10.0
_WINDOW_LIMITATION = "A window is minutes between two syncs, not a session"


def facet_title(facet: str) -> str:
    """Human facet name for labels: 'traditional_2d_fighter' -> 'Traditional 2D Fighter'."""
    return " ".join(_FACET_TOKENS.get(token, token.capitalize()) for token in facet.split("_"))


def _median(values: Sequence[float]) -> float | None:
    return float(statistics.median(values)) if values else None


def trajectory_observations(
    trajectories: Sequence[GameTrajectory],
    calls: Mapping[GameKey, ArchetypeCall],
    sequence: PlaySequence,
    *,
    as_of: datetime,
    steam_windows: Sequence[tuple[datetime, datetime, int]],
    window_history_days: int | None,
    rejected_events: int,
    unmapped_trophy_events: int,
    defined_labels: Mapping[GameKey, Mapping[str, int]] | None = None,
    observed_at: datetime | None = None,
) -> tuple[EvidenceRef, ...]:
    """Player-level facts as public observations; every id is documented in the plan."""
    defined_labels = defined_labels or {}
    by_key = {t.game_key: t for t in trajectories}
    refs: list[EvidenceRef] = []
    with_sessions = [t for t in trajectories if t.mean_session_minutes is not None]
    mean_minutes = _median([t.mean_session_minutes or 0.0 for t in with_sessions])
    refs.append(
        observation(
            "measured_mean_session_minutes",
            "Typical PlayStation session",
            round(mean_minutes, 1) if mean_minutes is not None else None,
            unit="minutes",
            source="playstation_play_history",
            sample_size=len(with_sessions),
            observed_at=observed_at,
            source_class="measured",
            limitations=("Median over games of provider-reported duration per play count",),
        )
    )
    counted = [t for t in trajectories if t.session_count is not None]
    refs.append(
        observation(
            "measured_session_count",
            "PlayStation sessions recorded",
            sum(t.session_count or 0 for t in counted) if counted else None,
            unit="sessions",
            source="playstation_play_history",
            sample_size=len(counted),
            observed_at=observed_at,
            source_class="measured",
        )
    )
    enough_history = (
        window_history_days is not None and window_history_days >= _WINDOW_HISTORY_MIN_DAYS
    )
    window_limitations = (_WINDOW_LIMITATION,) + (
        () if enough_history else ("Fewer than 30 days of sync history",)
    )
    minutes = [m for _, _, m in steam_windows]
    refs.append(
        observation(
            "steam_play_windows",
            "Steam play windows between syncs",
            len(steam_windows) if enough_history else None,
            unit="windows",
            source="steam_activity",
            sample_size=len(steam_windows),
            observed_at=observed_at,
            source_class="measured",
            limitations=window_limitations,
        )
    )
    window_median = _median(minutes) if enough_history else None
    refs.append(
        observation(
            "steam_play_window_median_minutes",
            "Median minutes per Steam play window",
            round(window_median, 1) if window_median is not None else None,
            unit="minutes",
            source="steam_activity",
            sample_size=len(steam_windows),
            observed_at=observed_at,
            source_class="measured",
            limitations=window_limitations,
        )
    )
    classified = [t for t in trajectories if calls[t.game_key].label != "unknown"]
    refs.append(
        observation(
            "archetype_games_classified",
            "Games with a play pattern",
            len(classified),
            unit="games",
            source="trajectory",
            sample_size=len(trajectories),
            observed_at=observed_at,
            source_class="inferred",
            limitations=("Patterns are rule-based readings of unlock order and reported play",),
        )
    )
    mix: dict[tuple[str, str], list[GameTrajectory]] = {}
    facet_members: dict[str, list[GameTrajectory]] = {}
    for t in trajectories:
        for facet in t.facets:
            facet_members.setdefault(facet, []).append(t)
        if t in classified:
            label = calls[t.game_key].label
            for facet in (*t.facets, "all"):
                mix.setdefault((facet, label), []).append(t)
    for (facet, label), games in sorted(mix.items()):
        title = "All games" if facet == "all" else facet_title(facet)
        refs.append(
            observation(
                f"archetype_mix:{facet}:{label}",
                f"{title}: {ARCHETYPE_COPY[label]}",
                len(games),
                unit="games",
                source="trajectory",
                sample_size=len(trajectories) if facet == "all" else len(facet_members[facet]),
                observed_at=observed_at,
                source_class="inferred",
                app_ids=tuple(sorted(g.app_id for g in games if g.app_id is not None)),
            )
        )
    for facet, games in sorted(facet_members.items()):
        rated = [g.rare_early_share for g in games if g.rare_early_share is not None]
        median = _median(rated)
        refs.append(
            observation(
                f"rare_early_by_facet:{facet}",
                f"Rare achievements early in {facet_title(facet)}",
                round(median, 3) if median is not None else None,
                unit="ratio",
                source="trajectory",
                sample_size=len(rated),
                observed_at=observed_at,
            )
        )
    for n, run in enumerate(sequence.franchise_runs, start=1):
        refs.append(
            observation(
                f"franchise_run:{n}",
                f"{run.stem.title()}: {len(run.game_keys)} games between "
                f"{run.started:%b %Y} and {run.ended:%b %Y}",
                len(run.game_keys),
                unit="games",
                source="trajectory",
                sample_size=len(run.game_keys),
                observed_at=observed_at,
                from_time=run.started,
                to_time=run.ended,
                limitations=("Series grouping uses a name stem, not a verified series key",),
                app_ids=tuple(
                    app for key in run.game_keys if (app := by_key[key].app_id) is not None
                ),
            )
        )
    refs.append(
        observation(
            "adoption_days_since_release",
            "Days from release to first play",
            None,
            unit="days",
            source="none",
            sample_size=0,
            limitations=("Release dates are unavailable",),
        )
    )
    for (year, source), count in sorted(sequence.first_plays_by_year_source.items()):
        refs.append(
            observation(
                f"first_plays:{year}:{source}",
                f"New games started in {year} on {_SOURCE_NAMES.get(source, source)}",
                count,
                unit="games",
                source="trajectory",
                sample_size=count,
                observed_at=observed_at,
            )
        )
    text_games = [by_key[key] for key in defined_labels if key in by_key]
    defined_total = sum(t.defined_by_source.get("psn", 0) for t in text_games)
    earned_total = sum(t.earned_by_source.get("psn", 0) for t in text_games)
    if defined_total >= _MODE_LIFT_MIN_DEFINED and earned_total > 0:
        defined_counts: Counter[str] = Counter()
        for key in defined_labels:
            if key in by_key:
                defined_counts.update(defined_labels[key])
        for label, defined_count in sorted(defined_counts.items()):
            if defined_count < 1:
                continue
            earned_count = sum(t.mode_label_counts.get(label, 0) for t in text_games)
            lift = (earned_count / earned_total) / (defined_count / defined_total)
            refs.append(
                observation(
                    f"mode_lift:{label}",
                    f"{label.replace('-', ' ').capitalize()} trophies: "
                    "share earned vs share available",
                    round(min(_MODE_LIFT_CAP, lift), 2),
                    unit="ratio",
                    source="playstation_trophy",
                    sample_size=earned_count,
                    eligible_count=defined_count,
                    observed_at=observed_at,
                    limitations=("Earned labels describe past play, not current intent",),
                )
            )
        labelled = sum(t.labelled_earned_by_source.get("psn", 0) for t in text_games)
        refs.append(
            observation(
                "mode_unknown_share",
                "Trophies with no mode label",
                round(1 - labelled / earned_total, 3),
                unit="ratio",
                source="playstation_trophy",
                sample_size=earned_total,
                observed_at=observed_at,
            )
        )
    earned_all = sum(sum(t.earned_by_source.values()) for t in trajectories)
    connected = any(source != "steam" for t in trajectories for source in t.earned_by_source)
    refs.append(
        observation(
            "rejected_unlock_events",
            "Rejected or duplicate unlock timestamps",
            rejected_events,
            unit="events",
            source="connected_unlock" if connected else "steam_unlock",
            sample_size=earned_all + rejected_events,
        )
    )
    refs.append(
        observation(
            "unmapped_trophy_events",
            "Earned trophies with no resolvable game",
            unmapped_trophy_events,
            unit="events",
            source="playstation_trophy",
            sample_size=unmapped_trophy_events,
        )
    )
    return tuple(refs)


# --- per-game internal ref --------------------------------------------------------


def _plain(value: object) -> object:
    """JSON-plain copy for EvidenceRef.detail: datetimes to ISO strings, mappings to dicts."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def trajectory_ref(t: GameTrajectory, call: ArchetypeCall) -> EvidenceRef:
    """Private per-game ref (kind "game_trajectory"); never projected to the public evidence."""
    detail = {name: _plain(getattr(t, name)) for name in t.__dataclass_fields__}
    detail.update({"archetype": call.label, "rule_id": call.rule_id, "fired": _plain(call.fired)})
    return EvidenceRef(
        f"game_trajectory:{t.game_key}",
        "game_trajectory",
        "trajectory",
        (t.app_id,) if t.app_id is not None else (),
        t.last_unlock_at,
        sum(t.earned_by_source.values()),
        None,
        "limited",
        detail,
    )
