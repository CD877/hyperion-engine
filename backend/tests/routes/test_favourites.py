"""The /favourites routes over real HTTP, session, CSRF and SQL (spec §7.4)."""

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from hyperion.auth.session import create_session
from hyperion.evidence import EvidenceRef
from hyperion.favourites import service
from hyperion.models.catalog_game import CatalogGame
from hyperion.security.csrf import mint_token

TOP = "/favourites/declared/top_five"


@pytest.fixture
async def client(db_factory, account_sessions, fake_redis):
    from hyperion.routes import favourites

    app = FastAPI()
    app.include_router(favourites.router)
    async with db_factory.begin() as db:
        db.add_all(CatalogGame(app_id=n, name=f"Game {n}") for n in range(1, 8))
        db.add(
            CatalogGame(
                app_id=-7,
                name="Native Game",
                metadata_status="ready",
                catalog_id="playstation:native-game",
            )
        )
        db.add(CatalogGame(app_id=90, name="Gone Game", metadata_status="withdrawn"))
        db.add_all(CatalogGame(app_id=n, name=f"RPG {n}", tags={"JRPG": 10}) for n in (8, 9))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


async def login(http, steam_id, generations):
    attrs = await create_session(steam_id, auth_generation=generations[steam_id])
    http.cookies.set(attrs["key"], attrs["value"])
    return {
        "X-Account-Incarnation": str(generations[steam_id]),
        "X-CSRF-Token": mint_token(attrs["value"]),
    }


@pytest.fixture
async def headers(client, account_sessions):
    return await login(client, 101, account_sessions)


async def test_write_reports_the_consequence_as_structure(client, headers):
    written = await client.put(f"{TOP}/8", headers=headers)
    assert written.status_code == 200
    assert written.json()["consequence"] == {
        "shapes": True,
        "property": {"kind": "facet", "key": "jrpg", "label": "jrpg", "facet_id": "jrpg"},
        "catalog_count": 1,
        "library_count": None,
        "already": False,
        "still_elsewhere": False,
        "reason": None,
    }
    listing = (await client.get("/favourites", headers=headers)).json()["favourites"]
    assert listing[0]["property"] == written.json()["consequence"]["property"]
    assert listing[0]["shapes"] is True
    removed = await client.delete(f"{TOP}/8", headers=headers)
    assert removed.json()["consequence"]["shapes"] is False


async def test_put_is_idempotent_and_reported(client, headers):
    first = await client.put(f"{TOP}/1", headers=headers)
    assert first.status_code == 200 and first.json()["changed"] is True
    again = await client.put(f"{TOP}/1", headers=headers)
    assert again.status_code == 200 and again.json()["changed"] is False
    listing = await client.get("/favourites", headers=headers)
    assert [f["app_id"] for f in listing.json()["favourites"]] == [1]
    gone = await client.delete(f"{TOP}/1", headers=headers)
    assert gone.status_code == 200 and gone.json()["changed"] is True
    absent = await client.delete(f"{TOP}/1", headers=headers)
    assert absent.status_code == 200 and absent.json()["changed"] is False


async def test_sixth_top_five_is_409(client, headers):
    for app_id in range(1, 6):
        assert (await client.put(f"{TOP}/{app_id}", headers=headers)).status_code == 200
    response = await client.put(f"{TOP}/6", headers=headers)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "top_five_full"


async def test_not_for_me_is_409(client, headers, db_factory, account_sessions):
    from hyperion.models.user_game_state import UserGameStateRow

    async with db_factory.begin() as db:
        db.add(
            UserGameStateRow(
                steam_id=101,
                auth_generation=account_sessions[101],
                app_id=1,
                enjoyment="not_for_me",
            )
        )
    response = await client.put(f"{TOP}/1", headers=headers)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "favourite_not_for_me"


@pytest.mark.parametrize("app_id", [999, 90])
async def test_unknown_and_withdrawn_404(client, headers, app_id):
    for method, path in (("PUT", f"{TOP}/{app_id}"), ("PUT", f"/favourites/passes/{app_id}")):
        response = await client.request(method, path, headers=headers)
        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "unknown_catalog_game"


async def test_bad_prompt_key_422(client, headers):
    for method in ("PUT", "DELETE"):
        response = await client.request(
            method, "/favourites/declared/not_a_prompt/1", headers=headers
        )
        assert response.status_code == 422


