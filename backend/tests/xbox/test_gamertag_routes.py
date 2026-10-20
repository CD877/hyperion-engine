"""Reader sign-in is operator-only; gamertag links never hold a user credential."""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from hyperion.auth.session import create_session
from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.main import create_app
from hyperion.models.xbox import XboxConnection, XboxReaderCredential
from hyperion.security.csrf import mint_token
from hyperion.xbox.client import XboxClient, XboxError
from hyperion.xbox.service import store_reader

XUID = "2533274800000101"
READER_XUID = "2533274000000001"
CALLBACK = "/connections/xbox/callback"


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "xbox_token_key", SecretStr(Fernet.generate_key().decode()))
    monkeypatch.setattr(settings, "xbox_client_id", SecretStr("entra-client-id"))
    monkeypatch.setattr(settings, "xbox_client_secret", SecretStr("entra-client-secret"))
    monkeypatch.setattr(settings, "xbox_reader_operator_steam_id", 101)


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


def tokens(prefix="reader"):
    return {
        "access_token": f"XBL3.0 x={prefix}-hash;{prefix}-xsts",
        "refresh_token": f"{prefix}-refresh",
        "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        "refresh_expires_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
    }


def landed(response, query):
    assert response.status_code == 302, response.text
    assert response.headers["location"] == get_settings().frontend_url + "/dna?" + query


async def seed_reader(db_factory):
    async with db_factory.begin() as session:
        await store_reader(
            session, {"account_id": READER_XUID, "online_id": "HyperionReader"}, tokens()
        )


async def test_only_the_operator_can_start_reader_sign_in(app_client, account_sessions):
    other = await signed_in(app_client, 202, account_sessions)
    response = await app_client.post("/connections/xbox/reader", headers=other)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "operator_required"
    operator = await signed_in(app_client, 101, account_sessions)
    response = await app_client.post("/connections/xbox/reader", headers=operator)
    assert response.status_code == 202
    url = urlsplit(response.json()["authorize_url"])
    assert url.netloc == "login.live.com" and parse_qs(url.query)["state"]
    assert "entra-client-secret" not in response.text


async def test_reader_callback_stores_the_sealed_reader_and_links_no_user(
    app_client, account_sessions, db_factory, monkeypatch
):
    operator = await signed_in(app_client, 101, account_sessions)
    started = await app_client.post("/connections/xbox/reader", headers=operator)
    state = parse_qs(urlsplit(started.json()["authorize_url"]).query)["state"][0]

    async def exchange(self, code):
        return tokens(), {"account_id": READER_XUID, "online_id": "HyperionReader"}

    monkeypatch.setattr(XboxClient, "exchange", exchange)
    landed(
        await app_client.get(CALLBACK, params={"code": "c", "state": state}),
        "xbox_reader=connected",
    )
    async with db_factory() as session:
        row = await session.get(XboxReaderCredential, 1)
        assert row is not None and row.online_id == "HyperionReader"
        assert b"reader-refresh" not in row.credentials
        assert await session.scalar(select(XboxConnection)) is None
    status = (await app_client.get("/connections/xbox", headers=operator)).json()
    assert status["connected"] is False
    assert status["reader"] == {"available": True, "online_id": "HyperionReader", "operator": True}
    assert "reader-" not in status["reader"]["online_id"]
    # A consumed state cannot be classified any more, so a replay lands on the generic error.
    landed(
        await app_client.get(CALLBACK, params={"code": "c", "state": state}),
        "xbox_error=connection_changed",
    )


async def test_reader_state_cannot_be_completed_by_another_session(
    app_client, account_sessions, monkeypatch
):
    operator = await signed_in(app_client, 101, account_sessions)
    started = await app_client.post("/connections/xbox/reader", headers=operator)
    state = parse_qs(urlsplit(started.json()["authorize_url"]).query)["state"][0]

    async def exchange(self, code):
        raise AssertionError("must not exchange")

    monkeypatch.setattr(XboxClient, "exchange", exchange)
    await signed_in(app_client, 202, account_sessions)
    landed(
        await app_client.get(CALLBACK, params={"code": "c", "state": state}),
        "xbox_error=connection_changed",
    )


