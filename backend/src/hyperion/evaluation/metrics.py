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
    history = [
        r
        for r in rows
        if r.visible and exposure.get((r.outcome.run_id, r.outcome.app_id)) == r.shown_at
    ]

    def awareness_keys(row: StudyOutcome) -> tuple[tuple[str, str], ...]:
        app = row.outcome.app_id
        keys = (("app", str(app)),)
        return keys + (("title_group", title_groups[app]),) if app in title_groups else keys

    first_awareness: dict[tuple[str, str], datetime] = {}
    first_known: dict[tuple[str, str], datetime] = {}
    for row in history:
        for key in awareness_keys(row):
            first_awareness[key] = min(first_awareness.get(key, row.awareness_at), row.awareness_at)
            if row.already_known:
                first_known[key] = min(first_known.get(key, row.awareness_at), row.awareness_at)
    # Knowledge is chronological, not list-order dependent. A later known report
    # cannot rewrite an earlier unexpected response; follow-ups retain their
    # original awareness timestamp. Attribution is unnecessary to establish awareness.
    eligible = [
        row
        for row in history
        if row.attributed
        and not row.already_known
        and all(
            first_awareness[key] == row.awareness_at
            and (key not in first_known or first_known[key] > row.awareness_at)
            for key in awareness_keys(row)
        )
    ]

    acted = {
        r.outcome.app_id for r in eligible if r.outcome.unexpected and r.outcome.action in ACTED
    }
    apps = {r.outcome.app_id for r in eligible}
    observed = {
        r.outcome.app_id
        for r in eligible
        if r.outcome.action in ACTED | {"not_tried_reported", "not_bought_reported"}
    }

    def title_count(app_ids: set[int]) -> int | None:
        # App identity does not establish title/edition identity.
        return (
            len({title_groups[app] for app in app_ids}) if app_ids <= title_groups.keys() else None
        )

    acted_titles = title_count(acted)
    observed_titles = title_count(observed)
    return {
        "acted_unexpected_titles": acted_titles,
        "acted_unexpected_app_ids": len(acted),
        "acted_title_group_annotated_app_ids": len(acted & title_groups.keys()),
        "acted_title_group_annotation_denominator": len(acted),
        "eligible_reports": len(eligible),
        "eligible_titles": title_count(apps),
        "eligible_app_ids": len(apps),
        "title_group_annotated_app_ids": len(apps & title_groups.keys()),
        "title_group_annotation_denominator": len(apps),
        "observed_outcome_titles": observed_titles,
        "observed_outcome_app_ids": len(observed),
        "interval95": wilson_interval(acted_titles, observed_titles)
        if acted_titles is not None and observed_titles is not None
        else None,
        "interval_method": "wilson95_on_explicit_outcome_titles_only",
        "study_stage": "zero_observed_outcomes"
        if not observed
        else "incomplete_title_annotations"
        if acted_titles is None or observed_titles is None
        else "prospective_observed_outcomes",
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