async def test_native_row_declares(client, headers):
    response = await client.put(f"{TOP}/-7", headers=headers)
    assert response.status_code == 200
    assert [
        f["app_id"] for f in (await client.get("/favourites", headers=headers)).json()["favourites"]
    ] == [-7]


async def test_passes_roundtrip(client, headers):
    assert (await client.put("/favourites/passes/1", headers=headers)).json()["changed"] is True
    assert (await client.put("/favourites/passes/1", headers=headers)).json()["changed"] is False
    assert (await client.delete("/favourites/passes/1", headers=headers)).json()["changed"] is True


async def test_search_min_length_and_limit(client, headers, db_factory):
    async with db_factory.begin() as db:
        db.add_all(CatalogGame(app_id=100 + n, name=f"Search Hit {n:02d}") for n in range(15))
        db.add(CatalogGame(app_id=201, name="100% Orange Juice"))
        db.add(CatalogGame(app_id=202, name="1000 Orange Juice"))
    assert (
        await client.get("/favourites/search", params={"q": "a"}, headers=headers)
    ).status_code == 422
    assert (await client.get("/favourites/search", headers=headers)).status_code == 422
    hits = (
        await client.get("/favourites/search", params={"q": "search hit"}, headers=headers)
    ).json()
    assert len(hits["hits"]) == 10
    literal = (await client.get("/favourites/search", params={"q": "100%"}, headers=headers)).json()
    assert [h["name"] for h in literal["hits"]] == ["100% Orange Juice"]


async def test_guesses_fill_open_slots(client, headers, monkeypatch):
    refs = tuple(
        EvidenceRef(
            evidence_id=f"game_trajectory:{n}",
            kind="game_trajectory",
            source="steam",
            app_ids=(n,),
            observed_at=datetime(2026, 11, 1, tzinfo=UTC),
            sample_size=1,
            coverage=None,
            strength="limited",
            detail={"app_id": n, "name": f"Game {n}", "hours_total": float(100 - n)},
        )
        for n in range(1, 7)
    )

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return refs

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    for app_id in (1, 2):
        await client.put(f"{TOP}/{app_id}", headers=headers)
    body = (await client.get("/favourites/guesses", headers=headers)).json()
    assert [g["app_id"] for g in body["guesses"]] == [3, 4, 5]
    assert body["has_history"] is True
    assert body["guesses"][0]["basis"] == ["hours"]


async def test_guesses_without_snapshot(client, headers):
    body = (await client.get("/favourites/guesses", headers=headers)).json()
    assert body == {"guesses": [], "has_history": False}


async def test_guesses_for_a_snapshot_of_zero_games(client, headers, monkeypatch):
    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return ()

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    body = (await client.get("/favourites/guesses", headers=headers)).json()
    assert body == {"guesses": [], "has_history": False}


async def test_stale_incarnation_409(client, headers, account_sessions):
    stale = {**headers, "X-Account-Incarnation": str(account_sessions[202])}
    for call in (
        client.get("/favourites", headers=stale),
        client.put(f"{TOP}/1", headers=stale),
    ):
        response = await call
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "account_context_changed"


async def test_reads_need_a_session_and_the_incarnation_header(client, account_sessions):
    assert (await client.get("/favourites")).status_code == 401
    await login(client, 101, account_sessions)  # cookie only; the headers are dropped
    # Without the header a read is a 400, not a legacy fallback.
    bare = await client.get("/favourites")
    assert bare.status_code == 400
    assert bare.json()["detail"]["code"] == "account_context_required"


async def test_mutation_without_csrf_403(client, headers):
    no_token = {"X-Account-Incarnation": headers["X-Account-Incarnation"]}
    for token in (None, "bad"):
        sent = {**no_token, **({"X-CSRF-Token": token} if token else {})}
        for method, path in (
            ("PUT", f"{TOP}/1"),
            ("DELETE", f"{TOP}/1"),
            ("PUT", "/favourites/passes/1"),
        ):
            response = await client.request(method, path, headers=sent)
            assert response.status_code == 403
            assert response.json()["detail"]["code"] == "csrf_failed"
    assert (await client.get("/favourites", headers=headers)).json()["favourites"] == []


