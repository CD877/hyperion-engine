"""Integration tests for POST /recommend."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.main import create_app
from hyperion.profile.models import PlayerProfile
from hyperion.security.csrf import mint_token
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")


def _make_profile() -> PlayerProfile:
    p = PlayerProfile.__new__(PlayerProfile)
    p.steam_id = 76561198000000000
    p.computed_at = datetime.now(UTC)
    p.taste_embedding = [0.1] * 384
    p.session_profile = "medium"
    p.completionist = 0.5
    p.difficulty_seeker = 0.5
    p.stickiness = 0.5
    p.avg_session_hours = 2.0
    p.recency_drift = 0.1
    p.genre_fingerprint = {}
    p.recent_taste_embedding = []
    p.recent_session_profile = ""
    return p


@pytest.fixture
async def api_client() -> AsyncIterator[AsyncClient]:
    """App client with the DB session dependency overridden to a MagicMock
    so tests don't need a live Postgres instance."""
    app = create_app()

    mock_session = MagicMock()

    async def _fake_get_session():
        yield mock_session

    app.dependency_overrides[get_session] = _fake_get_session

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _login(api_client: AsyncClient, steam_id: int) -> str:
    """Create a session in FakeRedis, attach its cookie to the client,
    and return the matching CSRF token."""
    settings = get_settings()
    attrs = await issue_session(steam_id=steam_id)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    return mint_token(attrs["value"])


@pytest.mark.asyncio
async def test_recommend_returns_empty_on_no_candidates(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=76561198000000000)

    with (
        patch("hyperion.recommender.engine._load_profile", new_callable=AsyncMock) as mock_profile,
        patch("hyperion.recommender.engine.fetch_candidates", new_callable=AsyncMock) as mock_fetch,
        patch("hyperion.recommender.engine._top3_games", new_callable=AsyncMock) as mock_top3,
        patch("hyperion.entitlements.quota.consume_refresh", new_callable=AsyncMock),
    ):
        mock_profile.return_value = _make_profile()
        mock_fetch.return_value = []
        mock_top3.return_value = ([], [])

        resp = await api_client.post(
            "/recommend",
            json={"mode": "similar", "limit": 10},
            headers={"X-CSRF-Token": token},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["recommendations"] == []


@pytest.mark.asyncio
async def test_recommend_missing_profile_returns_404(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=76561198000000000)

    with (
        patch("hyperion.recommender.engine._load_profile", new_callable=AsyncMock) as mock_profile,
        patch("hyperion.entitlements.quota.consume_refresh", new_callable=AsyncMock),
    ):
        mock_profile.return_value = None

        resp = await api_client.post(
            "/recommend",
            json={"mode": "similar", "limit": 10},
            headers={"X-CSRF-Token": token},
        )

    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_recommend_invalid_mode_returns_422(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=76561198000000000)
    resp = await api_client.post(
        "/recommend",
        json={"mode": "banana", "limit": 10},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_recommend_mood_mode_accepted(api_client: AsyncClient) -> None:
    """Mood is a valid mode (spec §5 Mode 3). Empty candidates → 200 with []."""
    token = await _login(api_client, steam_id=76561198000000000)

    with (
        patch("hyperion.recommender.engine._load_profile", new_callable=AsyncMock) as mock_profile,
        patch("hyperion.recommender.engine.fetch_candidates", new_callable=AsyncMock) as mock_fetch,
        patch("hyperion.entitlements.quota.consume_refresh", new_callable=AsyncMock),
    ):
        mock_profile.return_value = _make_profile()
        mock_fetch.return_value = []

        resp = await api_client.post(
            "/recommend",
            json={"mode": "mood", "limit": 10},
            headers={"X-CSRF-Token": token},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "mood"
    assert data["recommendations"] == []


@pytest.mark.asyncio
async def test_recommend_limit_out_of_range_returns_422(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=76561198000000000)
    resp = await api_client.post(
        "/recommend",
        json={"mode": "similar", "limit": 999},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 422
