"""Security posture tests for POST /recommend (SECURITY.md §4.4).

Originally written against the skeleton route; kept in place to guard auth
and quota invariants now that the real recommender is wired up.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.main import create_app
from hyperion.security.csrf import mint_token
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")

_VALID_BODY = {"mode": "similar", "limit": 10}


@pytest.fixture
async def api_client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    mock_session = MagicMock()

    async def _fake_get_session():
        yield mock_session

    app.dependency_overrides[get_session] = _fake_get_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _login(api_client: AsyncClient, steam_id: int) -> str:
    """Create a session, attach its cookie to the client, return the CSRF token."""
    settings = get_settings()
    attrs = await issue_session(steam_id=steam_id)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    return mint_token(attrs["value"])


async def test_recommend_requires_auth(api_client: AsyncClient) -> None:
    r = await api_client.post("/recommend", json=_VALID_BODY)
    assert r.status_code == 401


async def test_recommend_requires_csrf(api_client: AsyncClient) -> None:
    await _login(api_client, steam_id=101)
    r = await api_client.post("/recommend", json=_VALID_BODY)  # no X-CSRF-Token
    assert r.status_code == 403


async def test_recommend_happy_path_returns_session_steam_id(
    api_client: AsyncClient,
) -> None:
    token = await _login(api_client, steam_id=76561198000000123)
    with patch("hyperion.routes.recommend.run_recommendation", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = []
        r = await api_client.post("/recommend", json=_VALID_BODY, headers={"X-CSRF-Token": token})
    assert r.status_code == 200
    body = r.json()
    assert body["steam_id"] == "76561198000000123"


async def test_recommend_ignores_client_supplied_steam_id(
    api_client: AsyncClient,
) -> None:
    """SECURITY.md §4.4: the endpoint never reads steam_id from client input.
    Injecting ?steam_id=<someone-else> must not change the returned steam_id."""
    token = await _login(api_client, steam_id=76561198000000999)
    with patch("hyperion.routes.recommend.run_recommendation", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = []
        r = await api_client.post(
            "/recommend?steam_id=76561198000000000",
            json=_VALID_BODY,
            headers={"X-CSRF-Token": token},
        )
    assert r.status_code == 200
    # The response still uses the session's steam_id, not the query param.
    assert r.json()["steam_id"] == "76561198000000999"


async def test_recommend_enforces_daily_quota(api_client: AsyncClient) -> None:
    """After exhausting the free-tier daily refresh limit, /recommend returns 429."""
    settings = get_settings()
    token = await _login(api_client, steam_id=555)
    with patch("hyperion.routes.recommend.run_recommendation", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = []
        for _ in range(settings.free_tier_refresh_limit_per_day):
            r = await api_client.post(
                "/recommend", json=_VALID_BODY, headers={"X-CSRF-Token": token}
            )
            assert r.status_code == 200
        r = await api_client.post("/recommend", json=_VALID_BODY, headers={"X-CSRF-Token": token})
    assert r.status_code == 429
    assert "Retry-After" in r.headers
