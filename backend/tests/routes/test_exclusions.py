"""Integration tests for /exclusions CRUD endpoints.

Uses mocked DB session + FakeRedis so tests run without live infra.
Real DB integration is verified by the smoke-test script that hits the
endpoints from a logged-in browser session.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.main import create_app
from hyperion.security.csrf import mint_token
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")


@pytest.fixture
async def session_mock() -> MagicMock:
    """A single shared session mock the test configures and the handler sees."""
    s = MagicMock()
    s.commit = AsyncMock()
    s.execute = AsyncMock(return_value=MagicMock())
    s.scalar = AsyncMock(return_value=None)
    return s


@pytest.fixture
async def api_client(session_mock: MagicMock) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def _fake_get_session():
        yield session_mock

    app.dependency_overrides[get_session] = _fake_get_session

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _login(api_client: AsyncClient, steam_id: int) -> str:
    settings = get_settings()
    attrs = await issue_session(steam_id=steam_id)
    api_client.cookies.set(settings.session_cookie_name, attrs["value"])
    return mint_token(attrs["value"])


@pytest.mark.asyncio
async def test_list_exclusions_returns_401_without_session() -> None:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/exclusions")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_exclusions_returns_shaped_payload(
    api_client: AsyncClient, session_mock: MagicMock
) -> None:
    await _login(api_client, steam_id=76561198000000000)

    # `name` is a reserved attribute on MagicMock (used for mock identity),
    # so we can't shadow it via kwargs. Use a SimpleNamespace instead — it
    # provides plain attribute access without any reserved-name collisions.
    from types import SimpleNamespace

    fake_row = SimpleNamespace(
        app_id=42700,
        platform="PS5",
        notes="finished it",
        created_at=datetime(2026, 5, 1, tzinfo=UTC),
        name="Resident Evil 2",
        cover_url="https://example.com/re2.jpg",
    )
    exec_result = MagicMock()
    exec_result.all.return_value = [fake_row]
    session_mock.execute = AsyncMock(return_value=exec_result)

    resp = await api_client.get("/exclusions")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["exclusions"]) == 1
    assert body["exclusions"][0]["app_id"] == 42700
    assert body["exclusions"][0]["name"] == "Resident Evil 2"
    assert body["exclusions"][0]["platform"] == "PS5"


@pytest.mark.asyncio
async def test_add_exclusion_csrf_required(api_client: AsyncClient) -> None:
    await _login(api_client, steam_id=76561198000000000)
    resp = await api_client.post("/exclusions", json={"app_id": 42700})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_add_exclusion_404_when_app_not_in_catalog(
    api_client: AsyncClient, session_mock: MagicMock
) -> None:
    token = await _login(api_client, steam_id=76561198000000000)
    session_mock.scalar = AsyncMock(return_value=None)

    resp = await api_client.post(
        "/exclusions",
        json={"app_id": 999999, "platform": "PS5"},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_add_exclusion_happy_path(api_client: AsyncClient, session_mock: MagicMock) -> None:
    token = await _login(api_client, steam_id=76561198000000000)
    session_mock.scalar = AsyncMock(return_value=42700)

    resp = await api_client.post(
        "/exclusions",
        json={"app_id": 42700, "platform": "PS5", "notes": "finished on PS5"},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body == {"app_id": 42700, "platform": "PS5", "notes": "finished on PS5"}
    session_mock.commit.assert_awaited()


@pytest.mark.asyncio
async def test_delete_exclusion_is_idempotent(
    api_client: AsyncClient, session_mock: MagicMock
) -> None:
    token = await _login(api_client, steam_id=76561198000000000)

    resp = await api_client.delete(
        "/exclusions/42700",
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 204
    session_mock.commit.assert_awaited()


@pytest.mark.asyncio
async def test_post_validates_app_id_positive(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=76561198000000000)
    resp = await api_client.post(
        "/exclusions",
        json={"app_id": 0},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_post_validates_field_lengths(api_client: AsyncClient) -> None:
    token = await _login(api_client, steam_id=76561198000000000)
    resp = await api_client.post(
        "/exclusions",
        json={"app_id": 42700, "platform": "x" * 100},
        headers={"X-CSRF-Token": token},
    )
    assert resp.status_code == 422
