"""Typed evidence policies cannot inherit certainty from a score or free prose."""

from dataclasses import replace

import pytest

from hyperion.decision.evidence_rules import DecisionEvidence, classify_evidence, render_reason
from hyperion.decision.verdicts import Verdict
from hyperion.evidence import EvidenceRef
from hyperion.recommender.run_adapter import build_generated_run
from tests.recommender.test_pipeline_parity import V1, cand, data, feature, rank, req


def item(sources=(), *, membership=None, weights=None, candidate=None, request=None):
    inputs = data(sources, membership=membership, weights=weights)
    candidate = candidate or cand(10, ("JRPG",), facets=("jrpg",))
    request = request or req()
    traces = rank([candidate], inputs, request, sources)
    run = build_generated_run(
        traces, inputs, request, notes=(), sampling_seed="same", candidates=(candidate,)
    )
    return run.items[0], traces


def test_relative_winner_without_sources_stays_unknown():
    assessment = classify_evidence(DecisionEvidence("unowned", None, False, (), None))
    assert assessment.verdict == Verdict.WAIT_FOR_SALE
    assert assessment.evidence_strength == "unknown"


@pytest.mark.parametrize("ownership", ["owned", "unowned", "unknown"])
def test_explicit_interest_strength_does_not_erase_ownership(ownership):
    membership = {"owned": frozenset({10}), "unowned": frozenset(), "unknown": None}[ownership]
    pick, _ = item(membership=membership, weights={"jrpg": 2})
    assert pick.explanation["strength"] == "supported"
    assert (
        pick.verdict
        == {"owned": "PLAY_NEXT", "unowned": "BUY_OR_WISHLIST", "unknown": "WAIT_FOR_SALE"}[
            ownership
        ]
    )
    assert pick.explanation["external_action"] == "Check on Steam"
    if ownership == "unknown":
        assert pick.section == "Worth exploring"


def test_two_titles_must_share_the_actual_cited_facet():
    same, _ = item((feature(1, ("JRPG",)), feature(2, ("JRPG",))))
    different, _ = item(
        (feature(1, ("JRPG",)), feature(2, ("RTS",))),
        candidate=cand(10, ("JRPG", "RTS"), facets=("jrpg",)),
    )
    assert same.explanation["strength"] == "supported"
    assert different.explanation["strength"] == "limited"
    assert same.explanation["source_count"] == 2
    assert same.explanation["coverage_denominator"] is None
    assert same.explanation["coverage"] is None
    assert "jrpg" in same.shown_reason.lower()


def test_many_vector_contributors_do_not_prove_a_shared_facet():
    pick, _ = item(
        (feature(1, ("Other",), V1), feature(2, ("Different",), V1)),
        candidate=cand(10, ("Unrelated",), V1),
    )
    assert pick.explanation["strength"] == "limited"
    assert "aggregate" in pick.shown_reason
    assert "Similar to 1" not in pick.shown_reason


def test_one_title_multiple_observations_and_free_strings_cannot_upgrade_strength():
    ref = EvidenceRef(
        "fake",
        "played_tag_overlap",
        "observed_play",
        (1, 1),
        None,
        9999,
        1.0,
        "supported",
        {"facet": "JRPG"},
    )
    assessment = classify_evidence(DecisionEvidence("owned", "dropped", True, (ref,), 0.99))
    assert assessment.evidence_strength == "limited"
    assert assessment.verdict == Verdict.WAIT_FOR_SALE
    assert assessment.reason_codes == ("played_tag_overlap",)
    assert render_reason(
        (
            EvidenceRef(
                "text",
                "ranked champion",
                "genre penalty",
                (),
                None,
                99,
                1.0,
                "supported",
                {"reason": "you play online"},
            ),
        )
    ) == ("An exploratory pick; evidence is limited.")


@pytest.mark.parametrize(
    "status,excluded,enjoyment,expected",
    [
        ("dropped", False, None, "WAIT_FOR_SALE"),
        ("played_elsewhere", False, None, "ALREADY_PLAYED_RISK"),
        ("unknown", True, None, "LIKELY_BOUNCE"),
        ("unknown", False, "not_for_me", "LIKELY_BOUNCE"),
        ("completed", False, None, "WAIT_FOR_SALE"),
    ],
)
def test_only_explicit_testimony_creates_history(status, excluded, enjoyment, expected):
    assessment = classify_evidence(
        DecisionEvidence("owned", status, False, (), None, excluded=excluded, enjoyment=enjoyment)
    )
    assert assessment.verdict == expected
    assert assessment.actionable == (status == "dropped")


def test_owned_sparse_pick_explores_backlog_and_keeps_scores_and_seed():
    pick, traces = item(membership=frozenset({10}))
    assert pick.section == "Explore your backlog"
    assert pick.score == traces[0].adjusted_score
    assert pick.rank == 1
    assert pick.explanation["risk"] is None
    assert pick.explanation["best_time_to_play"] is None


