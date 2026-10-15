from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from hyperion.auth.session import create_session
from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.main import create_app
from hyperion.models.sync_job import SyncJob
from hyperion.security.csrf import mint_token


async def test_captured_account_context_wins_before_csrf_and_cannot_write_b(
    db_factory, account_sessions, fake_redis
):
    app = create_app()

    async def db():
        async with db_factory() as s:
            yield s

    app.dependency_overrides[get_session] = db
    cookie = await create_session(202, auth_generation=account_sessions[202])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set(get_settings().session_cookie_name, cookie["value"])
        body = {"request_id": str(uuid4())}
        headers = {"X-Account-Incarnation": str(account_sessions[101]), "X-CSRF-Token": "invalid"}
        response = await client.post("/sync", json=body, headers=headers)
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "account_context_changed"
        response = await client.get("/sync/status")
        assert response.status_code == 400
        headers = {
            "X-Account-Incarnation": str(account_sessions[202]),
            "X-CSRF-Token": mint_token(cookie["value"]),
        }
        response = await client.post("/sync", json=body, headers=headers)
        assert response.status_code == 202
        response = await client.get(
            "/api/csrf", headers={"X-Account-Incarnation": str(account_sessions[101])}
        )
        assert response.status_code == 409
    async with db_factory() as s:
        jobs = (await s.scalars(select(SyncJob))).all()
        assert len(jobs) == 1 and jobs[0].steam_id == 202


def test_canonical_sync_status_route_matches_frozen_transport():
    routes = {
        (method, route.path)
        for route in create_app().routes
        for method in getattr(route, "methods", ())
    }
    assert ("GET", "/sync/status") in routes
    assert ("POST", "/sync") in routes
    assert ("GET", "/sync") not in routes
