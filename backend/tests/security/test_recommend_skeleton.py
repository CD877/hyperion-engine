"""Skeleton /recommend endpoint — ensures the security posture is
correct before the real recommender lands (SECURITY.md §4.4)."""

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


async def _login(api_client: AsyncClient, steam_id: int) -> str:
    """Create a session, attach its cookie to the client, return the CSRF token."""
    settings = get_settings()
    attrs = await session.create_session(steam_id=steam_id)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    return mint_token(attrs["value"])


async def test_recommend_requires_auth(api_client: AsyncClient) -> None:
    r = await api_client.post("/recommend")
    assert r.status_code == 401


async def test_recommend_requires_csrf(api_client: AsyncClient) -> None:
    await _login(api_client, steam_id=101)
    r = await api_client.post("/recommend")  # no X-CSRF-Token
    assert r.status_code == 403


async def test_recommend_happy_path_returns_session_steam_id(
    api_client: AsyncClient,
) -> None:
    token = await _login(api_client, steam_id=76561198000000123)
    r = await api_client.post("/recommend", headers={"X-CSRF-Token": token})
    assert r.status_code == 200
    body = r.json()
    assert body["steam_id"] == 76561198000000123


async def test_recommend_ignores_client_supplied_steam_id(
    api_client: AsyncClient,
) -> None:
    """SECURITY.md §4.4: the endpoint never reads steam_id from client input.
    Injecting ?steam_id=<someone-else> must not change the returned steam_id."""
    token = await _login(api_client, steam_id=76561198000000999)
    r = await api_client.post(
        "/recommend?steam_id=76561198000000000",
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 200
    # The response still uses the session's steam_id, not the query param.
    assert r.json()["steam_id"] == 76561198000000999


async def test_recommend_enforces_daily_quota(api_client: AsyncClient) -> None:
    """After exhausting the free-tier daily refresh limit, /recommend returns 429."""
    settings = get_settings()
    token = await _login(api_client, steam_id=555)
    for _ in range(settings.free_tier_refresh_limit_per_day):
        r = await api_client.post("/recommend", headers={"X-CSRF-Token": token})
        assert r.status_code == 200
    r = await api_client.post("/recommend", headers={"X-CSRF-Token": token})
    assert r.status_code == 429
    assert "Retry-After" in r.headers
