"""Real SQL/session proof of captured account intent, independent of pending sync services."""

from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from hyperion.auth.deps import require_account_context, require_private_csrf
from hyperion.auth.session import CurrentUser, create_session
from hyperion.config import get_settings
from hyperion.models.user_preference import UserPreference
from hyperion.security.csrf import mint_token
from hyperion.security.csrf import router as csrf_router


async def test_assertion_precedes_csrf_and_domain_work(db_factory, account_sessions, fake_redis):
    app = FastAPI()
    app.include_router(csrf_router)
    executed = []
    async with db_factory.begin() as s:
        for user in (101, 202):
            s.add(
                UserPreference(
                    steam_id=user,
                    auth_generation=account_sessions[user],
                    revision=1,
                    declared_input_revision=0,
                    facet_weights={},
                )
            )

    @app.post("/private")
    async def mutate(user: Annotated[CurrentUser, Depends(require_private_csrf)]):
        executed.append(user.steam_id)
        async with db_factory.begin() as s:
            row = await s.get(UserPreference, user.steam_id)
            row.revision += 1
        return {"ok": True}

    @app.get("/private")
    async def read(user: Annotated[CurrentUser, Depends(require_account_context)]):
        return {"ok": True}

    cookie = await create_session(202, auth_generation=account_sessions[202])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.cookies.set(get_settings().session_cookie_name, cookie["value"])
        for token in ("bad", mint_token(cookie["value"])):
            response = await client.post(
                "/private",
                headers={
                    "X-Account-Incarnation": str(account_sessions[101]),
                    "X-CSRF-Token": token,
                },
            )
            assert response.status_code == 409
            assert response.json() == {"detail": {"code": "account_context_changed"}}
        for headers in ({}, {"X-Account-Incarnation": "broken"}):
            response = await client.get("/private", headers=headers)
            assert response.status_code == 400
            assert response.json()["detail"]["code"] == "account_context_required"
        response = await client.get(
            "/api/csrf", headers={"X-Account-Incarnation": str(account_sessions[101])}
        )
        assert response.status_code == 409 and "token" not in response.json()
        response = await client.post(
            "/private",
            headers={"X-Account-Incarnation": str(account_sessions[202]), "X-CSRF-Token": "bad"},
        )
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "csrf_failed"
        response = await client.post(
            "/private",
            headers=[
                (b"X-Account-Incarnation", str(account_sessions[202]).encode("ascii")),
                (b"X-CSRF-Token", b"\xc3\xa9"),
            ],
        )
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "csrf_failed"
        assert executed == []
        async with db_factory() as s:
            assert (await s.get(UserPreference, 202)).revision == 1
        # Same account / rotated session remains valid under captured incarnation.
        rotated = await create_session(202, auth_generation=account_sessions[202])
        client.cookies.set(get_settings().session_cookie_name, rotated["value"])
        response = await client.post(
            "/private",
            headers={
                "X-Account-Incarnation": str(account_sessions[202]),
                "X-CSRF-Token": mint_token(rotated["value"]),
            },
        )
        assert response.status_code == 200
        assert executed == [202]
        # Same Steam ID/new lifetime rejects the old captured context.
        async with db_factory.begin() as s:
            from sqlalchemy import delete

            from hyperion.auth.models import User

            await s.execute(delete(User).where(User.steam_id == 202))
            replacement = User(steam_id=202, auth_generation=uuid4())
            s.add(replacement)
            await s.flush()
            generation = replacement.auth_generation
        fresh = await create_session(202, auth_generation=generation)
        client.cookies.set(get_settings().session_cookie_name, fresh["value"])
        response = await client.post(
            "/private",
            headers={
                "X-Account-Incarnation": str(account_sessions[202]),
                "X-CSRF-Token": mint_token(fresh["value"]),
            },
        )
        assert response.status_code == 409
        assert executed == [202]
