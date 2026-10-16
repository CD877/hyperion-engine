from datetime import UTC, datetime, timedelta

import pytest

from hyperion.evaluation.dataset import SplitEvent, split_events
from hyperion.evaluation.metrics import (
    Outcome,
    StudyOutcome,
    distinct_acted_unexpected,
    study_outcomes,
)

NOW = datetime(2026, 10, 15, tzinfo=UTC)


def test_repeat_reaction_does_not_count_three_acted_picks():
    rows = [
        Outcome("r1", 10, "started_reported", True),
        Outcome("r1", 10, "bought_reported", True),
        Outcome("r2", 10, "started_reported", True),
    ]
    assert distinct_acted_unexpected(rows) == 1


def test_interest_click_is_not_an_acted_pick():
    assert (
        distinct_acted_unexpected(
            [
                Outcome("r", 10, k, True)
                for k in (
                    "intended_play",
                    "wishlisted_reported",
                    "store_opened",
                    "playtime_increased",
                    "ownership_first_seen",
                )
            ]
        )
        == 0
    )


def test_study_requires_prospective_visible_attributed_outcomes_and_title_dedup():
    def row(app=10, *, attributed=True, **kw):
        return StudyOutcome(
            Outcome("r", app, "started_reported", True),
            NOW,
            NOW + timedelta(seconds=1),
            NOW + timedelta(seconds=2),
            attributed,
            False,
            **kw,
        )

    result = study_outcomes(
        [row(), row(11), row(12, visible=False)],
        {10: "edition", 11: "edition"},
        visible_exposures={("r", 10): NOW, ("r", 11): NOW, ("r", 12): NOW},
    )
    assert result["acted_unexpected_titles"] == 1
    assert result["eligible_reports"] == 2
    assert result["interval_method"] == "wilson95_on_explicit_outcome_titles_only"
    assert study_outcomes([row(attributed=False)], {})["acted_unexpected_titles"] == 0


def test_outcome_before_exposure_and_retrospective_unexpected_are_rejected():
    with pytest.raises(ValueError, match="chronology"):
        StudyOutcome(
            Outcome("r", 10, "bought_reported", True),
            NOW,
            NOW,
            NOW - timedelta(seconds=1),
            True,
            False,
        )
    with pytest.raises(ValueError, match="chronology"):
        StudyOutcome(
            Outcome("r", 10, "bought_reported", True),
            NOW,
            NOW + timedelta(seconds=3),
            NOW + timedelta(seconds=2),
            True,
            False,
        )


def test_chronological_splits_reject_same_item_across_boundaries():
    rows = [
        SplitEvent("a", "r", 10, NOW),
        SplitEvent("b", "s", 11, NOW + timedelta(days=1)),
        SplitEvent("c", "t", 12, NOW + timedelta(days=2)),
    ]
    assert tuple(
        len(s) for s in split_events(rows, NOW + timedelta(days=1), NOW + timedelta(days=2))
    ) == (1, 1, 1)
    with pytest.raises(ValueError, match="run item"):
        split_events(
            [rows[0], SplitEvent("b", "r", 10, NOW + timedelta(days=1))],
            NOW + timedelta(days=1),
            NOW + timedelta(days=2),
        )
    with pytest.raises(ValueError, match="duplicate event"):
        split_events([rows[0], rows[0]], NOW + timedelta(days=1), NOW + timedelta(days=2))


def test_relevance_metrics_never_treat_unlabeled_as_negative():
    from hyperion.evaluation.metrics import ranking_metrics

    unknown = ranking_metrics(tuple(range(10)), tuple(range(20)), None, frozenset(range(20)))
    assert unknown["precision_at10"] is None and unknown["recall_at300"] is None
    partial = ranking_metrics(
        tuple(range(10)), tuple(range(20)), {0: 1, 99: 1}, frozenset(range(20))
    )
    assert partial["precision_at10"] is None
    assert partial["recall_at300"] == 0.5
    assert partial["catalog_covered_positives"] == 1
    labeled = ranking_metrics(
        tuple(range(10)), tuple(range(20)), {i: int(i < 2) for i in range(10)}, frozenset(range(20))
    )
    assert labeled["precision_at10"] == 0.2 and labeled["ndcg_at10"] == 1
