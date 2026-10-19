"""Existing Hyperion session owns all GOG operations; the username is the only input."""

import json

import pytest
from httpx import ASGITransport, AsyncClient
from structlog.testing import capture_logs

from hyperion.auth.session import create_session
from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.gog.client import GogClient, GogError
from hyperion.gog.service import connect_verified
from hyperion.main import create_app
from hyperion.security.csrf import mint_token
from tests.gog.test_service import (
    BG2,
    CYBERPUNK,
    STARDEW,
    USER_ID,
    USERNAME,
    WITCHER,
    Provider,
    drain,
)

IDENTITY = {"account_id": USER_ID, "online_id": USERNAME}


@pytest.fixture
async def app_client(db_factory, account_sessions, fake_redis):
    app = create_app()

    async def db():
        async with db_factory() as s:
            yield s

    app.dependency_overrides[get_session] = db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture
def public_profile(monkeypatch):
    seen = []

    async def profile(self, username):
        seen.append(username)
        return dict(IDENTITY)

    monkeypatch.setattr(GogClient, "profile", profile)
    return seen


async def signed_in(client, steam_id, account_sessions):
    cookie = await create_session(steam_id, auth_generation=account_sessions[steam_id])
    client.cookies.set(get_settings().session_cookie_name, cookie["value"])
    return {
        "X-Account-Incarnation": str(account_sessions[steam_id]),
        "X-CSRF-Token": mint_token(cookie["value"]),
    }


async def test_connect_requires_captured_context_and_csrf(app_client, account_sessions):
    headers = await signed_in(app_client, 202, account_sessions)
    body = {"username": USERNAME}
    response = await app_client.post(
        "/connections/gog",
        json=body,
        headers={"X-Account-Incarnation": str(account_sessions[101]), "X-CSRF-Token": "invalid"},
    )
    assert response.status_code == 409
    response = await app_client.post(
        "/connections/gog", json=body, headers={"X-CSRF-Token": headers["X-CSRF-Token"]}
    )
    assert response.status_code == 400
    response = await app_client.post(
        "/connections/gog", json=body, headers={**headers, "X-CSRF-Token": "invalid"}
    )
    assert response.status_code == 403
    response = await app_client.get("/connections/gog", headers=headers)
    assert response.status_code == 200
    assert response.json()["connected"] is False and response.json()["configured"] is True
    assert response.headers["cache-control"] == "no-store"


async def test_connect_rejects_invalid_usernames_without_any_network(
    app_client, account_sessions, monkeypatch
):
    async def profile(self, username):
        raise AssertionError("an unverified username must never reach GOG")

    monkeypatch.setattr(GogClient, "profile", profile)
    headers = await signed_in(app_client, 101, account_sessions)
    # Five requests in total: the connect rate limit (5/min) is part of the contract.
    for payload in (
        {"username": "../private-value"},
        {"username": {"nested": "private-value"}},
        [],
    ):
        response = await app_client.post("/connections/gog", json=payload, headers=headers)
        assert response.status_code == 400, payload
        assert response.json()["detail"]["code"] == "invalid_username"
        assert "private" not in response.text
    response = await app_client.post(
        "/connections/gog",
        content='{"username":"private-value"',
        headers={**headers, "content-type": "application/json"},
    )
    assert response.status_code == 400 and "private" not in response.text
    response = await app_client.post(
        "/connections/gog",
        content='{"username":"' + "a" * 3000 + '"}',
        headers={**headers, "content-type": "application/json"},
    )
    assert response.status_code == 400
    status = await app_client.get("/connections/gog", headers=headers)
    assert status.json()["connected"] is False


async def test_connect_resolves_the_public_profile_and_queues_streams(
    app_client, account_sessions, public_profile
):
    headers = await signed_in(app_client, 101, account_sessions)
    with capture_logs() as logs:
        response = await app_client.post(
            "/connections/gog", json={"username": "example_player"}, headers=headers
        )
    assert response.status_code == 202 and response.json() == {"accepted": True}
    assert public_profile == ["example_player"]
    assert "example_player" not in str(logs) and USER_ID not in str(logs)
    status = (await app_client.get("/connections/gog", headers=headers)).json()
    assert status["connected"] is True and status["online_id"] == USERNAME
    assert {s["status"] for s in status["streams"]} == {"queued"}
    assert {s["kind"] for s in status["streams"]} == {"games", "achievements"}
    assert "credentials" not in str(status)


