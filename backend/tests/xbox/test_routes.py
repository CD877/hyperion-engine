"""Existing Hyperion session owns all Xbox operations; the OAuth state binds the round trip."""

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from structlog.testing import capture_logs

from hyperion.auth.session import create_session
from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.main import create_app
from hyperion.security.csrf import mint_token
from hyperion.xbox.client import XboxClient, XboxError
from hyperion.xbox.service import connect_verified
from tests.xbox.test_service import LEGACY, MODERN, Provider, drain

XUID = "2533274800000101"
CALLBACK = "/connections/xbox/callback"


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "xbox_token_key", SecretStr(Fernet.generate_key().decode()))
    monkeypatch.setattr(settings, "xbox_client_id", SecretStr("entra-client-id"))
    monkeypatch.setattr(settings, "xbox_client_secret", SecretStr("entra-client-secret"))


@pytest.fixture
async def app_client(db_factory, account_sessions, fake_redis):
    app = create_app()

    async def db():
        async with db_factory() as s:
            yield s

    app.dependency_overrides[get_session] = db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def signed_in(client, steam_id, account_sessions):
    cookie = await create_session(steam_id, auth_generation=account_sessions[steam_id])
    client.cookies.set(get_settings().session_cookie_name, cookie["value"])
    return {
        "X-Account-Incarnation": str(account_sessions[steam_id]),
        "X-CSRF-Token": mint_token(cookie["value"]),
    }


def tokens():
    return {
        "access_token": "XBL3.0 x=private-hash;private-xsts",
        "refresh_token": "private-refresh",
        "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "refresh_expires_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
    }


async def start(client, headers) -> str:
    response = await client.post("/connections/xbox", headers=headers)
    assert response.status_code == 202, response.text
    return parse_qs(urlsplit(response.json()["authorize_url"]).query)["state"][0]


def landed(response, query: str) -> None:
    assert response.status_code == 302, response.text
    assert response.headers["location"] == get_settings().frontend_url + "/dna?" + query


async def test_connect_requires_captured_context_and_csrf(app_client, account_sessions):
    headers = await signed_in(app_client, 202, account_sessions)
    response = await app_client.post(
        "/connections/xbox",
        headers={"X-Account-Incarnation": str(account_sessions[101]), "X-CSRF-Token": "invalid"},
    )
    assert response.status_code == 409
    response = await app_client.post(
        "/connections/xbox", headers={"X-CSRF-Token": headers["X-CSRF-Token"]}
    )
    assert response.status_code == 400
    response = await app_client.post(
        "/connections/xbox", headers={**headers, "X-CSRF-Token": "invalid"}
    )
    assert response.status_code == 403
    response = await app_client.get("/connections/xbox", headers=headers)
    assert response.status_code == 200
    assert response.json()["connected"] is False and response.json()["configured"] is True
    assert response.headers["cache-control"] == "no-store"


async def test_connect_starts_microsoft_sign_in_with_session_bound_state(
    app_client, account_sessions, fake_redis
):
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.post("/connections/xbox", headers=headers)
    assert response.status_code == 202
    url = urlsplit(response.json()["authorize_url"])
    assert url.scheme == "https" and url.netloc == "login.live.com"
    params = parse_qs(url.query)
    assert params["client_id"] == ["entra-client-id"]
    assert params["redirect_uri"] == [get_settings().xbox_redirect_uri]
    assert len(params["state"][0]) > 32
    assert "entra-client-secret" not in response.text
    assert len(await fake_redis.keys("xbox:oauth:*")) == 1


async def test_connect_without_app_registration_is_503(app_client, account_sessions, monkeypatch):
    monkeypatch.setattr(get_settings(), "xbox_client_id", SecretStr(""))
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.post("/connections/xbox", headers=headers)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "connector_not_configured"
    status = await app_client.get("/connections/xbox", headers=headers)
    assert status.json()["configured"] is False


