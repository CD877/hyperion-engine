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
    assert set(expected["run"]) == {"run", "quota", "freshness"}
    assert "quota" not in expected["run"]["run"]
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
