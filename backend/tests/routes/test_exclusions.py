"""Legacy exclusion HTTP compatibility verified against the real state source."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from hyperion.auth.session import create_session
from hyperion.models import CatalogGame
from hyperion.routes.exclusions import router
from hyperion.security.csrf import mint_token


@pytest.fixture
async def api_client(db_factory, account_sessions, fake_redis):
    app = FastAPI()
    app.include_router(router)
    async with db_factory.begin() as s:
        s.add(CatalogGame(app_id=10, name="Synthetic game"))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def login(client, generations):
    attrs = await create_session(101, auth_generation=generations[101])
    client.cookies.set(attrs["key"], attrs["value"])
    return {"X-CSRF-Token": mint_token(attrs["value"])}


async def test_exclusion_crud_is_tenant_scoped_and_idempotent(api_client, account_sessions):
    client = api_client
    assert (await client.get("/exclusions")).status_code == 401
    headers = await login(client, account_sessions)
    assert (await client.post("/exclusions", json={"app_id": 10})).status_code == 403
    assert (
        await client.post("/exclusions", json={"app_id": 9999}, headers=headers)
    ).status_code == 404
    body = {"app_id": 10, "platform": "PS5", "notes": "Finished elsewhere"}
    assert (await client.post("/exclusions", json=body, headers=headers)).json() == body
    first = (await client.get("/exclusions")).json()["exclusions"][0]
    assert {key: first[key] for key in ("app_id", "platform", "notes")} == body
    assert first["name"] == "Synthetic game" and first["created_at"]
    assert (
        await client.post("/exclusions", json={**body, "notes": "Corrected"}, headers=headers)
    ).status_code == 201
    assert (await client.get("/exclusions")).json()["exclusions"][0]["notes"] == "Corrected"
    for _ in range(2):
        assert (await client.delete("/exclusions/10", headers=headers)).status_code == 204
    assert (await client.delete("/exclusions/9999", headers=headers)).status_code == 204
    assert (await client.get("/exclusions")).json() == {"exclusions": []}


@pytest.mark.parametrize(
    "changes",
    [
        {"app_id": 0},
        {"app_id": True},
        {"platform": "x" * 41},
        {"notes": "x" * 501},
        {"steam_id": "202"},
    ],
)
async def test_exclusion_invalid_body_rejected(api_client, account_sessions, changes):
    headers = await login(api_client, account_sessions)
    assert (
        await api_client.post("/exclusions", json={"app_id": 10, **changes}, headers=headers)
    ).status_code == 422
    assert (await api_client.get("/exclusions")).json() == {"exclusions": []}