def test_recent_zero_never_borrows_lifetime_reason():
    sources = (feature(1, ("Other",), (0.0, 1.0) + (0.0,) * 382), feature(2, ("Other",), V1))
    pick, _ = item(sources, candidate=cand(10, ("Different",), V1), request=req(mode="mood"))
    assert pick.explanation["strength"] == "unknown"
    assert "aggregate" not in pick.shown_reason


def test_rejected_cited_source_cannot_support_reason():
    from hyperion.preferences.contracts import UserGameState

    sources = (feature(1, ("JRPG",)), feature(2, ("JRPG",)))
    inputs = data(sources, states={1: UserGameState(1, enjoyment="not_for_me")})
    candidate = cand(10, ("JRPG",), facets=("jrpg",))
    traces = rank([candidate], inputs, req(), sources)
    pick = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="same", candidates=(candidate,)
    ).items[0]
    assert pick.explanation["strength"] == "limited"
    assert all(1 not in fact["app_ids"] for fact in pick.explanation["facts"])


def test_missing_candidate_facts_fail_closed_without_affecting_order():
    sources = (feature(1, ("JRPG",)), feature(2, ("JRPG",)))
    inputs = data(sources)
    traces = rank([cand(10)], inputs, req(), sources)
    pick = build_generated_run(traces, inputs, req(), notes=(), sampling_seed="same").items[0]
    assert pick.explanation["strength"] == "unknown"
    assert pick.app_id == traces[0].app_id


def test_stale_eligible_trace_cannot_issue_a_now_completed_title():
    from hyperion.preferences.contracts import UserGameState

    candidate = cand(10)
    inputs = data()
    traces = rank([candidate], inputs)
    updated = replace(inputs, game_states={10: UserGameState(10, status="completed")})
    run = build_generated_run(
        traces, updated, req(), notes=(), sampling_seed="same", candidates=(candidate,)
    )
    assert run.items == ()


def test_canonical_narrator_projection_drops_caller_traits_and_prose():
    from hyperion.narrator.evidence import canonical_narrator_evidence

    pick, _ = item(weights={"jrpg": 2})
    poisoned = replace(
        pick,
        shown_reason="you play online",
        reasons=("ranked champion",),
        explanation={
            **pick.explanation,
            "difficulty": "hardcore",
            "risk": "genre penalty",
            "strength": "probability 100%",
        },
    )
    payload = canonical_narrator_evidence(poisoned)
    assert payload == canonical_narrator_evidence(pick)
    assert not any(
        term in str(payload)
        for term in ("ranked champion", "you play online", "hardcore", "genre penalty", "100%")
    )


async def test_canonical_narration_is_disabled_until_trusted_lookup():
    from hyperion.narrator.caller import NarratorUnavailableError
    from hyperion.narrator.evidence import narrate_saved_item

    pick, _ = item()
    with pytest.raises(NarratorUnavailableError, match="trusted saved-item lookup"):
        await narrate_saved_item(pick)


def test_review_ratio_length_and_arbitrary_trace_prose_are_not_personal_traits():
    inputs = data()
    candidate = replace(cand(10), positive_ratio=1.0, hltb_main_hours=200.0)
    trace = rank([candidate], inputs)[0]
    poisoned = replace(
        trace,
        adjustments=({"reason": "ranked champion genre penalty"},),
        evidence_refs=trace.evidence_refs
        + (
            EvidenceRef(
                "fake",
                "online_player",
                "catalog",
                (10,),
                None,
                999,
                1.0,
                "supported",
                {"difficulty": "expert"},
            ),
        ),
    )
    run = build_generated_run(
        (poisoned,), inputs, req(), notes=(), sampling_seed="same", candidates=(candidate,)
    )
    pick = run.items[0]
    assert pick.explanation["strength"] == "unknown"
    assert pick.explanation["risk"] is None
    assert pick.explanation["best_time_to_play"] is None
    assert pick.shown_reason == "An exploratory pick; evidence is limited."


def test_resume_wording_has_a_direct_user_report_citation():
    from hyperion.preferences.contracts import UserGameState

    inputs = data(states={10: UserGameState(10, revision=3, status="paused")})
    candidate = cand(10)
    traces = rank([candidate], inputs)
    pick = build_generated_run(
        traces, inputs, req(), notes=(), sampling_seed="same", candidates=(candidate,)
    ).items[0]
    reports = [ref for ref in pick.explanation["facts"] if ref["kind"] == "user_report"]
    assert reports and reports[0]["detail"]["status"] == "paused"
    assert reports[0]["detail"]["revision"] == 3
    assert reports[0]["source"] == "user_report"


def test_declared_preference_is_one_source_without_inventing_observations():
    pick, _ = item(weights={"jrpg": 2})
    assert pick.explanation["source_count"] == 1
    assert pick.explanation["sample_size"] == 0
    assert pick.explanation["observed_title_count"] == 0


def test_native_catalog_source_is_never_described_as_a_steam_app():
    ref = EvidenceRef(
        "played-native",
        "played_tag_overlap",
        "observed_play",
        (-17, 20),
        None,
        2,
        None,
        "supported",
        {"facet": "RPG"},
    )
    reason = render_reason((ref,))
    assert "Steam app -17" not in reason
    assert "PlayStation catalog title" in reason
    assert "Steam app 20" in reason