async def test_other_account_is_isolated(client, headers, account_sessions):
    await client.put(f"{TOP}/1", headers=headers)
    other = await login(client, 202, account_sessions)
    assert (await client.get("/favourites", headers=other)).json()["favourites"] == []


SKIP = "/favourites/shelf-skips"


async def test_shelves_read_lists_answers_skips_and_dose(client, headers):
    await client.put(f"{TOP}/1", headers=headers)
    await client.put("/favourites/declared/story/2", headers=headers)
    await client.put(f"{SKIP}/comfort", headers=headers)
    body = (await client.get("/favourites/shelves", headers=headers)).json()
    assert body["answered"] == [{"prompt_key": "story", "app_id": 2, "name": "Game 2"}]
    assert body["skipped"] == ["comfort"]
    assert [d["prompt_key"] for d in body["dose"]] == [
        "made_me_a_gamer",
        "first_time_again",
        "world",
    ]
    first = body["dose"][0]["suggestions"]
    # The top-five game is offered on an open shelf; the shelf game is not offered again.
    assert [s["app_id"] for s in first] == [1]
    assert set(first[0]) == {
        "app_id",
        "name",
        "cover_url",
        "hours_total",
        "basis",
        "nominated",
    }
    assert first[0]["name"] == "Game 1" and first[0]["nominated"] is False


async def test_shelf_skip_roundtrip_never_bumps_revision(client, headers, db_factory):
    from sqlalchemy import select

    from hyperion.models.data_version import UserDataVersion

    async def revision() -> int:
        async with db_factory() as db:
            return (
                await db.scalar(
                    select(UserDataVersion.state_revision).where(UserDataVersion.steam_id == 101)
                )
                or 0
            )

    assert (await client.put(f"{SKIP}/story", headers=headers)).json()["changed"] is True
    assert (await client.put(f"{SKIP}/story", headers=headers)).json()["changed"] is False
    shelves = (await client.get("/favourites/shelves", headers=headers)).json()
    assert shelves["skipped"] == ["story"]
    assert "story" not in [d["prompt_key"] for d in shelves["dose"]]
    assert (await client.delete(f"{SKIP}/story", headers=headers)).json()["changed"] is True
    assert (await client.delete(f"{SKIP}/story", headers=headers)).json()["changed"] is False
    assert await revision() == 0
    await client.put("/favourites/declared/story/2", headers=headers)
    assert await revision() == 1


async def test_answering_a_skipped_shelf_over_http_clears_the_skip(client, headers):
    await client.put(f"{SKIP}/story", headers=headers)
    await client.put("/favourites/declared/story/3", headers=headers)
    body = (await client.get("/favourites/shelves", headers=headers)).json()
    assert body["skipped"] == [] and [a["app_id"] for a in body["answered"]] == [3]


@pytest.mark.parametrize("key", ["top_five", "not_a_shelf"])
async def test_top_five_key_rejected_for_skip(client, headers, key):
    for method in ("PUT", "DELETE"):
        response = await client.request(method, f"{SKIP}/{key}", headers=headers)
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "unknown_prompt_key"
    assert (await client.get("/favourites/shelves", headers=headers)).json()["skipped"] == []


async def test_shelf_routes_require_context_and_csrf(client, headers, account_sessions):
    # A write with no token or a bad one is a 403 csrf_failed, and changes nothing.
    no_token = {"X-Account-Incarnation": headers["X-Account-Incarnation"]}
    for token in (None, "bad"):
        sent = {**no_token, **({"X-CSRF-Token": token} if token else {})}
        for method in ("PUT", "DELETE"):
            response = await client.request(method, f"{SKIP}/story", headers=sent)
            assert response.status_code == 403
            assert response.json()["detail"]["code"] == "csrf_failed"
    # A stale incarnation is a 409 on the read and on both writes.
    stale = {**headers, "X-Account-Incarnation": str(account_sessions[202])}
    for method, path in (
        ("GET", "/favourites/shelves"),
        ("PUT", f"{SKIP}/story"),
        ("DELETE", f"{SKIP}/story"),
    ):
        response = await client.request(method, path, headers=stale)
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "account_context_changed"
    assert (await client.get("/favourites/shelves", headers=headers)).json()["skipped"] == []
    # Without a session the read is a 401; with one but no header, a 400.
    client.cookies.clear()
    assert (await client.get("/favourites/shelves")).status_code == 401
    await login(client, 101, account_sessions)  # cookie only; the headers are dropped
    missing = await client.get("/favourites/shelves")
    assert missing.status_code == 400
    assert missing.json()["detail"]["code"] == "account_context_required"


