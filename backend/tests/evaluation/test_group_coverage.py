from datetime import UTC, datetime, timedelta

import pytest
from tests.recommender.test_pipeline_parity import cand, data, feature, rank, req

from hyperion.evaluation.metrics import (
    Outcome,
    StudyOutcome,
    distinct_acted_unexpected,
    study_outcomes,
)
from hyperion.evaluation.runner import audit_run
from hyperion.recommender.run_adapter import build_generated_run


@pytest.mark.parametrize(
    "groups,expected,annotated",
    [
        ({}, None, 0),
        ({10: "same"}, None, 1),
        ({10: "same", 11: "same"}, 1, 2),
        ({10: "a", 11: "b"}, 0, 2),
    ],
)
def test_edition_audit_requires_complete_explicit_annotation(groups, expected, annotated):
    sources = (feature(1, ("JRPG",)), feature(2, ("JRPG",)))
    inputs = data(sources)
    candidates = (cand(10, ("JRPG",)), cand(11, ("JRPG",)))
    traces = rank(list(candidates), inputs, features=sources)
    generated = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="fixed", candidates=candidates
    )
    index = {f.feature_hash: f for f in sources}
    for trace in traces:
        index[trace.feature_hash] = feature(trace.app_id, ("JRPG",))
    result = audit_run(generated, inputs, req(), index, groups)
    assert result["edition_duplicates"] == expected
    assert result["app_id_duplicates"] == 0
    assert result["title_group_annotated_items"] == annotated
    assert result["title_group_annotation_denominator"] == 2


@pytest.mark.parametrize(
    "groups,expected,annotated",
    [
        ({}, None, 0),
        ({10: "same"}, None, 1),
        ({10: "same", 11: "same"}, 1, 2),
        ({10: "a", 11: "b"}, 2, 2),
    ],
)
def test_prospective_acted_titles_require_complete_explicit_annotation(groups, expected, annotated):
    now = datetime(2026, 10, 15, tzinfo=UTC)
    rows = [
        StudyOutcome(
            Outcome("r", app, "started_reported", True),
            now,
            now + timedelta(seconds=1),
            now + timedelta(seconds=2),
            True,
            False,
        )
        for app in (10, 11)
    ]
    result = study_outcomes(rows, groups, visible_exposures={("r", app): now for app in (10, 11)})
    assert result["acted_unexpected_titles"] == expected
    assert result["acted_unexpected_app_ids"] == 2
    assert result["acted_title_group_annotated_app_ids"] == annotated
    assert result["acted_title_group_annotation_denominator"] == 2
    assert result["superiority"] == "unassessed"
    if expected is None:
        assert result["interval95"] is None
        assert result["study_stage"] == "incomplete_title_annotations"
    assert distinct_acted_unexpected(row.outcome for row in rows) == 2


def test_empty_prospective_study_is_zero_observed_and_unassessed():
    result = study_outcomes([], {})
    assert result["acted_unexpected_titles"] == 0
    assert result["acted_unexpected_app_ids"] == 0
    assert result["study_stage"] == "zero_observed_outcomes"
    assert result["superiority"] == "unassessed"
