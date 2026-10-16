import json

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from hyperion.auth.session import create_session
from hyperion.security.csrf import mint_token


async def test_strict_export_delete_and_no_delayed_cookie_clear(
    account_sessions, fake_redis, monkeypatch, db_factory
):
    from hyperion.routes import me

    monkeypatch.setattr(me, "get_sessionmaker", lambda: db_factory, raising=False)
    app = FastAPI()
    app.include_router(me.router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/me/export")).status_code == 401
        cookie = await create_session(101, auth_generation=account_sessions[101])
        client.cookies.set(cookie["key"], cookie["value"])
        headers = {
            "X-Account-Incarnation": str(account_sessions[101]),
            "X-CSRF-Token": mint_token(cookie["value"]),
        }
        assert (await client.get("/me/export")).status_code == 400
        assert (await client.delete("/me")).status_code == 400
        wrong = {**headers, "X-Account-Incarnation": str(account_sessions[202])}
        assert (await client.delete("/me", headers=wrong)).status_code == 409
        assert (
            await client.delete(
                "/me", headers={"X-Account-Incarnation": headers["X-Account-Incarnation"]}
            )
        ).status_code == 403
        response = await client.get("/me/export", headers=headers)
        assert response.status_code == 200
        assert response.headers["content-disposition"].startswith("attachment;")
        assert json.loads(response.content)["steam_id"] == "101"
        response = await client.delete("/me", headers=headers)
        assert response.status_code == 204
        assert "set-cookie" not in response.headers
        assert (await client.get("/me")).status_code == 401


async def test_startup_refuses_missing_journal_and_reconciles_restored_generation(
    db_factory, account_sessions, fake_redis, monkeypatch, tmp_path
):
    from hyperion.auth.models import User
    from hyperion.config import get_settings
    from hyperion.main import create_app
    from hyperion.privacy.journal import JournalUnavailable
    from hyperion.privacy.service import erase_user_data

    generation = account_sessions[101]
    await erase_user_data(db_factory, fake_redis, 101, expected_auth_generation=generation)
    async with db_factory.begin() as db:
        db.add(User(steam_id=101, auth_generation=generation))
    app = create_app()
    async with app.router.lifespan_context(app), db_factory() as db:
        assert await db.get(User, 101) is None
    # Existing files are never synthesized when configuration points to lost storage.
    with monkeypatch.context() as patch:
        patch.setenv("ERASURE_JOURNAL_PATH", str(tmp_path / "missing" / "intents.jsonl"))
        get_settings.cache_clear()
        with pytest.raises(JournalUnavailable):
            async with app.router.lifespan_context(app):
                pass
        assert not (tmp_path / "missing").exists()
    get_settings.cache_clear()


async def test_restore_orphan_legacy_rows_quarantine_and_cannot_attach_to_new_login(
    db_factory, fake_redis
):
    from hyperion.auth.routes import _upsert_user
    from hyperion.models.owned_game import OwnedGame
    from hyperion.privacy.journal import JournalUnavailable
    from hyperion.privacy.service import reconcile_erasure

    async with db_factory.begin() as db:
        db.add(OwnedGame(steam_id=999, app_id=730, playtime_forever=10))
    with pytest.raises(JournalUnavailable):
        await reconcile_erasure(db_factory, fake_redis)
    async with db_factory.begin() as db:
        with pytest.raises(JournalUnavailable):
            await _upsert_user(db, 999)


async def test_startup_failure_closes_database_and_redis(monkeypatch):
    from unittest.mock import AsyncMock

    from hyperion import main
    from hyperion.privacy import service
    from hyperion.privacy.journal import JournalUnavailable

    fail = AsyncMock(side_effect=JournalUnavailable())
    close, dispose = AsyncMock(), AsyncMock()
    monkeypatch.setattr(service, "reconcile_erasure", fail)
    monkeypatch.setattr(main, "close_redis", close)
    monkeypatch.setattr(main, "dispose_engine", dispose)
    app = main.create_app()
    with pytest.raises(JournalUnavailable):
        async with app.router.lifespan_context(app):
            pass
    close.assert_awaited_once()
    dispose.assert_awaited_once()
