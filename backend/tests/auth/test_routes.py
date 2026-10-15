"""Integration tests for auth routes. Callback happy-path tests live in
`test_openid_hostile.py` alongside the negative-case fixtures — they
share the Steam MockTransport scaffolding."""

from __future__ import annotations

from collections.abc import AsyncIterator
from urllib.parse import parse_qs, urlparse

import pytest
from fakeredis.aioredis import FakeRedis
from httpx import ASGITransport, AsyncClient

from hyperion.config import get_settings
from hyperion.main import create_app
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")


@pytest.fixture
async def auth_client() -> AsyncIterator[AsyncClient]:
    """Client that does not follow redirects — we want to assert redirect
    shape, not follow through to the frontend/Steam."""
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=False
    ) as c:
        yield c


# --- /auth/steam/login ---------------------------------------------------


async def test_login_redirects_to_steam_with_nonce(
    auth_client: AsyncClient, fake_redis: FakeRedis
) -> None:
    settings = get_settings()
    response = await auth_client.get("/auth/steam/login")
    assert response.status_code == 302
    location = response.headers["location"]
    parsed = urlparse(location)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == settings.steam_openid_op_endpoint

    query = parse_qs(parsed.query)
    assert query["openid.mode"] == ["checkid_setup"]
    return_to = query["openid.return_to"][0]
    # return_to includes our nonce.
    rt_parsed = urlparse(return_to)
    rt_query = parse_qs(rt_parsed.query)
    assert "nonce" in rt_query


async def test_login_sets_nonce_cookie(auth_client: AsyncClient) -> None:
    settings = get_settings()
    response = await auth_client.get("/auth/steam/login")
    # httpx stores Set-Cookie in cookies attr.
    assert settings.nonce_cookie_name in response.cookies


async def test_login_nonce_cookie_has_httponly_and_samesite_lax(
    auth_client: AsyncClient,
) -> None:
    settings = get_settings()
    response = await auth_client.get("/auth/steam/login")
    set_cookie = response.headers.get("set-cookie", "")
    assert settings.nonce_cookie_name in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie or "SameSite=Lax" in set_cookie
    assert "Path=/" in set_cookie


# --- /auth/logout --------------------------------------------------------


async def test_logout_without_session_returns_401(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/auth/logout")
    assert response.status_code == 401


async def test_logout_with_valid_session_destroys_it_and_clears_cookie(
    auth_client: AsyncClient, fake_redis: FakeRedis
) -> None:
    """Logout requires session + CSRF (deliverable 5). The flow is:
    GET /api/csrf → read token → POST /auth/logout with X-CSRF-Token."""
    from hyperion.security.csrf import mint_token

    settings = get_settings()
    attrs = await issue_session(steam_id=76561198000000000)
    auth_client.cookies.set(settings.session_cookie_name, attrs["value"])
    token = mint_token(attrs["value"])

    response = await auth_client.post("/auth/logout", headers={"X-CSRF-Token": token})
    assert response.status_code == 204

    # Server-side record gone.
    assert await fake_redis.get(f"session:{attrs['value']}") is None

    # Cookie cleared on the response.
    set_cookie = response.headers.get("set-cookie", "")
    assert settings.session_cookie_name in set_cookie
    assert "Max-Age=0" in set_cookie or "expires=Thu, 01 Jan 1970" in set_cookie.lower()


async def test_logout_with_session_but_no_csrf_is_forbidden(
    auth_client: AsyncClient,
) -> None:
    settings = get_settings()
    attrs = await issue_session(steam_id=76561198000000001)
    auth_client.cookies.set(settings.session_cookie_name, attrs["value"])
    response = await auth_client.post("/auth/logout")
    assert response.status_code == 403


# --- /me -----------------------------------------------------------------


async def test_me_without_session_returns_401(auth_client: AsyncClient) -> None:
    response = await auth_client.get("/me")
    assert response.status_code == 401


async def test_me_with_session_returns_steam_id(
    auth_client: AsyncClient, fake_redis: FakeRedis
) -> None:
    settings = get_settings()
    attrs = await issue_session(steam_id=76561198000000042)
    auth_client.cookies.set(settings.session_cookie_name, attrs["value"])

    response = await auth_client.get("/me")
    assert response.status_code == 200
    assert response.json()["steam_id"] == "76561198000000042"
    assert response.json()["account_incarnation"]


async def test_me_rejects_tampered_cookie(auth_client: AsyncClient) -> None:
    settings = get_settings()
    # Tampered / made-up session id — no corresponding Redis record.
    auth_client.cookies.set(settings.session_cookie_name, "not-a-real-session-id")
    response = await auth_client.get("/me")
    assert response.status_code == 401
