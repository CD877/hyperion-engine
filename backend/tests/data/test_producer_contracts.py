"""Producer invariants consumed by independent D/R/U implementations."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest


def test_unknown_ownership_remains_distinct_from_empty_complete_library():
    from hyperion.preferences.contracts import PreferencesOut
    from hyperion.profile.contracts import ProfileSnapshot
    from hyperion.profile.models import PlayerProfile
    from hyperion.recommender.contracts import RankingInputs

    snapshot = ProfileSnapshot(uuid4(), "p", PlayerProfile(101, datetime.now(UTC)), "b", 0, "1")
    inputs = RankingInputs(
        uuid4(), snapshot, PreferencesOut(), {}, "1", 0, 0, 0, frozenset(), "none", None, None, None
    )
    assert inputs.current_owned_app_ids is None
    assert replace(inputs, current_owned_app_ids=frozenset()).current_owned_app_ids == frozenset()


def test_scope_defaults_to_library_and_rejects_naive_server_time():
    from hyperion.recommender.contracts import RunContext, RunRequest

    assert RunRequest(uuid4(), "similar", RunContext(), datetime.now(UTC)).scope == "library"
    with pytest.raises(ValueError, match="UTC"):
        RunRequest(uuid4(), "similar", RunContext(), datetime(2026, 1, 1))


def test_evidence_leaf_is_reexported_without_duplicate_type():
    from hyperion.evidence import EvidenceRef
    from hyperion.recommender.contracts import EvidenceRef as RankingEvidence

    assert EvidenceRef is RankingEvidence


def test_profile_sources_preserve_per_game_support_without_copying_vectors():
    from hyperion.profile.contracts import ProfileSourceContribution

    source = ProfileSourceContribution(10, 0.7, (("RPG", 0.7),), (("jrpg", 0.7),), "a" * 64)
    assert source.app_id == 10 and source.feature_hash == "a" * 64
    assert source.tag_contributions == (("RPG", 0.7),)
    with pytest.raises(ValueError, match="weight"):
        replace(source, base_weight=-1)


def test_generated_run_rejects_dangling_display_reference():
    from hyperion.recommender.contracts import GeneratedRun

    with pytest.raises(ValueError, match="reference"):
        GeneratedRun((), (), "v1", {}, (), 10, (), (), (), (), "seed")


def test_generation_claim_key_includes_scope_incarnation_and_force_request():
    from hyperion.recommender.contracts import GenerationKey, RunContext

    key = GenerationKey(
        uuid4(),
        "p",
        "c",
        "b",
        "policy",
        1,
        2,
        "dismissals",
        "2026-10-15",
        "similar",
        "library",
        RunContext(),
    )
    assert key.normalized_key != replace(key, scope="discovery").normalized_key
    assert key.normalized_key != replace(key, auth_generation=uuid4()).normalized_key
    assert key.normalized_key != replace(key, forced_request_id=uuid4()).normalized_key


def test_recent_source_weight_is_retained_separately_and_nonnegative():
    from hyperion.profile.contracts import ProfileSourceContribution

    source = ProfileSourceContribution(10, 0.7, (), (), "a" * 64, recent_weight=12.0)
    assert source.base_weight == 0.7 and source.recent_weight == 12.0
    assert replace(source, base_weight=0).recent_weight == 12.0
    with pytest.raises(ValueError, match="weight"):
        replace(source, recent_weight=-1)
    with pytest.raises(ValueError, match="weight"):
        replace(source, recent_weight=float("nan"))


@pytest.mark.parametrize(
    "boundary",
    [
        "preferences",
        "evidence",
        "adjustments",
        "features",
        "explanation",
        "exclusions",
        "game_states",
    ],
)
def test_mapping_boundaries_defensively_snapshot_and_reject_direct_mutation(boundary):
    from hyperion.evidence import EvidenceRef
    from hyperion.preferences.contracts import PreferencesOut, UserGameState
    from hyperion.profile.contracts import ProfileSnapshot
    from hyperion.profile.models import PlayerProfile
    from hyperion.recommender.contracts import (
        CandidateTrace,
        GeneratedItem,
        GeneratedRun,
        RankingInputs,
    )

    original = {"weight": 1.0}
    if boundary == "preferences":
        value = PreferencesOut(facet_weights=original).facet_weights
    elif boundary == "evidence":
        value = EvidenceRef("e", "kind", "source", (), None, 0, None, "unknown", original).detail
    elif boundary in ("adjustments", "features"):
        trace = CandidateTrace(10, "unknown", (), True, (), 0, 0, 0, (original,), (), original, "h")
        value = trace.adjustments[0] if boundary == "adjustments" else trace.features
    elif boundary == "explanation":
        value = GeneratedItem(10, 1, 0, None, "why", (), original, "unknown", None, ()).explanation
    elif boundary == "exclusions":
        original = {"weight": 1}
        value = GeneratedRun(
            (), (), "v", original, (), None, (), (), (), (), "seed"
        ).exclusions_summary
    else:
        original = {10: UserGameState(10)}
        profile = ProfileSnapshot(uuid4(), "p", PlayerProfile(101, datetime.now(UTC)), "b", 0, "1")
        value = RankingInputs(
            uuid4(),
            profile,
            PreferencesOut(),
            original,
            "1",
            0,
            0,
            0,
            frozenset(),
            "none",
            None,
            None,
            None,
        ).game_states
    expected = dict(original)
    original.clear()
    assert dict(value) == expected
    key = next(iter(expected))
    with pytest.raises(TypeError):
        value[key] = None


@pytest.mark.parametrize("boundary", ["evidence", "adjustments", "explanation"])
def test_nested_boundary_values_are_immutable_and_detached_from_caller(boundary):
    from hyperion.evidence import EvidenceRef
    from hyperion.recommender.contracts import CandidateTrace, GeneratedItem

    nested = {"rows": [{"values": [1, 2]}]}
    if boundary == "evidence":
        value = EvidenceRef("e", "kind", "source", (), None, 0, None, "unknown", nested).detail
    elif boundary == "adjustments":
        value = CandidateTrace(
            10, "unknown", (), True, (), 0, 0, 0, (nested,), (), {}, "h"
        ).adjustments[0]
    else:
        value = GeneratedItem(10, 1, 0, None, "why", (), nested, "unknown", None, ()).explanation
    nested["rows"][0]["values"].append(3)
    nested["rows"].append({"other": True})
    assert len(value["rows"]) == 1
    assert tuple(value["rows"][0]["values"]) == (1, 2)
    with pytest.raises(TypeError):
        value["rows"][0]["values"][0] = 99
    with pytest.raises(TypeError):
        value["rows"][0]["new"] = True


def test_json_boundary_rejects_unknown_mutable_objects():
    from hyperion.evidence import EvidenceRef

    with pytest.raises(TypeError, match="Unsupported immutable JSON value"):
        EvidenceRef(
            "e",
            "kind",
            "source",
            (),
            None,
            0,
            None,
            "unknown",
            {"unsupported": bytearray(b"mutable")},
        )