async def test_callback_completes_the_round_trip_and_consumes_state_once(
    app_client, account_sessions, monkeypatch
):
    headers = await signed_in(app_client, 101, account_sessions)
    state = await start(app_client, headers)
    exchanged = []

    async def exchange(self, code):
        exchanged.append(code)
        return tokens(), {"account_id": XUID, "online_id": "Gamer"}

    monkeypatch.setattr(XboxClient, "exchange", exchange)
    with capture_logs() as logs:
        response = await app_client.get(CALLBACK, params={"code": "private-code", "state": state})
    landed(response, "xbox=connected")
    assert exchanged == ["private-code"]
    assert "private-code" not in str(logs) and state not in str(logs)
    status = await app_client.get("/connections/xbox", headers=headers)
    assert status.json()["connected"] is True and status.json()["online_id"] == "Gamer"
    assert {s["status"] for s in status.json()["streams"]} == {"queued"}
    assert "private-" not in status.text
    replay = await app_client.get(CALLBACK, params={"code": "private-code", "state": state})
    landed(replay, "xbox_error=connection_changed")
    assert exchanged == ["private-code"]


async def test_callback_rejects_forged_foreign_or_missing_state_without_exchanging(
    app_client, account_sessions, monkeypatch
):
    async def exchange(self, code):
        raise AssertionError("must not exchange an unbound code")

    monkeypatch.setattr(XboxClient, "exchange", exchange)
    headers = await signed_in(app_client, 101, account_sessions)
    state = await start(app_client, headers)
    await signed_in(app_client, 202, account_sessions)  # Another account's browser session.
    response = await app_client.get(CALLBACK, params={"code": "c", "state": state})
    landed(response, "xbox_error=connection_changed")
    for bad in ("", "forged", state + "x", "x" * 600):
        response = await app_client.get(CALLBACK, params={"code": "c", "state": bad})
        landed(response, "xbox_error=connection_changed")
    app_client.cookies.clear()
    response = await app_client.get(CALLBACK, params={"code": "c", "state": state})
    landed(response, "xbox_error=session_required")
    await signed_in(app_client, 101, account_sessions)
    # The owner's own state still works exactly once after the foreign attempts.
    response = await app_client.get(CALLBACK, params={"state": state})
    landed(response, "xbox_error=reauth_required")


async def test_callback_provider_denial_maps_to_fixed_code_and_releases_reservation(
    app_client, account_sessions, monkeypatch
):
    headers = await signed_in(app_client, 101, account_sessions)
    state = await start(app_client, headers)
    response = await app_client.get(
        CALLBACK,
        params={"error": "access_denied", "error_description": "private-detail", "state": state},
    )
    landed(response, "xbox_error=reauth_required")
    state = await start(app_client, headers)  # Not connection_busy: reservation released.

    async def exchange(self, code):
        raise XboxError("xbox_adult_account_required")

    monkeypatch.setattr(XboxClient, "exchange", exchange)
    response = await app_client.get(CALLBACK, params={"code": "c", "state": state})
    landed(response, "xbox_error=xbox_adult_account_required")
    status = await app_client.get("/connections/xbox", headers=headers)
    assert status.json()["connected"] is False
    assert await start(app_client, headers)


