from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import TypeAdapter
from tests.recommender.test_pipeline_parity import cand, data, feature, rank, req

from hyperion.decision.evidence_rules import render_reason
from hyperion.evaluation.metrics import (
    Outcome,
    StudyOutcome,
    distinct_acted_unexpected,
    study_outcomes,
)
from hyperion.evaluation.runner import audit_run
from hyperion.evidence import EvidenceRef
from hyperion.recommender.run_adapter import build_generated_run


def explicit_fixture():
    public = feature(10, ("JRPG",))
    candidate = replace(cand(10, ("JRPG",), facets=("jrpg",)), feature_hash=public.feature_hash)
    inputs = data(weights={"jrpg": 2, "rts": 2}, revision=4)
    traces = rank([candidate], inputs)
    run = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="fixed", candidates=(candidate,)
    )
    return run, inputs, {public.feature_hash: public}


def test_supported_explicit_interest_has_no_claim_or_lineage_violation():
    run, inputs, index = explicit_fixture()
    result = audit_run(run, inputs, req(), index, {})
    assert result["unsupported_claims"] == result["lineage_violations"] == 0
    assert run.items[0].explanation["facts"][0]["kind"] == "explicit_interest"


@pytest.mark.parametrize(
    "change",
    [
        {"detail": {"facet_id": "not_declared", "facet": "not declared"}},
        {"detail": {"revision": 999}},
        {"detail": {"candidate_feature_hash": "wrong-feature"}},
        {"detail": {"facet_id": "rts", "facet": "rts"}},
        {"detail": {"facet": "invented displayed facet"}},
        {"source": "catalog"},
        {"kind": "unverified_interest"},
        {"app_ids": (99,)},
    ],
)
def test_consistent_false_explicit_fact_and_rerendered_reason_are_rejected(change):
    run, inputs, index = explicit_fixture()
    adapter = TypeAdapter(tuple[EvidenceRef, ...])
    facts = adapter.validate_python(tuple(dict(fact) for fact in run.items[0].explanation["facts"]))
    detail = {**facts[0].detail, **change.get("detail", {})}
    false_fact = replace(
        facts[0], **{key: value for key, value in change.items() if key != "detail"}, detail=detail
    )
    explanation = {
        **run.items[0].explanation,
        "facts": adapter.dump_python((false_fact,), mode="json"),
    }
    altered = replace(
        run,
        items=(
            replace(
                run.items[0], explanation=explanation, shown_reason=render_reason((false_fact,))
            ),
        ),
    )
    assert audit_run(altered, inputs, req(), index, {})["unsupported_claims"] > 0


@pytest.mark.parametrize("weight", [1.0, 0.25])
def test_interest_requires_current_positive_declaration(weight):
    run, inputs, index = explicit_fixture()
    changed = replace(
        inputs, preferences=replace(inputs.preferences, facet_weights={"jrpg": weight})
    )
    assert audit_run(run, changed, req(), index, {})["unsupported_claims"] > 0


def test_interest_candidate_and_current_declaration_identity_are_checked():
    run, inputs, index = explicit_fixture()
    unrelated = {key: replace(public, app_id=99) for key, public in index.items()}
    assert audit_run(run, inputs, req(), unrelated, {})["unsupported_claims"] > 0
    stale = replace(inputs, preferences=replace(inputs.preferences, revision=999))
    assert audit_run(run, stale, req(), index, {})["unsupported_claims"] > 0


NOW = datetime(2026, 10, 15, tzinfo=UTC)


def report(app, day, *, known=False, action="started_reported", attributed=True):
    shown = NOW + timedelta(days=day)
    return StudyOutcome(
        Outcome(f"r{day}-{app}", app, action, not known),
        shown,
        shown + timedelta(seconds=1),
        shown + timedelta(seconds=2),
        attributed,
        known,
    )


def study(rows, groups):
    return study_outcomes(
        rows,
        groups,
        visible_exposures={(row.outcome.run_id, row.outcome.app_id): row.shown_at for row in rows},
    )


@pytest.mark.parametrize("later_app,groups", [(10, {10: "same"}), (11, {10: "same", 11: "same"})])
def test_earlier_known_title_cannot_become_later_unexpected_win(later_app, groups):
    earlier = report(10, 0, known=True, attributed=False)
    later = report(later_app, 1)
    result = study([later, earlier], groups)
    assert result["acted_unexpected_titles"] == result["acted_unexpected_app_ids"] == 0
    assert result["eligible_reports"] == 0
    assert distinct_acted_unexpected([earlier.outcome, later.outcome]) == 1


@pytest.mark.parametrize("later_app,groups", [(10, {10: "same"}), (11, {10: "same", 11: "same"})])
def test_future_known_report_does_not_erase_earlier_unexpected_action(later_app, groups):
    earlier = report(10, 0)
    later = report(later_app, 1, known=True)
    result = study([later, earlier], groups)
    assert result["acted_unexpected_titles"] == result["acted_unexpected_app_ids"] == 1
    assert result["eligible_reports"] == 1


def test_earlier_introduction_cannot_be_recounted_as_unexpected_on_later_exposure():
    earlier = report(10, 0, action="intended_play", attributed=False)
    later = report(10, 1)
    assert study([later, earlier], {10: "same"})["acted_unexpected_titles"] == 0
    followup = replace(
        later,
        outcome=replace(later.outcome, run_id=earlier.outcome.run_id),
        shown_at=earlier.shown_at,
        awareness_at=earlier.awareness_at,
    )
    assert study([earlier, followup], {10: "same"})["acted_unexpected_titles"] == 1


def test_no_inferred_edition_identity_or_cross_title_awareness():
    rows = [report(10, 0, known=True), report(11, 1)]
    unknown = study(rows, {})
    assert unknown["acted_unexpected_titles"] is None
    assert unknown["acted_unexpected_app_ids"] == 1
    assert study(rows, {10: "a", 11: "b"})["acted_unexpected_titles"] == 1
