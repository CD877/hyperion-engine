from datetime import UTC, datetime, timedelta

from hyperion.evaluation.metrics import Outcome, StudyOutcome, study_outcomes


def test_unsaved_visible_assertion_cannot_satisfy_full_study_gate():
    now = datetime(2026, 10, 15, tzinfo=UTC)
    row = StudyOutcome(
        Outcome("r", 10, "started_reported", True),
        now,
        now + timedelta(seconds=1),
        now + timedelta(seconds=2),
        True,
        False,
    )
    assert study_outcomes([row], {})["acted_unexpected_titles"] == 0


def test_intention_without_observed_outcome_supplies_no_negative_denominator():
    now = datetime(2026, 10, 15, tzinfo=UTC)
    row = StudyOutcome(
        Outcome("r", 10, "intended_play", True),
        now,
        now + timedelta(seconds=1),
        now + timedelta(seconds=2),
        True,
        False,
    )
    result = study_outcomes([row], {}, visible_exposures={("r", 10): now})
    assert result["observed_outcome_titles"] == 0
    assert result["interval95"] is None
