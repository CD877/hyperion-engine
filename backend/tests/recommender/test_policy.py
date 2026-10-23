"""Explicit testimony is authoritative; neutral observations do not infer state."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from hyperion.recommender.contracts import Candidate
from hyperion.recommender.policy import CandidatePolicyFacts, eligibility, preference_adjustments


def candidate(app=10, channel="backlog"):
    return Candidate(
        app, str(app), (), ("RPG",), ("jrpg",), 100, 0.8, 20.0, "owned", (channel,), str(app)
    )


def test_inactive_half_hltb_is_not_completed_or_disliked():
    facts = CandidatePolicyFacts(
        playtime_minutes=600, last_played=datetime(2020, 1, 1, tzinfo=UTC), hltb_main_hours=20.0
    )
    assert eligibility(candidate(), facts) == ()


@pytest.mark.parametrize(
    "facts,code",
    [
        (CandidatePolicyFacts(excluded=True), "explicit_exclusion"),
        (CandidatePolicyFacts(explicit_state="completed"), "explicit_completed"),
        (CandidatePolicyFacts(explicit_state="played_elsewhere"), "reported_played_elsewhere"),
        (CandidatePolicyFacts(enjoyment="not_for_me"), "reported_not_for_me"),
    ],
)
def test_explicit_state_blocks_all_channels(facts, code):
    for channel in ("backlog", "interest", "explore", "familiar", "recent", "compatible"):
        assert eligibility(candidate(channel=channel), facts) == (code,)


def test_a_full_unlock_ratio_alone_is_not_completion():
    # Only a cited completion record (profile.completion) may exclude; counts never do here.
    assert eligibility(candidate(), CandidatePolicyFacts(playtime_minutes=6000)) == ()


@pytest.mark.parametrize("state", ["playing", "paused", "dropped", "unknown", "unplayed"])
def test_resume_states_are_eligible(state):
    assert eligibility(candidate(), CandidatePolicyFacts(explicit_state=state)) == ()


def test_soft_facets_never_exclude_and_aggregate_is_capped():
    assert eligibility(candidate(), CandidatePolicyFacts(averse_facets=("jrpg",))) == ()
    multiplier, factors = preference_adjustments(candidate(), {"jrpg": 0.01}, 3)
    assert multiplier == 0.25 and factors[0]["factor"] == 0.01
    multiplier, factors = preference_adjustments(
        replace(candidate(), facets=("jrpg", "rts")), {"jrpg": 4, "rts": 4}, 4
    )
    assert multiplier == 4 and len(factors) == 3
