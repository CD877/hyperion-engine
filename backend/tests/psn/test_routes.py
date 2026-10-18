import json

from httpx import ASGITransport, AsyncClient

from hyperion.auth.session import create_session
from hyperion.config import get_settings
from hyperion.db import get_session
from hyperion.main import create_app
from hyperion.security.csrf import mint_token


async def test_psn_route_requires_context_and_never_echoes_bad_secret(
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
        response = await client.post(
            "/connections/playstation",
            json={"npsso": "private-value"},
            headers={
                "X-Account-Incarnation": str(account_sessions[101]),
                "X-CSRF-Token": "invalid",
            },
        )
        assert response.status_code == 409
        headers = {
            "X-Account-Incarnation": str(account_sessions[202]),
            "X-CSRF-Token": mint_token(cookie["value"]),
        }
        for payload in ({"npsso": "private-value"}, {"npsso": {"secret": "private-value"}}, []):
            response = await client.post("/connections/playstation", json=payload, headers=headers)
            assert response.status_code == 400
            assert "private-value" not in response.text
        response = await client.post(
            "/connections/playstation",
            content='{"npsso":"private-value"',
            headers={**headers, "content-type": "application/json"},
        )
        assert response.status_code == 400 and "private-value" not in response.text
        response = await client.get("/connections/playstation", headers=headers)
        assert response.status_code == 200
        assert response.json()["connected"] is False


def test_psn_export_excludes_credentials_and_log_redacts_npsso():
    from hyperion.observability.logging import _redact
    from hyperion.privacy.tables import EXPORT_COLUMNS

    assert "credentials" not in EXPORT_COLUMNS["psn_connections"]
    assert "connect_attempt" not in EXPORT_COLUMNS["psn_connections"]
    assert "private-value" not in json.dumps(_redact({"npsso": "private-value"}))