DUEL = "/favourites/duels"


async def test_duels_read_lists_pairs_with_names_and_nothing_else(client, headers):
    assert (await client.get(DUEL, headers=headers)).json() == {"pairs": [], "nominations": []}
    for app_id in (1, 2, 3):
        await client.put(f"{TOP}/{app_id}", headers=headers)
    body = (await client.get(DUEL, headers=headers)).json()
    assert set(body) == {"pairs", "nominations"} and body["nominations"] == []
    assert {(p["low"], p["high"]) for p in body["pairs"]} == {(1, 2), (1, 3), (2, 3)}
    assert set(body["pairs"][0]) == {"low", "high", "low_name", "high_name"}
    names = {(p["low"], p["low_name"]) for p in body["pairs"]} | {
        (p["high"], p["high_name"]) for p in body["pairs"]
    }
    assert names == {(1, "Game 1"), (2, "Game 2"), (3, "Game 3")}


async def test_duel_put_answers_replaces_and_reorders_the_list(client, headers):
    for app_id in (1, 2):
        await client.put(f"{TOP}/{app_id}", headers=headers)
    first = await client.put(f"{DUEL}/1/2", headers=headers, json={"choice": "high"})
    assert first.status_code == 200
    assert first.json() == {"changed": True, "consequence": None}
    assert [
        f["app_id"] for f in (await client.get("/favourites", headers=headers)).json()["favourites"]
    ] == [2, 1]
    # The pair is answered, so it is not offered again; the same answer again changes nothing.
    assert (await client.get(DUEL, headers=headers)).json()["pairs"] == []
    again = await client.put(f"{DUEL}/1/2", headers=headers, json={"choice": "high"})
    assert again.json()["changed"] is False
    # A later answer replaces the earlier one.
    replaced = await client.put(f"{DUEL}/1/2", headers=headers, json={"choice": "low"})
    assert replaced.json()["changed"] is True
    assert [
        f["app_id"] for f in (await client.get("/favourites", headers=headers)).json()["favourites"]
    ] == [1, 2]


async def test_duel_put_validates_order_and_choice(client, headers):
    for app_id in (1, 2):
        await client.put(f"{TOP}/{app_id}", headers=headers)
    # The pair is written lower id first, always.
    for path in (f"{DUEL}/2/1", f"{DUEL}/2/2"):
        response = await client.put(path, headers=headers, json={"choice": "low"})
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "duel_order"
    # An unknown choice, a missing body and extra fields are all 422.
    for body in ({"choice": "both"}, {"choice": ""}, {}, {"choice": "low", "winner": 1}, None):
        response = await client.put(f"{DUEL}/1/2", headers=headers, json=body)
        assert response.status_code == 422, body
    # An unknown or withdrawn game is a 404, and nothing is stored.
    for path in (f"{DUEL}/1/999", f"{DUEL}/1/90"):
        response = await client.put(path, headers=headers, json={"choice": "low"})
        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "unknown_catalog_game"
    assert (await client.get(DUEL, headers=headers)).json()["pairs"] != []


async def test_duel_never_bumps_revision(client, headers, db_factory):
    from sqlalchemy import select

    from hyperion.models.data_version import UserDataVersion

    async def revision() -> int:
        async with db_factory() as db:
            return (
                await db.scalar(
                    select(UserDataVersion.state_revision).where(UserDataVersion.steam_id == 101)
                )
                or 0
            )

    for app_id in (1, 2):
        await client.put(f"{TOP}/{app_id}", headers=headers)
    before = await revision()
    for path, choice in (
        (f"{DUEL}/1/2", "low"),
        (f"{DUEL}/1/2", "neither"),
        (f"{DUEL}/1/3", "high"),
    ):
        answered = await client.put(path, headers=headers, json={"choice": choice})
        assert answered.status_code == 200
    assert await revision() == before == 2


