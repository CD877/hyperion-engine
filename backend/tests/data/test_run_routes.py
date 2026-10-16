"""Actual HTTP -> real generator -> saved SQL, not route service mocks."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from hyperion.auth.session import create_session
from hyperion.main import create_app
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.recommendation_run import RecommendationRun
from hyperion.security.csrf import mint_token


@pytest.fixture
async def run_client(account_sessions, fake_redis, db_factory):
    async with db_factory.begin() as db:
        db.add(CatalogGame(app_id=730, name="Synthetic choice", positive=90, negative=10))
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        yield client


async def headers(client, generations, owner=101):
    cookie = await create_session(owner, auth_generation=generations[owner])
    client.cookies.set(cookie["key"], cookie["value"])
    return {
        "X-Account-Incarnation": str(generations[owner]),
        "X-CSRF-Token": mint_token(cookie["value"]),
    }


async def test_real_run_routes_strict_replay_live_quota_and_isolation(
    run_client, account_sessions, db_factory
):
    c = run_client
    body = {
        "request_id": str(uuid4()),
        "mode": "playstyle",
        "scope": "either",
        "force_refresh": True,
    }
    assert (await c.get("/recommend/runs/current")).status_code == 401
    h = await headers(c, account_sessions)
    assert (await c.get("/recommend/runs/current")).status_code == 400
    assert (await c.get("/recommend/runs/current", headers=h)).status_code == 404
    assert (
        await c.post(
            "/recommend/runs",
            json=body,
            headers={"X-Account-Incarnation": h["X-Account-Incarnation"]},
        )
    ).status_code == 403
    for token in ["bad", h["X-CSRF-Token"]]:
        wrong = await c.post(
            "/recommend/runs",
            json=body,
            headers={
                **h,
                "X-Account-Incarnation": str(account_sessions[202]),
                "X-CSRF-Token": token,
            },
        )
        assert (
            wrong.status_code == 409 and wrong.json()["detail"]["code"] == "account_context_changed"
        )
    first = await c.post("/recommend/runs", json=body, headers=h)
    assert first.status_code == 201, first.text
    second = await c.post("/recommend/runs", json={**body, "request_id": str(uuid4())}, headers=h)
    assert second.status_code == 201, second.text
    replay = await c.post("/recommend/runs", json=body, headers=h)
    assert replay.status_code == 200 and replay.json()["run"] == first.json()["run"]
    assert replay.json()["quota"]["used"] == 2
    current = await c.get("/recommend/runs/current", headers=h)
    assert current.json() == replay.json()
    rid = first.json()["run"]["run_id"]
    assert (await c.get(f"/recommend/runs/{rid}", headers=h)).json() == replay.json()
    assert (
        await c.post("/recommend/runs", json={**body, "score": 1}, headers=h)
    ).status_code == 422
    h = await headers(c, account_sessions, 202)
    assert (await c.get(f"/recommend/runs/{rid}", headers=h)).status_code == 404
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 2


async def test_narration_never_accepts_caller_facts(run_client, account_sessions):
    h = await headers(run_client, account_sessions)
    response = await run_client.post(
        "/recommend/narrate",
        headers=h,
        json={
            "mode": "playstyle",
            "game_name": "Forged",
            "score": 1,
            "reasons": ["fabricated fact"],
            "explanation": {},
        },
    )
    assert response.status_code == 503


async def test_legacy_surfaces_project_saved_facts_without_redis_refresh_charge(
    run_client, account_sessions, db_factory, monkeypatch
):
    from datetime import UTC, datetime

    from hyperion.entitlements import quota
    from hyperion.models.library_membership import (
        CurrentLibraryMembership,
        LibraryMembershipSnapshot,
    )
    from hyperion.recommendation_runs import repository

    async def forbidden(*args, **kwargs):
        raise AssertionError("legacy Redis refresh precharge remains")

    monkeypatch.setattr(quota, "consume_refresh", forbidden)
    async with db_factory.begin() as db:
        snapshot = LibraryMembershipSnapshot(
            id=uuid4(),
            steam_id=101,
            auth_generation=account_sessions[101],
            revision=1,
            complete=True,
            include_played_free_games=True,
            game_count=1,
            source_job_id=uuid4(),
            observed_at=datetime.now(UTC),
        )
        db.add(snapshot)
        await db.flush()
        db.add(
            CurrentLibraryMembership(
                steam_id=101,
                auth_generation=account_sessions[101],
                app_id=730,
                present=True,
                revision=1,
                last_seen_snapshot_id=snapshot.id,
                reconciled_snapshot_id=snapshot.id,
            )
        )
    h = await headers(run_client, account_sessions)
    for path in ["/recommend", "/recommend/decision-report"]:
        response = await run_client.post(
            path + "?steam_id=202", headers=h, json={"mode": "playstyle"}
        )
        assert response.status_code == 200, response.text
        async with db_factory() as db:
            row = await db.scalar(
                select(RecommendationRun).order_by(RecommendationRun.created_at.desc()).limit(1)
            )
            assert row is not None and row.force_refresh
            stored = repository.read_content(row)
        assert str(response.json()["steam_id"]) == "101"
        if path == "/recommend":
            item = response.json()["recommendations"][0]
            assert item["reasons"] == list(stored.generated.items[0].reasons)
            assert item["score"] == stored.generated.items[0].score
        else:
            item = response.json()["items"][0]
            assert item["why_this_fits"] == stored.generated.items[0].shown_reason
            assert item["verdict"] == stored.generated.items[0].verdict
            assert item["risk"] is None and item["best_time_to_play"] is None
            assert response.json()["notes"] == stored.run.notes
            assert {
                "app_id",
                "igdb_game_id",
                "name",
                "cover_url",
                "score",
                "verdict",
                "confidence",
                "why_this_fits",
                "risk",
                "best_time_to_play",
                "evidence_tags",
                "source_mode",
                "rank",
            } <= item.keys()
    third = await run_client.post(
        "/recommend", headers={"X-CSRF-Token": h["X-CSRF-Token"]}, json={"mode": "playstyle"}
    )
    assert third.status_code == 200
    fourth = await run_client.post(
        "/recommend/decision-report", headers=h, json={"mode": "playstyle"}
    )
    assert fourth.status_code == 429
    detail = fourth.json()["detail"]
    assert detail["quota"]["used"] == 3 and detail["quota"]["remaining"] == 0
    assert fourth.headers["Retry-After"] == str(detail["retry_after_seconds"])
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 3