async def test_sync_delete_and_evidence_are_owner_scoped(app_client, account_sessions, db_factory):
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.post("/connections/xbox/sync", headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "reauth_required"
    async with db_factory.begin() as session:
        await connect_verified(
            session,
            101,
            account_sessions[101],
            {"account_id": XUID, "online_id": "Gamer"},
            tokens(),
            None,
        )
    response = await app_client.post("/connections/xbox/sync", headers=headers)
    assert response.status_code == 202 and response.json() == {"accepted": True}
    response = await app_client.get(
        "/connections/xbox/evidence", params={"kind": "achievement"}, headers=headers
    )
    assert response.status_code == 200 and response.json() == {"items": [], "next": None}
    response = await app_client.get(
        "/connections/xbox/evidence", params={"kind": "credentials"}, headers=headers
    )
    assert response.status_code == 422
    other = await signed_in(app_client, 202, account_sessions)
    response = await app_client.get("/connections/xbox", headers=other)
    assert response.json()["connected"] is False
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.delete("/connections/xbox", headers=headers)
    assert response.status_code == 204
    response = await app_client.get("/connections/xbox", headers=headers)
    assert response.json()["connected"] is False


async def test_per_identity_sync_and_remove_are_owner_scoped(
    app_client, account_sessions, db_factory
):
    headers = await signed_in(app_client, 101, account_sessions)
    async with db_factory.begin() as session:
        for xuid, tag in ((XUID, "Gamer"), ("2533274800000002", "OldTag")):
            await connect_verified(
                session,
                101,
                account_sessions[101],
                {"account_id": xuid, "online_id": tag},
                tokens(),
                None,
            )
    status = (await app_client.get("/connections/xbox", headers=headers)).json()
    identities = {c["online_id"]: c["id"] for c in status["connections"]}
    assert set(identities) == {"Gamer", "OldTag"}
    response = await app_client.post(
        f"/connections/xbox/{identities['OldTag']}/sync", headers=headers
    )
    assert response.status_code == 202 and response.json() == {"accepted": True}
    # Another owner, an unknown id and a malformed id all look the same: not found, no echo.
    other = await signed_in(app_client, 202, account_sessions)
    for path in (
        f"/connections/xbox/{identities['OldTag']}/sync",
        "/connections/xbox/00000000-0000-0000-0000-000000000000/sync",
        "/connections/xbox/not-a-uuid/sync",
    ):
        response = await app_client.post(path, headers=other)
        assert response.status_code == 404, path
        assert response.json() == {"detail": {"code": "connection_not_found"}}
        assert "not-a-uuid" not in response.text
    response = await app_client.delete(f"/connections/xbox/{identities['OldTag']}", headers=other)
    assert response.status_code == 404
    headers = await signed_in(app_client, 101, account_sessions)
    response = await app_client.delete(f"/connections/xbox/{identities['OldTag']}", headers=headers)
    assert response.status_code == 204
    status = (await app_client.get("/connections/xbox", headers=headers)).json()
    assert [c["online_id"] for c in status["connections"]] == ["Gamer"]
    assert status["connected"] is True and status["online_id"] == "Gamer"


def test_xbox_export_excludes_credentials_and_log_redacts_token_material():
    from hyperion.observability.logging import _redact
    from hyperion.privacy.tables import EXPORT_COLUMNS

    assert "credentials" not in EXPORT_COLUMNS["xbox_connections"]
    redacted = json.dumps(
        _redact(
            {
                "xsts_token": "private-value",
                "refresh_token": "private-value",
                "authorization": "private-value",
                "credentials": "private-value",
            }
        )
    )
    assert "private-value" not in redacted


async def test_connect_sync_and_evidence_round_trip_with_fake_provider(
    app_client, account_sessions, db_factory, monkeypatch
):
    headers = await signed_in(app_client, 101, account_sessions)
    state = await start(app_client, headers)

    async def exchange(self, code):
        return tokens(), {"account_id": XUID, "online_id": "Gamer"}

    monkeypatch.setattr(XboxClient, "exchange", exchange)
    landed(await app_client.get(CALLBACK, params={"code": "c", "state": state}), "xbox=connected")
    await drain(db_factory, Provider())
    status = (await app_client.get("/connections/xbox", headers=headers)).json()
    assert status["counts"]["title"] == 2 and status["counts"]["achievement"] == 4
    assert {s["status"] for s in status["streams"]} == {"succeeded"}
    assert [t["title_id"] for t in status["titles"]] == [MODERN, LEGACY]
    assert status["titles"][1]["minutes_played"] is None
    page = (
        await app_client.get(
            "/connections/xbox/evidence", params={"kind": "achievement"}, headers=headers
        )
    ).json()
    assert len(page["items"]) == 4 and page["next"] is None
    quarantined = [i for i in page["items"] if i["data"]["time_unlocked_quarantine"]]
    assert [i["source_key"] for i in quarantined] == [f"{MODERN}:2", f"{MODERN}:3"]
    assert "private-" not in str(page) and "credentials" not in str(page)
    response = await app_client.post("/connections/xbox/sync", headers=headers)
    assert response.status_code == 202
    status = (await app_client.get("/connections/xbox", headers=headers)).json()
    assert {s["status"] for s in status["streams"]} == {"queued"}
    assert status["counts"]["achievement"] == 4  # Re-queueing never drops evidence.