async def test_operator_can_remove_the_reader(app_client, account_sessions, db_factory):
    await seed_reader(db_factory)
    other = await signed_in(app_client, 202, account_sessions)
    assert (await app_client.delete("/connections/xbox/reader", headers=other)).status_code == 403
    operator = await signed_in(app_client, 101, account_sessions)
    assert (
        await app_client.delete("/connections/xbox/reader", headers=operator)
    ).status_code == 204
    status = (await app_client.get("/connections/xbox", headers=operator)).json()
    assert status["reader"]["available"] is False


async def test_gamertag_link_round_trip_with_the_reader(
    app_client, account_sessions, db_factory, monkeypatch
):
    await seed_reader(db_factory)
    looked_up = []

    async def gamertag(self, token, tag):
        looked_up.append((token, tag))
        return {"account_id": XUID, "online_id": "Gamer"}

    monkeypatch.setattr(XboxClient, "gamertag", gamertag)
    headers = await signed_in(app_client, 202, account_sessions)
    response = await app_client.post(
        "/connections/xbox/gamertag", json={"gamertag": "gamer"}, headers=headers
    )
    assert response.status_code == 202 and response.json() == {"accepted": True}
    assert looked_up == [("XBL3.0 x=reader-hash;reader-xsts", "gamer")]
    status = (await app_client.get("/connections/xbox", headers=headers)).json()
    assert status["connected"] is True and status["link_mode"] == "gamertag"
    assert status["online_id"] == "Gamer"
    assert {s["status"] for s in status["streams"]} == {"queued"}
    async with db_factory() as session:
        connection = await session.scalar(select(XboxConnection))
        assert connection.credentials is None and connection.steam_id == 202


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"gamertag": "bad/slash"}, "invalid_gamertag"),
        ({"gamertag": "a" * 16}, "invalid_gamertag"),
        ({"gamertag": {"nested": "x"}}, "invalid_gamertag"),
        ([], "invalid_gamertag"),
    ],
)
async def test_invalid_gamertag_payloads_are_400_without_echo(
    app_client, account_sessions, db_factory, monkeypatch, payload, code
):
    await seed_reader(db_factory)

    async def gamertag(self, token, tag):
        raise AssertionError("invalid input must not reach the provider")

    monkeypatch.setattr(XboxClient, "gamertag", gamertag)
    headers = await signed_in(app_client, 202, account_sessions)
    response = await app_client.post("/connections/xbox/gamertag", json=payload, headers=headers)
    assert response.status_code == 400 and response.json()["detail"]["code"] == code
    assert "nested" not in response.text and "bad/slash" not in response.text


async def test_gamertag_link_needs_a_reader_and_reports_provider_outcomes(
    app_client, account_sessions, db_factory, monkeypatch
):
    headers = await signed_in(app_client, 202, account_sessions)
    response = await app_client.post(
        "/connections/xbox/gamertag", json={"gamertag": "Gamer"}, headers=headers
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "reader_not_configured"
    await seed_reader(db_factory)

    async def gamertag(self, token, tag):
        raise XboxError("gamertag_not_found")

    monkeypatch.setattr(XboxClient, "gamertag", gamertag)
    response = await app_client.post(
        "/connections/xbox/gamertag", json={"gamertag": "Nobody"}, headers=headers
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "gamertag_not_found"
    status = (await app_client.get("/connections/xbox", headers=headers)).json()
    assert status["connected"] is False


async def test_gamertag_link_requires_csrf_and_context(app_client, account_sessions, db_factory):
    await seed_reader(db_factory)
    headers = await signed_in(app_client, 202, account_sessions)
    response = await app_client.post(
        "/connections/xbox/gamertag",
        json={"gamertag": "Gamer"},
        headers={**headers, "X-CSRF-Token": "invalid"},
    )
    assert response.status_code == 403
    response = await app_client.post(
        "/connections/xbox/gamertag",
        json={"gamertag": "Gamer"},
        headers={"X-CSRF-Token": headers["X-CSRF-Token"]},
    )
    assert response.status_code == 400
