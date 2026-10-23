"""A cited completion record excludes a candidate only while its reported state is unknown."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from hyperion.evidence import CompletionSignal
from hyperion.preferences.contracts import UserGameState
from hyperion.recommender.policy import CandidatePolicyFacts, eligibility
from hyperion.recommender.run_adapter import build_generated_run
from tests.recommender.test_pipeline_parity import cand, data, rank, req
from tests.recommender.test_policy import candidate

WHEN = datetime(2021, 12, 25, tzinfo=UTC)
SIGNAL = CompletionSignal(
    "xbox",
    "completion_unlock",
    "552499398:9",
    WHEN,
    "Discovered the True Threat to Sera",
    "Completed all Acts of the Campaign (Any difficulty)",
)


@pytest.mark.parametrize("state", [None, "unknown"])
def test_observed_completion_excludes_while_state_is_unknown(state):
    facts = CandidatePolicyFacts(explicit_state=state, completion=SIGNAL)
    assert eligibility(candidate(), facts) == ("observed_completed",)


@pytest.mark.parametrize("state", ["playing", "paused", "dropped", "unplayed"])
def test_any_reported_state_outranks_the_observed_completion(state):
    facts = CandidatePolicyFacts(explicit_state=state, completion=SIGNAL)
    assert eligibility(candidate(), facts) == ()


def test_reported_completion_keeps_its_own_code_and_no_signal_means_no_code():
    assert eligibility(
        candidate(), CandidatePolicyFacts(explicit_state="completed", completion=SIGNAL)
    ) == ("explicit_completed",)
    assert eligibility(candidate(), CandidatePolicyFacts()) == ()


def test_pipeline_cites_the_record_in_the_excluded_trace_and_counts_it():
    inputs = replace(data(membership=frozenset({10, 11})), completions={10: (SIGNAL,)})
    traces = rank([cand(10), cand(11)], inputs, req(scope="library"))
    excluded = traces_by_app(traces)[10]
    assert not excluded.eligible and excluded.exclusion_codes == ("observed_completed",)
    (ref,) = excluded.evidence_refs
    assert ref.kind == "completion_unlock" and ref.source == "observed_play"
    assert ref.app_ids == (10,) and ref.observed_at == WHEN and ref.strength == "supported"
    assert ref.detail["name"] == SIGNAL.name and ref.detail["basis"] == "completion_unlock"
    assert ref.detail["unlocked_at"] == WHEN.isoformat()
    run = build_generated_run(traces, inputs, req(scope="library"), notes=(), sampling_seed="s")
    assert run.exclusions_summary["observed_completed"] == 1
    assert [item.app_id for item in run.items] == [11]


def test_a_reported_resume_state_keeps_the_game_eligible_without_a_citation():
    inputs = replace(
        data(membership=frozenset({10}), states={10: UserGameState(10, status="playing")}),
        completions={10: (SIGNAL,)},
    )
    trace = traces_by_app(rank([cand(10)], inputs, req(scope="library")))[10]
    assert trace.eligible and trace.exclusion_codes == ()
    assert all(ref.kind != "completion_unlock" for ref in trace.evidence_refs)


def traces_by_app(traces):
    return {trace.app_id: trace for trace in traces}