@pytest.mark.parametrize(
    ("code", "http_status"),
    [
        ("private_profile", 400),
        ("profile_not_found", 400),
        ("malformed_response", 400),
        ("provider_unavailable", 503),
        ("provider_rate_limited", 503),
    ],
)
async def test_connect_failures_map_to_fixed_codes_and_release_the_reservation(
    app_client, account_sessions, monkeypatch, code, http_status
):
    async def profile(self, username):
        raise GogError(code)

    monkeypatch.setattr(GogClient, "profile", profile)
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.post(
        "/connections/gog", json={"username": USERNAME}, headers=headers
    )
    assert response.status_code == http_status
    assert response.json()["detail"]["code"] == code
    status = (await app_client.get("/connections/gog", headers=headers)).json()
    assert status["connected"] is False

    async def resolved(self, username):
        return dict(IDENTITY)

    monkeypatch.setattr(GogClient, "profile", resolved)
    retry = await app_client.post("/connections/gog", json={"username": USERNAME}, headers=headers)
    assert retry.status_code == 202  # Not connection_busy: the reservation was released.


async def test_switching_to_another_gog_account_requires_disconnect(
    app_client, account_sessions, public_profile, monkeypatch
):
    headers = await signed_in(app_client, 101, account_sessions)
    assert (
        await app_client.post("/connections/gog", json={"username": USERNAME}, headers=headers)
    ).status_code == 202

    async def other(self, username):
        return {"account_id": "1", "online_id": "someone_else"}

    monkeypatch.setattr(GogClient, "profile", other)
    response = await app_client.post(
        "/connections/gog", json={"username": "someone_else"}, headers=headers
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "different_gog_account"


async def test_sync_delete_and_evidence_are_owner_scoped(app_client, account_sessions, db_factory):
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.post("/connections/gog/sync", headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "not_connected"
    async with db_factory.begin() as session:
        await connect_verified(session, 101, account_sessions[101], IDENTITY, None)
    response = await app_client.post("/connections/gog/sync", headers=headers)
    assert response.status_code == 202 and response.json() == {"accepted": True}
    response = await app_client.get(
        "/connections/gog/evidence", params={"kind": "achievement"}, headers=headers
    )
    assert response.status_code == 200 and response.json() == {"items": [], "next": None}
    response = await app_client.get(
        "/connections/gog/evidence", params={"kind": "credentials"}, headers=headers
    )
    assert response.status_code == 422
    other = await signed_in(app_client, 202, account_sessions)
    response = await app_client.get("/connections/gog", headers=other)
    assert response.json()["connected"] is False
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.delete("/connections/gog", headers=headers)
    assert response.status_code == 204
    response = await app_client.get("/connections/gog", headers=headers)
    assert response.json()["connected"] is False


def test_gog_export_excludes_credentials_and_log_redacts_cookie_material():
    from hyperion.observability.logging import _redact
    from hyperion.privacy.tables import EXPORT_COLUMNS

    assert "credentials" not in EXPORT_COLUMNS["gog_connections"]
    redacted = json.dumps(
        _redact(
            {
                "cookie": "private-value",
                "set_cookie": "private-value",
                "authorization": "private-value",
                "credentials": "private-value",
            }
        )
    )
    assert "private-value" not in redacted


async def test_connect_sync_and_evidence_round_trip_with_fake_provider(
    app_client, account_sessions, db_factory, public_profile
):
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.post(
        "/connections/gog", json={"username": USERNAME}, headers=headers
    )
    assert response.status_code == 202
    await drain(db_factory, Provider())
    status = (await app_client.get("/connections/gog", headers=headers)).json()
    assert status["counts"]["game"] == 4 and status["counts"]["achievement"] == 4
    assert status["counts"]["unlocked"] == 3 and status["counts"]["quarantined_unlocks"] == 2
    assert {s["status"] for s in status["streams"]} == {"succeeded"}
    assert [g["game_id"] for g in status["games"]] == [WITCHER, BG2, CYBERPUNK, STARDEW]
    assert status["games"][1]["playtime_minutes"] is None
    assert status["recent_achievements"][0]["game_title"] == "The Witcher 3: Wild Hunt"
    page = (
        await app_client.get(
            "/connections/gog/evidence", params={"kind": "achievement"}, headers=headers
        )
    ).json()
    assert len(page["items"]) == 4 and page["next"] is None
    quarantined = sorted(
        i["source_key"]
        for i in page["items"]
        if i["data"]["unlocked"] and i["data"]["unlock_time_quarantine"]
    )
    assert quarantined == sorted([f"{WITCHER}:CLOCK_SKEW", f"{BG2}:EPOCH"])
    assert "credentials" not in str(page)
    games = (
        await app_client.get("/connections/gog/evidence", params={"kind": "game"}, headers=headers)
    ).json()
    assert [g["source_key"] for g in games["items"]] == sorted([WITCHER, BG2, STARDEW, CYBERPUNK])
    response = await app_client.post("/connections/gog/sync", headers=headers)
    assert response.status_code == 202
    status = (await app_client.get("/connections/gog", headers=headers)).json()
    assert {s["status"] for s in status["streams"]} == {"queued"}
    assert status["counts"]["achievement"] == 4  # Re-queueing never drops evidence.
