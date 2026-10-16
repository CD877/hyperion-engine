"""Regression for actual Q1 delayed A-logout/B-login cookie overwrite."""

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from hyperion.auth import routes, session
from hyperion.security.csrf import mint_token


async def test_logout_revokes_server_session_without_ambient_cookie_delete(
    account_sessions, fake_redis
):
    app = FastAPI()
    app.include_router(routes.router)
    cookie = await session.create_session(101, auth_generation=account_sessions[101])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set(cookie["key"], cookie["value"])
        response = await client.post(
            "/auth/logout",
            headers={
                "X-Account-Incarnation": str(account_sessions[101]),
                "X-CSRF-Token": mint_token(cookie["value"]),
            },
        )
    assert response.status_code == 204
    assert await session.refresh_session(cookie["value"]) is None
    assert "set-cookie" not in response.headers
