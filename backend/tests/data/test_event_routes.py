from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from hyperion.auth.session import create_session
from hyperion.security.csrf import mint_token


@pytest.fixture
async def event_client(account_sessions, fake_redis):
    from hyperion.routes.recommendation_events import router

    app = FastAPI()
    app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def login(client, generations, owner=101):
    attrs = await create_session(owner, auth_generation=generations[owner])
    client.cookies.set(attrs["key"], attrs["value"])
    return {
        "X-Account-Incarnation": str(generations[owner]),
        "X-CSRF-Token": mint_token(attrs["value"]),
    }


async def test_event_routes_strict_context_and_replay(event_client, account_sessions, saved_run):
    c = event_client
    path = f"/recommend/runs/{saved_run.run_id}/events"
    body = {
        "event_id": str(uuid4()),
        "impression_id": str(saved_run.items[0].impression_id),
        "kind": "dismissed",
    }
    assert (await c.get(path)).status_code == 401
    assert (await c.post(path, json=body)).status_code == 401
    h = await login(c, account_sessions)
    assert (await c.get(path)).status_code == 400
    assert (await c.get(path, headers={"X-Account-Incarnation": "bad"})).status_code == 400
    assert (
        await c.post(path, json=body, headers={"X-Account-Incarnation": h["X-Account-Incarnation"]})
    ).status_code == 403
    for token in ["bad", h["X-CSRF-Token"]]:
        response = await c.post(
            path,
            json=body,
            headers={
                **h,
                "X-Account-Incarnation": str(account_sessions[202]),
                "X-CSRF-Token": token,
            },
        )
        assert (
            response.status_code == 409
            and response.json()["detail"]["code"] == "account_context_changed"
        )
    first = await c.post(path, json=body, headers=h)
    assert first.status_code == 201
    replay = await c.post(path, json=body, headers=h)
    assert replay.status_code == 200 and replay.json() == first.json()
    assert (
        await c.post(path, json={**body, "reason": "not_tonight"}, headers=h)
    ).status_code == 409
    result = await c.get(path, headers=h)
    assert result.status_code == 200
    data = result.json()
    assert data["events"][0]["scope"] == "this_run"
    assert data["this_run_dismissed_app_ids"] == [730]
    assert data["issued_count"] == 1 and data["visible_count"] == 0
    assert data["reports"] == [] and data["observations"] == []
    h = await login(c, account_sessions, 202)
    assert (await c.get(path, headers=h)).status_code == 404
    assert (await c.post(path, json=body, headers=h)).status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"source": "steam_sync"},
        {"steam_id": "202"},
        {"rank": 1},
        {"score": 1},
        {"shown_reason": "forged"},
        {"kind": "playtime_increased"},
        {"kind": "nope"},
        {"note": "x" * 501},
        {"kind": "intended_play", "scope": None},
    ],
)
async def test_forged_event_payload_rejected(event_client, account_sessions, saved_run, change):
    h = await login(event_client, account_sessions)
    body = {
        "event_id": str(uuid4()),
        "impression_id": str(saved_run.items[0].impression_id),
        "kind": "intended_play",
        **change,
    }
    response = await event_client.post(
        f"/recommend/runs/{saved_run.run_id}/events", json=body, headers=h
    )
    assert response.status_code == 422
