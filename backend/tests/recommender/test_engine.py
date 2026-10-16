"""Legacy recommendation HTTP validation and truthful empty-result behavior."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from hyperion.main import create_app
from hyperion.security.csrf import mint_token
from tests.auth_helpers import issue_session

pytestmark = pytest.mark.usefixtures("account_sessions")


@pytest.fixture
async def api_client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        yield client


async def login(client):
    cookie = await issue_session(101)
    client.cookies.set(cookie["key"], cookie["value"])
    return {"X-CSRF-Token": mint_token(cookie["value"])}


@pytest.mark.parametrize("mode", ["similar", "playstyle", "mood"])
async def test_empty_unknown_library_is_corrective_not_success_or_sync_gate(api_client, mode):
    headers = await login(api_client)
    response = await api_client.post("/recommend", json={"mode": mode}, headers=headers)
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "no_eligible_candidates"
    assert detail["reason_code"] == "membership_unknown"
    assert detail["suggested_scope"] == "either"


@pytest.mark.parametrize("body", [{"mode": "banana"}, {"mode": "similar", "limit": 999}])
async def test_invalid_legacy_request_is_rejected(api_client, body):
    headers = await login(api_client)
    assert (await api_client.post("/recommend", json=body, headers=headers)).status_code == 422
