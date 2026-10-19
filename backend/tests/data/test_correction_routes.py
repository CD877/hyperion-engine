"""Real HTTP/session/SQL correction boundary tests; no synthetic principal."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from hyperion.auth.session import create_session
from hyperion.models import CatalogGame, OwnedGame
from hyperion.models.data_version import UserDataVersion
from hyperion.security.csrf import mint_token

PREFERENCES = {
    "expected_revision": 0,
    "facet_weights": {"jrpg": 1.2},
    "timezone": None,
    "typical_available_minutes": None,
}
STATE = {
    "expected_revision": 0,
    "status": "playing",
    "excluded": False,
    "enjoyment": None,
    "platform": None,
    "note": None,
}


@pytest.fixture
async def correction_client(db_factory, account_sessions, fake_redis):
    from hyperion.routes import library, preferences

    app = FastAPI()
    app.include_router(preferences.router)
    app.include_router(library.router)
    async with db_factory.begin() as s:
        s.add_all(
            [
                CatalogGame(app_id=10, name="Minimal imported identity"),
                OwnedGame(steam_id=101, app_id=10, playtime_forever=42),
            ]
        )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def login(client, steam_id, generations):
    attrs = await create_session(steam_id, auth_generation=generations[steam_id])
    client.cookies.set(attrs["key"], attrs["value"])
    return {
        "X-Account-Incarnation": str(generations[steam_id]),
        "X-CSRF-Token": mint_token(attrs["value"]),
    }


@pytest.mark.parametrize(
    "path,body", [("/preferences", PREFERENCES), ("/library/games/10/state", STATE)]
)
async def test_new_routes_enforce_session_context_and_csrf_before_sql(
    correction_client, account_sessions, path, body
):
    client = correction_client
    assert (await client.get(path)).status_code == 401
    assert (await client.patch(path, json=body)).status_code == 401
    headers = await login(client, 202, account_sessions)
    assert (await client.get(path)).json() == {"detail": {"code": "account_context_required"}}
    assert (await client.get(path, headers={"X-Account-Incarnation": "bad"})).status_code == 400
    for token in ("bad", headers["X-CSRF-Token"]):
        response = await client.patch(
            path,
            json=body,
            headers={
                **headers,
                "X-Account-Incarnation": str(account_sessions[101]),
                "X-CSRF-Token": token,
            },
        )
        assert (
            response.status_code == 409
            and response.json()["detail"]["code"] == "account_context_changed"
        )
    for token in (None, "bad"):
        response = await client.patch(
            path,
            json=body,
            headers={
                "X-Account-Incarnation": str(account_sessions[202]),
                **({"X-CSRF-Token": token} if token else {}),
            },
        )
        assert response.status_code == 403 and response.json()["detail"]["code"] == "csrf_failed"
    response = await client.get(path, headers=headers)
    assert response.status_code == 200 and response.json()["revision"] == 0


async def test_preferences_reload_conflict_neutral_reset_and_tenant(
    correction_client, account_sessions
):
    client = correction_client
    headers = await login(client, 101, account_sessions)
    first = await client.patch("/preferences", json=PREFERENCES, headers=headers)
    assert first.status_code == 200 and first.json()["revision"] == 1
    response = await client.patch(
        "/preferences", json={**PREFERENCES, "facet_weights": {"jrpg": 0.5}}, headers=headers
    )
    assert response.status_code == 409 and response.json() == {
        "detail": {"code": "revision_conflict", "current_revision": 1}
    }
    assert (await client.get("/preferences", headers=headers)).json() == first.json()
    reset = await client.patch(
        "/preferences",
        json={**PREFERENCES, "expected_revision": 1, "facet_weights": {}},
        headers=headers,
    )
    assert (
        reset.status_code == 200
        and reset.json()["revision"] == 2
        and reset.json()["facet_weights"] == {}
    )
    other = await login(client, 202, account_sessions)
    assert (await client.get("/preferences", headers=other)).json()["revision"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"steam_id": "202"},
        {"unknown": True},
        {"facet_weights": {"invented": 1.2}},
        {"facet_weights": {"jrpg": 0.24}},
        {"facet_weights": {"jrpg": 2.01}},
        {"facet_weights": {"jrpg": True}},
        {"timezone": "Mars/Nope"},
        {"typical_available_minutes": 45},
        {"expected_revision": True},
    ],
)
async def test_invalid_preferences_preserve_previous_value(
    correction_client, account_sessions, changes
):
    headers = await login(correction_client, 101, account_sessions)
    assert (
        await correction_client.patch("/preferences", json=PREFERENCES, headers=headers)
    ).status_code == 200
    response = await correction_client.patch(
        "/preferences", json={**PREFERENCES, "expected_revision": 1, **changes}, headers=headers
    )
    assert response.status_code == 422
    saved = (await correction_client.get("/preferences", headers=headers)).json()
    assert saved["revision"] == 1 and saved["facet_weights"] == {"jrpg": 1.2}


async def test_state_roundtrip_undo_minimal_identity_and_observations(
    correction_client, account_sessions, db_factory
):
    headers = await login(correction_client, 101, account_sessions)
    path = "/library/games/10/state"
    original = (await correction_client.get(path, headers=headers)).json()
    response = await correction_client.patch(path, json=STATE, headers=headers)
    assert response.status_code == 200
    assert response.json()["enjoyment"] is None and response.json()["source"] == "user_report"
    assert (await correction_client.patch(path, json=STATE, headers=headers)).status_code == 409
    assert (await correction_client.get(path, headers=headers)).json() == response.json()
    undo = {key: original[key] for key in STATE if key != "expected_revision"}
    assert (
        await correction_client.patch(path, json={**undo, "expected_revision": 1}, headers=headers)
    ).json()["revision"] == 2
    for method in (correction_client.get, correction_client.patch):
        kwargs = {"json": STATE} if method == correction_client.patch else {}
        assert (
            await method("/library/games/99999/state", headers=headers, **kwargs)
        ).status_code == 404
    async with db_factory() as s:
        assert (await s.get(OwnedGame, (101, 10))).playtime_forever == 42
        assert (await s.get(UserDataVersion, 101)).state_revision == 2
    other = await login(correction_client, 202, account_sessions)
    assert (await correction_client.get(path, headers=other)).json()["revision"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "steam_sync"},
        {"user_id": 202},
        {"status": "intent_to_play"},
        {"enjoyment": "maybe"},
        {"platform": "x" * 41},
        {"note": "x" * 501},
        {"excluded": "false"},
    ],
)
async def test_invalid_state_never_saves(correction_client, account_sessions, changes):
    headers = await login(correction_client, 101, account_sessions)
    response = await correction_client.patch(
        "/library/games/10/state", json={**STATE, **changes}, headers=headers
    )
    assert response.status_code == 422
    assert (await correction_client.get("/library/games/10/state", headers=headers)).json()[
        "revision"
    ] == 0


async def test_full_replacement_fields_and_nonfinite_values_required(
    correction_client, account_sessions
):
    headers = await login(correction_client, 101, account_sessions)
    for path, body in (("/preferences", PREFERENCES), ("/library/games/10/state", STATE)):
        for key in body:
            assert (
                await correction_client.patch(
                    path, json={k: v for k, v in body.items() if k != key}, headers=headers
                )
            ).status_code == 422
    for value in ("NaN", "Infinity", "-Infinity"):
        response = await correction_client.patch(
            "/preferences",
            content='{"expected_revision":0,"facet_weights":{"jrpg":'
            + value
            + '},"timezone":null,"typical_available_minutes":null}',
            headers={**headers, "Content-Type": "application/json"},
        )
        assert response.status_code == 422


async def test_exclusions_use_current_state_preserve_testimony_and_metadata(
    db_factory, account_sessions, fake_redis
):
    from hyperion.routes.exclusions import router
    from hyperion.routes.library import router as library_router

    app = FastAPI()
    app.include_router(router)
    app.include_router(library_router)
    async with db_factory.begin() as s:
        s.add(CatalogGame(app_id=10, name="Synthetic game"))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = await login(client, 101, account_sessions)
        path = "/library/games/10/state"
        body = {
            **STATE,
            "enjoyment": "enjoyed",
            "platform": "PS5",
            "note": "Keep this",
            "excluded": True,
        }
        assert (await client.patch(path, json=body, headers=headers)).status_code == 200
        listed = await client.get("/exclusions", headers=headers)
        assert listed.json()["exclusions"][0]["notes"] == "Keep this"
        # Legacy headerless callers keep compatibility; supplied intent is still checked.
        token = {"X-CSRF-Token": headers["X-CSRF-Token"]}
        assert (await client.delete("/exclusions/10", headers=token)).status_code == 204
        saved = (await client.get(path, headers=headers)).json()
        assert saved["status"] == "playing" and saved["enjoyment"] == "enjoyed"
        assert not saved["excluded"] and saved["platform"] == "PS5" and saved["note"] == "Keep this"
        assert saved["revision"] == 2
        assert (await client.get("/exclusions", headers=headers)).json() == {"exclusions": []}
        added = await client.post(
            "/exclusions",
            json={"app_id": 10, "platform": "Switch", "notes": "updated"},
            headers=token,
        )
        assert added.status_code == 201
        saved = (await client.get(path, headers=headers)).json()
        assert saved["excluded"] and saved["revision"] == 3 and saved["status"] == "playing"
        assert saved["note"] == "updated" and saved["platform"] == "Switch"
        other = await login(client, 202, account_sessions)
        assert (await client.get("/exclusions", headers=other)).json() == {"exclusions": []}


async def test_out_of_database_range_catalog_id_is_a_404(correction_client, account_sessions):
    headers = await login(correction_client, 101, account_sessions)
    path = "/library/games/999999999999999999999999/state"
    assert (await correction_client.get(path, headers=headers)).status_code == 404
    assert (await correction_client.patch(path, json=STATE, headers=headers)).status_code == 404


async def test_account_switch_with_overlapping_revisions_does_not_rebind(
    correction_client, account_sessions
):
    client = correction_client
    first_headers = await login(client, 101, account_sessions)
    assert (
        await client.patch("/preferences", json=PREFERENCES, headers=first_headers)
    ).status_code == 200
    second_headers = await login(client, 202, account_sessions)
    saved = await client.patch(
        "/preferences", json={**PREFERENCES, "facet_weights": {"jrpg": 0.5}}, headers=second_headers
    )
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    for token in (first_headers["X-CSRF-Token"], second_headers["X-CSRF-Token"]):
        response = await client.patch(
            "/preferences",
            json={**PREFERENCES, "expected_revision": 1, "facet_weights": {}},
            headers={**first_headers, "X-CSRF-Token": token},
        )
        assert (
            response.status_code == 409
            and response.json()["detail"]["code"] == "account_context_changed"
        )
    assert (await client.get("/preferences", headers=second_headers)).json() == saved.json()


@pytest.mark.parametrize(
    "path,body", [("/preferences", PREFERENCES), ("/library/games/10/state", STATE)]
)
async def test_revision_bound_rejects_values_outside_database_integer(
    correction_client, account_sessions, path, body
):
    headers = await login(correction_client, 101, account_sessions)
    response = await correction_client.patch(
        path, json={**body, "expected_revision": 2**31}, headers=headers
    )
    assert response.status_code == 422
    assert (await correction_client.get(path, headers=headers)).json()["revision"] == 0


async def test_native_catalog_state_saved_completed_and_excluded(
    correction_client, account_sessions, db_factory
):
    async with db_factory.begin() as session:
        session.add(
            CatalogGame(
                app_id=-10, name="Native", catalog_id="playstation:native", platforms=["PS4"]
            )
        )
    headers = await login(correction_client, 101, account_sessions)
    response = await correction_client.patch(
        "/library/games/-10/state",
        json={**STATE, "status": "completed", "excluded": True},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["app_id"] == -10 and response.json()["status"] == "completed"
    assert (await correction_client.get("/library/games/-10/state", headers=headers)).json()[
        "excluded"
    ]
    assert (
        await correction_client.get("/library/games/0/state", headers=headers)
    ).status_code == 404
    assert (
        await correction_client.get("/library/games/-11/state", headers=headers)
    ).status_code == 404
