"""Authenticated read-only identity resolver and live run-envelope identity metadata."""

import hashlib
import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select

from hyperion.auth.session import create_session
from hyperion.catalog.identities import (
    assign_catalog_identities,
    format_game_id,
    format_release_id,
    identities_for_app_ids,
)
from hyperion.catalog.identity_contracts import CatalogIdentityOut
from hyperion.catalog.playstation import native_catalog_key
from hyperion.main import create_app
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_identity import (
    CatalogGameIdentity,
    HyperionGame,
    HyperionProviderRef,
    HyperionRelease,
)
from hyperion.models.recommendation_run import RecommendationRun
from hyperion.private_api_contract import RunEnvelope
from hyperion.security.csrf import mint_token

BLOODBORNE = "playstation:bloodborne"
FIXTURE = Path(__file__).resolve().parents[3] / "docs/contracts/fixtures/private-api-v1.json"


@pytest.fixture
async def identity_client(account_sessions, fake_redis, db_factory):
    async with db_factory.begin() as db:
        db.add_all(
            [
                CatalogGame(app_id=730, name="Synthetic choice", positive=90, negative=10),
                CatalogGame(
                    app_id=native_catalog_key(BLOODBORNE),
                    name="Bloodborne",
                    catalog_id=BLOODBORNE,
                    playstation_catalog_id=BLOODBORNE,
                    platforms=["PS4"],
                ),
            ]
        )
        await db.flush()
        await assign_catalog_identities(db)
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


async def identity_counts(factory):
    async with factory() as session:
        return [
            await session.scalar(select(func.count()).select_from(model))
            for model in (HyperionGame, CatalogGameIdentity, HyperionRelease, HyperionProviderRef)
        ]


async def known(factory):
    async with factory() as session:
        return await identities_for_app_ids(session, [730, native_catalog_key(BLOODBORNE)])


async def test_resolver_requires_a_session_and_the_account_context(
    identity_client, account_sessions, db_factory
):
    path = f"/catalog/games/{(await known(db_factory))[730].hyperion_game_id}"
    assert (await identity_client.get(path)).status_code == 401
    await headers(identity_client, account_sessions)
    missing = await identity_client.get(path)
    assert missing.status_code == 400
    assert missing.json()["detail"]["code"] == "account_context_required"


async def test_resolver_returns_releases_references_and_legacy_keys_read_only(
    identity_client, account_sessions, db_factory
):
    h = await headers(identity_client, account_sessions)
    found = await known(db_factory)
    before = await identity_counts(db_factory)
    response = await identity_client.get(f"/catalog/games/{found[730].hyperion_game_id}", headers=h)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    steam = CatalogIdentityOut.model_validate(response.json())
    assert steam == found[730] and steam.legacy_app_ids == [730]
    assert [ref.model_dump() for r in steam.releases for ref in r.provider_references] == [
        {"provider": "steam", "namespace": "app_id", "external_id": "730"}
    ]
    native = await identity_client.get(
        f"/catalog/games/{found[native_catalog_key(BLOODBORNE)].hyperion_game_id}", headers=h
    )
    references = [ref for r in native.json()["releases"] for ref in r["provider_references"]]
    # The internal alias is typed as Hyperion's own key, never a Steam or Sony ID.
    assert references == [
        {
            "provider": "playstation",
            "namespace": "hyperion_catalog_alias",
            "external_id": BLOODBORNE,
        }
    ]
    assert native.json()["legacy_app_ids"] == [native_catalog_key(BLOODBORNE)]
    path = f"/catalog/games/{found[730].hyperion_game_id}"
    assert (await identity_client.post(path, headers=h)).status_code == 405
    assert await identity_counts(db_factory) == before


async def test_resolver_rejects_malformed_and_unknown_identifiers(
    identity_client, account_sessions, db_factory
):
    h = await headers(identity_client, account_sessions)
    value = uuid4()
    release = (await known(db_factory))[730].releases[0].hyperion_release_id
    for bad in (
        "hyp_g_not-a-uuid",
        release,
        "hyp_s_" + str(value),
        "hyp_g_" + str(value).upper(),
        "hyp_g_" + value.hex,
        "730",
        "steam:730",
    ):
        response = await identity_client.get(f"/catalog/games/{bad}", headers=h)
        assert response.status_code == 400, bad
        assert response.json()["detail"]["code"] == "invalid_hyperion_game_id"
        assert bad not in response.text
    unknown = await identity_client.get(f"/catalog/games/{format_game_id(value)}", headers=h)
    assert unknown.status_code == 404
    assert unknown.json()["detail"]["code"] == "unknown_hyperion_game"


async def test_run_envelope_adds_live_identities_without_touching_saved_content(
    identity_client, account_sessions, db_factory
):
    h = await headers(identity_client, account_sessions)
    body = {
        "request_id": str(uuid4()),
        "mode": "playstyle",
        "scope": "either",
        "force_refresh": True,
    }
    created = await identity_client.post("/recommend/runs", json=body, headers=h)
    assert created.status_code == 201, created.text
    envelope = created.json()
    items = {item["app_id"] for item in envelope["run"]["items"]}
    assert items
    async with db_factory() as session:
        expected = await identities_for_app_ids(session, items)
        row = await session.scalar(select(RecommendationRun))
        saved = json.dumps(row.content, sort_keys=True)
    assert expected and envelope["catalog_identities"] == {
        str(app): identity.model_dump(mode="json") for app, identity in expected.items()
    }
    # Identities are live metadata beside the issued run, never inside it.
    assert "hyp_g_" not in saved and "catalog_identities" not in saved
    current = await identity_client.get("/recommend/runs/current", headers=h)
    assert current.json()["catalog_identities"] == envelope["catalog_identities"]
    assert current.json()["run"] == envelope["run"]
    async with db_factory() as session:
        row = await session.scalar(select(RecommendationRun))
        assert json.dumps(row.content, sort_keys=True) == saved
        assert hashlib.sha256(saved.encode()).hexdigest()


def test_legacy_envelopes_remain_valid_and_identity_keys_are_validated():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    legacy = {k: v for k, v in fixture["run"].items() if k != "catalog_identities"}
    assert RunEnvelope.model_validate(legacy).catalog_identities == {}
    identity = {
        "hyperion_game_id": format_game_id(UUID(int=1)),
        "releases": [
            {
                "hyperion_release_id": format_release_id(UUID(int=2)),
                "name": "Synthetic Example",
                "platforms": ["PC"],
                "provider_references": [
                    {"provider": "steam", "namespace": "app_id", "external_id": "10"}
                ],
            }
        ],
        "legacy_app_ids": [10],
    }
    assert RunEnvelope.model_validate({**legacy, "catalog_identities": {"10": identity}})
    for bad_key in ("abc", "0", "010", "1.5"):
        with pytest.raises(ValidationError):
            RunEnvelope.model_validate({**legacy, "catalog_identities": {bad_key: identity}})
    for bad_reference in (
        {"provider": "steam", "namespace": "hyperion_catalog_alias", "external_id": BLOODBORNE},
        {"provider": "playstation", "namespace": "product_id", "external_id": BLOODBORNE},
        {"provider": "playstation", "namespace": "app_id", "external_id": "10"},
        {"provider": "steam", "namespace": "app_id", "external_id": "-10"},
    ):
        release = {**identity["releases"][0], "provider_references": [bad_reference]}
        with pytest.raises(ValidationError):
            CatalogIdentityOut.model_validate({**identity, "releases": [release]})
