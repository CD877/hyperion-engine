"""Security posture tests for POST /recommend (SECURITY.md §4.4).

Originally written against the skeleton route; kept in place to guard auth
and quota invariants now that the real recommender is wired up.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from unittest.mock import MagicMock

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


# Successful identity, shared quota and immutable output are covered with real SQL
# by tests/data/test_run_routes.py; no obsolete engine mock remains here.