async def test_duel_routes_require_context_and_csrf(client, headers, account_sessions):
    for app_id in (1, 2):
        await client.put(f"{TOP}/{app_id}", headers=headers)
    no_token = {"X-Account-Incarnation": headers["X-Account-Incarnation"]}
    for token in (None, "bad"):
        sent = {**no_token, **({"X-CSRF-Token": token} if token else {})}
        response = await client.put(f"{DUEL}/1/2", headers=sent, json={"choice": "low"})
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "csrf_failed"
    stale = {**headers, "X-Account-Incarnation": str(account_sessions[202])}
    for method in ("GET", "PUT"):
        kwargs = {"json": {"choice": "low"}} if method == "PUT" else {}
        path = DUEL if method == "GET" else f"{DUEL}/1/2"
        response = await client.request(method, path, headers=stale, **kwargs)
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "account_context_changed"
    # Every rejected write above stored nothing: the pair is still unanswered.
    pairs = (await client.get(DUEL, headers=headers)).json()["pairs"]
    assert [(p["low"], p["high"]) for p in pairs] == [(1, 2)]
    client.cookies.clear()
    assert (await client.get(DUEL)).status_code == 401
    assert (await client.put(f"{DUEL}/1/2", json={"choice": "low"})).status_code == 401
    await login(client, 101, account_sessions)  # cookie only; the headers are dropped
    missing = await client.get(DUEL)
    assert missing.status_code == 400
    assert missing.json()["detail"]["code"] == "account_context_required"


# The page reads again only the lists an answer can have changed (frontend/src/lib/
# favourites-reads.ts), so the lists it leaves alone have to stay as they were.
async def test_an_answer_leaves_the_lists_the_page_does_not_read_again_unchanged(
    client, headers, monkeypatch
):
    refs = tuple(
        EvidenceRef(
            evidence_id=f"game_trajectory:{n}",
            kind="game_trajectory",
            source="steam",
            app_ids=(n,),
            observed_at=datetime(2026, 11, 1, tzinfo=UTC),
            sample_size=1,
            coverage=None,
            strength="limited",
            detail={"app_id": n, "name": f"Game {n}", "hours_total": float(100 - n)},
        )
        for n in range(1, 8)
    )

    async def fake(session, steam_id, as_of, *, expected_auth_generation):
        return refs

    monkeypatch.setattr(service, "get_latest_profile_evidence", fake)
    for app_id in (1, 2, 3):
        await client.put(f"{TOP}/{app_id}", headers=headers)
    paths = {
        "favourites": "/favourites",
        "guesses": "/favourites/guesses",
        "shelves": "/favourites/shelves",
        "duels": DUEL,
    }

    async def read() -> dict:
        return {
            name: (await client.get(path, headers=headers)).json() for name, path in paths.items()
        }

    def unchanged(before: dict, after: dict) -> set[str]:
        return {name for name in paths if before[name] == after[name]}

    start = await read()
    assert start["guesses"]["guesses"] and start["duels"]["pairs"]

    # A pass changes the guesses, the shelves' chips and the pairs; the list stays as it was.
    await client.put("/favourites/passes/4", headers=headers)
    after_pass = await read()
    assert unchanged(start, after_pass) >= {"favourites"}
    assert after_pass["guesses"] != start["guesses"]

    # A shelf skip changes only the shelves.
    await client.put(f"{SKIP}/comfort", headers=headers)
    after_skip = await read()
    assert unchanged(after_pass, after_skip) == {"favourites", "guesses", "duels"}
    assert after_skip["shelves"] != after_pass["shelves"]

    # A shelf answer never touches the guesses, even for a game that is one of them.
    assert 5 in [g["app_id"] for g in after_skip["guesses"]["guesses"]]
    await client.put("/favourites/declared/story/5", headers=headers)
    after_shelf = await read()
    assert unchanged(after_skip, after_shelf) >= {"guesses"}
    assert after_shelf["favourites"] != after_skip["favourites"]

    # A pair answer changes the list's order and the pairs, never the guesses.
    await client.put(f"{DUEL}/1/2", headers=headers, json={"choice": "high"})
    after_pair = await read()
    assert unchanged(after_shelf, after_pair) >= {"guesses"}
    assert after_pair["favourites"] != after_shelf["favourites"]
    assert after_pair["duels"] != after_shelf["duels"]
