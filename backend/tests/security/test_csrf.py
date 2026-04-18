"""CSRF synchronizer-token tests (SECURITY.md §4.7)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from hyperion.auth import session
from hyperion.config import get_settings
from hyperion.main import create_app
from hyperion.security.csrf import mint_token


@pytest.fixture
async def api_client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


# --- mint_token unit ------------------------------------------------------


def test_mint_token_deterministic_per_session() -> None:
    t1 = mint_token("session-abc")
    t2 = mint_token("session-abc")
    assert t1 == t2


def test_mint_token_differs_per_session() -> None:
    t1 = mint_token("session-abc")
    t2 = mint_token("session-xyz")
    assert t1 != t2


def test_mint_token_is_hex_sha256_length() -> None:
    assert len(mint_token("x")) == 64  # SHA-256 hex digest


# --- GET /api/csrf --------------------------------------------------------


async def test_csrf_endpoint_requires_auth(api_client: AsyncClient) -> None:
    r = await api_client.get("/api/csrf")
    assert r.status_code == 401


async def test_csrf_endpoint_returns_deterministic_token(
    api_client: AsyncClient,
) -> None:
    settings = get_settings()
    attrs = await session.create_session(steam_id=1)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])

    r1 = await api_client.get("/api/csrf")
    r2 = await api_client.get("/api/csrf")
    assert r1.status_code == 200
    assert r2.status_code == 200
    # Same session → same token.
    assert r1.json()["token"] == r2.json()["token"]
    # Matches mint_token for this session_id.
    assert r1.json()["token"] == mint_token(attrs["value"])


# --- require_csrf behaviour (via /auth/logout which consumes it) ---------


async def test_mutating_route_rejects_missing_csrf_header(
    api_client: AsyncClient,
) -> None:
    settings = get_settings()
    attrs = await session.create_session(steam_id=2)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    r = await api_client.post("/auth/logout")  # no X-CSRF-Token
    assert r.status_code == 403


async def test_mutating_route_rejects_wrong_csrf_token(
    api_client: AsyncClient,
) -> None:
    settings = get_settings()
    attrs = await session.create_session(steam_id=3)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    r = await api_client.post(
        "/auth/logout", headers={"X-CSRF-Token": "0" * 64}
    )
    assert r.status_code == 403


async def test_mutating_route_rejects_token_for_different_session(
    api_client: AsyncClient,
) -> None:
    settings = get_settings()
    attrs = await session.create_session(steam_id=4)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    # Mint a token for a DIFFERENT session id.
    foreign_token = mint_token("not-my-session-id")
    r = await api_client.post(
        "/auth/logout", headers={"X-CSRF-Token": foreign_token}
    )
    assert r.status_code == 403


async def test_mutating_route_accepts_valid_csrf_token(
    api_client: AsyncClient,
) -> None:
    settings = get_settings()
    attrs = await session.create_session(steam_id=5)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    token = mint_token(attrs["value"])
    r = await api_client.post(
        "/auth/logout", headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 204


async def test_require_csrf_fails_on_anonymous_first(api_client: AsyncClient) -> None:
    # No session, no cookie — require_session fires before require_csrf.
    r = await api_client.post(
        "/auth/logout", headers={"X-CSRF-Token": "anything"}
    )
    assert r.status_code == 401
