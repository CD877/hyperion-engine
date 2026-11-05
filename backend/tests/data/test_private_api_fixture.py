import json
from pathlib import Path

import pytest
from pydantic import ValidationError


def test_shared_fixture_is_backend_generated_and_has_string_identity():
    from hyperion.private_api_contract import build_fixture

    expected = json.loads(
        (
            Path(__file__).resolve().parents[3] / "docs/contracts/fixtures/private-api-v1.json"
        ).read_text()
    )
    assert build_fixture() == expected
    assert expected["identity"]["steam_id"] == "76561198000000001"
    assert expected["run"]["run"]["scope"] == "library"
    assert set(expected["run"]) == {
        "run",
        "quota",
        "freshness",
        "cited_titles",
        "catalog_identities",
        "quick_check",
    }
    assert "quota" not in expected["run"]["run"]
    assert "cited_titles" not in expected["run"]["run"]
    assert "catalog_identities" not in expected["run"]["run"]
    identity = expected["catalog_identity"]
    assert identity["hyperion_game_id"].startswith("hyp_g_")
    assert [r["platforms"] for r in identity["releases"]] == [["PC"], ["PS5"]]
    assert expected["preferences"]["revision"] == 0
    assert expected["game_state"]["status"] == "unknown"
    assert expected["ownership_labels"]["unowned"] == "Not in imported library"


def test_run_and_event_mutations_reject_forged_identity_and_source():
    from uuid import uuid4

    from hyperion.private_api_contract import EventCreate, RunCreate

    with pytest.raises(ValidationError):
        RunCreate(request_id=uuid4(), mode="similar", steam_id="101")
    with pytest.raises(ValidationError):
        EventCreate(
            event_id=uuid4(), impression_id=uuid4(), kind="started_reported", source="steam_sync"
        )
    with pytest.raises(ValidationError):
        EventCreate(event_id=uuid4(), impression_id=uuid4(), kind="why_opened", scope="this_run")


def test_fixture_covers_all_client_and_server_events():
    from hyperion.private_api_contract import build_fixture

    fixture = build_fixture()
    client = {e["request"]["kind"] for e in fixture["event_examples"]}
    assert client == {
        "impression_visible",
        "why_opened",
        "store_opened",
        "dismissed",
        "intended_play",
        "intended_buy",
        "intended_wishlist",
        "started_reported",
        "enjoyed_reported",
        "returned_reported",
        "bought_reported",
        "wishlisted_reported",
    }
    assert {e["kind"] for e in fixture["observation_examples"]} == {
        "playtime_increased",
        "ownership_first_seen",
    }


def test_frozen_mappings_serialize_as_original_json_objects_and_arrays():
    from pydantic import TypeAdapter

    from hyperion.catalog.feature_contracts import canonical_json
    from hyperion.evidence import EvidenceRef
    from hyperion.preferences.contracts import PreferencesOut
    from hyperion.recommender.contracts import CandidateTrace, GeneratedItem, GeneratedRun

    preferences = PreferencesOut(facet_weights={"rpg": 0.5})
    assert TypeAdapter(PreferencesOut).dump_python(preferences, mode="json")["facet_weights"] == {
        "rpg": 0.5
    }
    nested = {"rows": [{"weights": [0.5, None]}]}
    evidence = EvidenceRef("e", "kind", "source", (), None, 0, None, "unknown", nested)
    trace = CandidateTrace(
        10, "unknown", (), True, (), 0, 0, 0, (nested,), (evidence,), {"a": None}, "h"
    )
    item = GeneratedItem(10, 1, 0, None, "why", (), nested, "unknown", None, ())
    run = GeneratedRun(
        (item,), (trace,), "v", {"excluded": 1}, (), 10, (), (), (), (), "seed", (10,)
    )
    payload = TypeAdapter(GeneratedRun).dump_python(run, mode="json", warnings="error")
    assert payload["items"][0]["explanation"] == nested
    assert payload["candidate_snapshot"][0]["adjustments"] == [nested]
    assert payload["candidate_snapshot"][0]["evidence_refs"][0]["detail"] == nested
    assert payload["candidate_snapshot"][0]["features"] == {"a": None}
    assert payload["exclusions_summary"] == {"excluded": 1}
    assert json.loads(canonical_json(payload)) == payload
    payload["items"][0]["explanation"]["rows"][0]["weights"].append(99)
    assert len(item.explanation["rows"][0]["weights"]) == 2
    assert json.loads(TypeAdapter(GeneratedRun).dump_json(run)) == TypeAdapter(
        GeneratedRun
    ).dump_python(run, mode="json")


def test_ranking_input_state_mapping_serializes_with_declared_dataclass_values():
    from datetime import UTC, datetime
    from uuid import uuid4

    from pydantic import TypeAdapter

    from hyperion.preferences.contracts import PreferencesOut, UserGameState
    from hyperion.profile.contracts import ProfileSnapshot
    from hyperion.profile.models import PlayerProfile
    from hyperion.recommender.contracts import RankingInputs

    profile = ProfileSnapshot(uuid4(), "p", PlayerProfile(101, datetime.now(UTC)), "b", 0, "1")
    inputs = RankingInputs(
        uuid4(),
        profile,
        PreferencesOut(),
        {10: UserGameState(10)},
        "1",
        0,
        0,
        0,
        frozenset(),
        "none",
        None,
        None,
        None,
    )
    payload = TypeAdapter(RankingInputs).dump_python(inputs, mode="json", warnings="error")
    assert payload["game_states"] == {
        "10": TypeAdapter(UserGameState).dump_python(UserGameState(10), mode="json")
    }
