"""Count explicitly observed/reported facts; missing outcomes never become negatives."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from math import isfinite, log2, sqrt

ACTED = frozenset({"started_reported", "bought_reported"})


@dataclass(frozen=True)
class Outcome:
    run_id: str
    app_id: int
    action: str
    unexpected: bool


def distinct_acted_unexpected(rows: Iterable[Outcome]) -> int:
    """Basic report counter; prospective provenance is required by study_outcomes."""
    return len({r.app_id for r in rows if r.unexpected and r.action in ACTED})


@dataclass(frozen=True)
class StudyOutcome:
    outcome: Outcome
    shown_at: datetime
    awareness_at: datetime
    action_at: datetime
    attributed: bool
    already_known: bool
    visible: bool = True

    def __post_init__(self) -> None:
        if (
            any(t.utcoffset() is None for t in (self.shown_at, self.awareness_at, self.action_at))
            or not self.shown_at <= self.awareness_at < self.action_at
        ):
            raise ValueError("invalid prospective chronology")


def wilson_interval(successes: int, total: int) -> tuple[float, float] | None:
    if not 0 <= successes <= total:
        raise ValueError("invalid count denominator")
    if not total:
        return None
    z = 1.959963984540054
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    radius = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return max(0.0, centre - radius), min(1.0, centre + radius)


def study_outcomes(
    rows: Iterable[StudyOutcome],
    title_groups: Mapping[int, str],
    *,
    visible_exposures: Mapping[tuple[str, int], datetime] | None = None,
) -> dict[str, object]:
    exposure = visible_exposures or {}
    eligible = [
        r
        for r in rows
        if r.visible
        and r.attributed
        and not r.already_known
        and exposure.get((r.outcome.run_id, r.outcome.app_id)) == r.shown_at
    ]

    def key(row: StudyOutcome) -> str:
        return title_groups.get(row.outcome.app_id, f"app:{row.outcome.app_id}")

    acted = {key(r) for r in eligible if r.outcome.unexpected and r.outcome.action in ACTED}
    titles = {key(r) for r in eligible}
    observed = {
        key(r)
        for r in eligible
        if r.outcome.action in ACTED | {"not_tried_reported", "not_bought_reported"}
    }
    return {
        "acted_unexpected_titles": len(acted),
        "eligible_reports": len(eligible),
        "eligible_titles": len(titles),
        "observed_outcome_titles": len(observed),
        "interval95": wilson_interval(len(acted), len(observed)),
        "interval_method": "wilson95_on_explicit_outcome_titles_only",
        "superiority": "unassessed",
    }


def ranking_metrics(
    ranked: tuple[int, ...],
    candidates: tuple[int, ...],
    relevance: Mapping[int, float] | None,
    catalog: frozenset[int],
) -> dict[str, object]:
    if relevance is None:
        return {
            "precision_at10": None,
            "ndcg_at10": None,
            "recall_at300": None,
            "labeled_positives": None,
            "catalog_covered_positives": None,
        }
    if any(not isfinite(v) or v < 0 for v in relevance.values()):
        raise ValueError("finite nonnegative relevance labels required")
    positives = {app for app, value in relevance.items() if value > 0}
    top = ranked[:10]
    complete = len(top) == 10 and all(app in relevance for app in top)
    ideal = sum(
        (2**value - 1) / log2(i + 2)
        for i, value in enumerate(sorted(relevance.values(), reverse=True)[:10])
    )
    dcg = (
        sum((2 ** relevance[app] - 1) / log2(i + 2) for i, app in enumerate(top)) if complete else 0
    )
    return {
        "precision_at10": sum(app in positives for app in top) / 10 if complete else None,
        "ndcg_at10": dcg / ideal if complete and ideal else None,
        "recall_at300": len(positives & set(candidates[:300])) / len(positives)
        if positives
        else None,
        "labeled_positives": len(positives),
        "catalog_covered_positives": len(positives & catalog),
        "labeled_pool_size": len(relevance),
    }
