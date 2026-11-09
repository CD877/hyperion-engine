"""Cross-platform identities preserve old public hashes and independent platform context."""

import hashlib
import json
from dataclasses import asdict, replace
from uuid import UUID

import pytest
from pydantic import TypeAdapter

from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.private_api_contract import RunCreate
from hyperion.recommendation_runs.repository import payload_hash
from hyperion.recommender.contracts import GenerationKey, RunContext


def legacy_feature():
    return CatalogFeatureData(10, "Steam example", (("RPG", 1),), (), 0, None, None)


def test_native_identity_requires_explicit_namespace_and_positive_keys_stay_steam():
    native = replace(
        legacy_feature(), app_id=-10, catalog_id="playstation:bloodborne", platforms=("PS4",)
    )
    assert native.to_payload()["catalog_id"] == "playstation:bloodborne"
    for changes in (
        {"app_id": 0},
        {"app_id": -10},
        {"app_id": -10, "catalog_id": "steam:10"},
        {"catalog_id": "steam:11"},
    ):
        with pytest.raises(ValueError):
            replace(legacy_feature(), **changes)


def test_old_feature_payload_and_hash_stay_byte_identical():
    old = legacy_feature()
    assert "catalog_id" not in old.to_payload()
    original = {
        "app_id": 10,
        "schema_version": "catalog-feature-v1",
        "name": "Steam example",
        "tags": {"RPG": 1},
        "facets": [],
        "reviews": 0,
        "positive_ratio": None,
        "hltb_main_hours": None,
        "embedding": None,
        "canonical_input_hash": None,
        "embedding_input_hash": None,
        "embedding_encoder_version": None,
        "encoder_input": None,
    }
    expected = hashlib.sha256(
        json.dumps(original, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()
    assert old.feature_hash == expected
    assert (
        TypeAdapter(CatalogFeatureData)
        .validate_python({**original, "tags": (("RPG", 1),)})
        .feature_hash
        == expected
    )


def test_default_platform_preserves_old_generation_and_http_request_hashes():
    key = GenerationKey(
        UUID(int=1),
        "p",
        "c",
        "b",
        "policy",
        0,
        0,
        "",
        "2026-10-19",
        "similar",
        "either",
        RunContext(),
    )
    old = asdict(key)
    old["context"].pop("platform", None)
    assert (
        key.normalized_key
        == hashlib.sha256(
            json.dumps(old, sort_keys=True, separators=(",", ":"), default=str).encode()
        ).hexdigest()
    )
    request = RunCreate(request_id=UUID(int=2), mode="similar")
    old_request = request.model_dump(mode="json", exclude={"request_id"})
    old_request["context"].pop("platform", None)
    assert (
        payload_hash(request)
        == hashlib.sha256(
            json.dumps(old_request, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )
    assert (
        replace(key, context=RunContext(platform="playstation")).normalized_key
        != key.normalized_key
    )


async def test_sql_native_metadata_roundtrip_and_all_platform_budget(db_session):
    from hyperion.catalog.store import (
        catalog_feature_from_game,
        ensure_public_features,
        load_public_features,
    )
    from hyperion.recommender.channels import RetrievalQuery
    from hyperion.recommender.retrieval import SQLCandidateRepository
    from tests.recommender.test_channels import inputs, request
    from tests.recommender.test_channels_sql import game

    native = game(-100, {"RPG": 1}, "Bloodborne", reviews=0)
    native.catalog_id = "playstation:bloodborne"
    native.platforms = ["PS4"]
    native.store_links = [
        {"provider": "playstation", "url": "https://www.playstation.com/en-us/games/bloodborne/"}
    ]
    db_session.add_all([native, *[game(i, {"RPG": 1}, reviews=10000) for i in range(1, 351)]])
    await db_session.flush()
    data = inputs(membership=frozenset())
    query = RetrievalQuery("interest", "attributes", 20, tags=("RPG",))
    repo = SQLCandidateRepository(db_session, data, request(scope="discovery"), None)
    rows = await repo.fetch(query)
    assert -100 in {row.app_id for row in rows}
    ps = SQLCandidateRepository(
        db_session,
        data,
        request(scope="discovery", context=RunContext(platform="playstation")),
        None,
    )
    assert [row.app_id for row in await ps.fetch(query)] == [-100]
    pc = SQLCandidateRepository(
        db_session, data, request(scope="discovery", context=RunContext(platform="pc")), None
    )
    assert -100 not in {row.app_id for row in await pc.fetch(query)}
    feature = catalog_feature_from_game(native)
    await ensure_public_features(db_session, (feature,))
    assert (await load_public_features(db_session, (feature.feature_hash,)))[
        feature.feature_hash
    ] == feature


@pytest.mark.parametrize(
    "platform,expected", [("all", {-10, 20}), ("playstation", {-10}), ("pc", {20})]
)
async def test_console_candidates_use_steam_history_without_steam_reviews(platform, expected):
    from hyperion.recommender.run_adapter import generate_ranked_run_from_repository
    from tests.recommender.test_channels import Repository, feature, inputs, request, source

    steam_source = feature(1, ("Action RPG",))
    native = replace(
        feature(10, ("Action RPG",)),
        app_id=-10,
        catalog_id="playstation:bloodborne",
        platforms=("PS4",),
        reviews=0,
        positive_ratio=None,
    )
    repo = Repository((native, feature(20, ("Action RPG",))), (steam_source,))
    result = await generate_ranked_run_from_repository(
        repo,
        101,
        request(scope="discovery", mode="playstyle", context=RunContext(platform=platform)),
        inputs((source(steam_source),), membership=frozenset({1})),
        expected_encoder_version=None,
    )
    assert {item.app_id for item in result.items} == expected
    assert all(item.explanation["source_count"] == 1 for item in result.items)


async def test_publication_idempotent_exact_merge_and_original_remake_separation(
    db_session, monkeypatch
):
    from sqlalchemy import select

    from hyperion.catalog import encoder
    from hyperion.catalog.playstation import native_catalog_key, publish_playstation_catalog
    from hyperion.catalog.playstation_registry import PlaystationCatalogEntry
    from hyperion.data_versions import get_catalog_version
    from hyperion.models.catalog_feature import CatalogFeature
    from hyperion.models.catalog_game import CatalogGame
    from tests.recommender.test_channels import V1
    from tests.recommender.test_channels_sql import game

    class Encoder:
        def encode(self, texts, **kwargs):
            assert all("Bloodborne" in text or "Until Dawn" in text for text in texts)
            return [V1 for _ in texts]

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "verified-test")
    monkeypatch.setattr(encoder, "load_encoder", lambda: Encoder())
    db_session.add_all(
        [game(1, {"Horror": 2}, "Until Dawn"), game(2, {"Horror": 3}, "Until Dawn Remake")]
    )
    await db_session.flush()
    entries = (
        PlaystationCatalogEntry(
            "playstation:bloodborne",
            "Bloodborne",
            ("PS4",),
            ("RPG",),
            ("https://www.playstation.com/en-us/games/bloodborne/",),
        ),
        PlaystationCatalogEntry(
            "playstation:until-dawn-2015",
            "Until Dawn",
            ("PS4",),
            ("Horror",),
            ("https://www.playstation.com/en-us/games/until-dawn/",),
        ),
        PlaystationCatalogEntry(
            "playstation:until-dawn-remake",
            "Until Dawn Remake",
            ("PS5",),
            ("Horror",),
            ("https://www.playstation.com/en-us/games/until-dawn/",),
            steam_names=("Until Dawn Remake",),
        ),
    )
    assert await publish_playstation_catalog(db_session, entries=entries) == 3
    version = await get_catalog_version(db_session)
    first = {g.app_id: g for g in await db_session.scalars(select(CatalogGame))}
    assert len(first) == 4
    assert first[2].platforms == ["PC", "PS5"]
    assert first[2].tags == {"Horror": 3}
    native = first[native_catalog_key("playstation:bloodborne")]
    assert native.positive == native.negative == native.owners_min == 0
    assert native.embedding_encoder_version == "verified-test"
    assert await publish_playstation_catalog(db_session, entries=entries) == 0
    assert await get_catalog_version(db_session) == version
    assert len((await db_session.scalars(select(CatalogFeature))).all()) == 3
    with pytest.raises(ValueError, match="duplicate"):
        await publish_playstation_catalog(db_session, entries=(entries[0], entries[0]))


def test_original_and_trophy_history_promotes_once_with_platform_guards():
    from hyperion.profile.connected import project_history
    from tests.profile.test_connected import row

    catalog = [(-10, "Until Dawn"), (10, "Until Dawn"), (-20, "Bloodborne"), (-30, "Demon's Souls")]
    ids = {
        "playstation:until-dawn-2015": -10,
        "playstation:bloodborne": -20,
        "playstation:demons-souls-2020": -30,
    }
    result = project_history(
        [
            row("ps4", "Until Dawn", category="ps4_game"),
            row(
                "trophy-title:bb",
                "Bloodborne",
                category="psn_trophy_game",
                trophyTitlePlatform="PS4",
                playtime_seconds=None,
            ),
            row(
                "trophy-title:old",
                "Demon's Souls",
                category="psn_trophy_game",
                trophyTitlePlatform="PS3",
                playtime_seconds=None,
            ),
        ],
        catalog,
        playstation_ids=ids,
    )
    assert result.app_ids == {-10, -20}
    assert result.matched_records <= result.game_records
    assert result.trophy_only_games == 2
    assert len(result.native_games) == 1
    assert result.native_games[0].name == "Demon's Souls"
    assert sum(len(g.source_keys) for g in result.games) == 2
    assert result.games[1].playtime_minutes == 10 or result.games[0].playtime_minutes == 10


async def test_native_keys_rejected_before_steam_provider_calls():
    from hyperion.catalog.schemas import SteamSpyApp
    from hyperion.catalog.tag_details import _fetch_tags

    with pytest.raises(ValueError):
        SteamSpyApp(-10, "Native", 0, 0, 0, 0)
    with pytest.raises(ValueError):
        await _fetch_tags(None, -10)


async def test_full_reviewed_registry_publication_and_late_steam_conflict_preserve_keys(
    db_session, monkeypatch
):
    from sqlalchemy import select

    from hyperion.catalog import encoder
    from hyperion.catalog.playstation import publish_playstation_catalog
    from hyperion.catalog.playstation_registry import PLAYSTATION_CATALOG
    from hyperion.data_versions import get_catalog_version
    from hyperion.models.catalog_game import CatalogGame
    from tests.recommender.test_channels import V1

    class Encoder:
        def encode(self, texts, **kwargs):
            return [V1 for _ in texts]

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "verified-test")
    monkeypatch.setattr(encoder, "load_encoder", lambda: Encoder())
    assert await publish_playstation_catalog(db_session) == len(PLAYSTATION_CATALOG)
    old = {
        g.playstation_catalog_id: g.app_id for g in await db_session.scalars(select(CatalogGame))
    }
    assert len(old) == len(PLAYSTATION_CATALOG)
    version = await get_catalog_version(db_session)
    assert await publish_playstation_catalog(db_session) == 0
    entry = next(e for e in PLAYSTATION_CATALOG if e.steam_names)
    db_session.add(CatalogGame(app_id=999999, name=entry.steam_names[0]))
    await db_session.flush()
    with pytest.raises(ValueError, match="existing native identity conflicts"):
        await publish_playstation_catalog(db_session)
    assert await get_catalog_version(db_session) == version
    assert old == {
        g.playstation_catalog_id: g.app_id
        for g in await db_session.scalars(select(CatalogGame).where(CatalogGame.app_id < 0))
    }


@pytest.mark.parametrize("category", ["ps5_native_game", "pspc_game"])
def test_published_original_until_dawn_does_not_shadow_exact_remake_history(category):
    from hyperion.profile.connected import project_history
    from tests.profile.test_connected import row

    result = project_history(
        [row("remake", "Until Dawn", category=category)],
        [(-10, "Until Dawn"), (2172010, "Until Dawn")],
        playstation_ids={"playstation:until-dawn-2015": -10},
    )
    assert result.app_ids == {2172010}
    assert not result.native_games


def test_published_pc_telemetry_retains_same_release_membership_without_double_count():
    from hyperion.profile.connected import project_history
    from tests.profile.test_connected import row

    result = project_history(
        [
            row("pc", "Returnal", category="pspc_game"),
            row("console", "Returnal", category="ps5_native_game"),
        ],
        [(1649240, "Returnal")],
        playstation_ids={"playstation:returnal": 1649240},
    )
    assert result.app_ids == {1649240}
    assert result.matched_records == 2
    assert not result.native_games
    assert len(result.games) == 1
    assert result.games[0].playtime_minutes == 10


async def test_registry_entry_named_like_a_published_igdb_native_row_fails_for_review(
    db_session, monkeypatch
):
    from hyperion.catalog import encoder
    from hyperion.catalog.playstation import publish_playstation_catalog
    from hyperion.catalog.playstation_registry import PlaystationCatalogEntry
    from hyperion.models.catalog_game import CatalogGame
    from tests.recommender.test_channels import V1

    class Encoder:
        def encode(self, texts, **kwargs):
            return [V1 for _ in texts]

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "verified-test")
    monkeypatch.setattr(encoder, "load_encoder", lambda: Encoder())
    held = CatalogGame(
        app_id=-77,
        name="Alpha Game",
        tags={"RPG": 1},
        platforms=["PS4"],
        catalog_id="playstation:igdb-77",
        playstation_catalog_id="playstation:igdb-77",
        metadata_status="ready",
    )
    db_session.add(held)
    await db_session.flush()
    entry = PlaystationCatalogEntry(
        "playstation:alpha-game",
        "Alpha Game",
        ("PS4",),
        ("RPG",),
        ("https://www.playstation.com/en-us/games/alpha/",),
        aliases=("Alpha",),
    )
    message = "held by an IGDB-native row; run playstation-catalog first"
    with pytest.raises(ValueError, match=message):
        await publish_playstation_catalog(db_session, entries=(entry,))
    # An alias or a Steam name equal to the held name is held too.
    alias_only = PlaystationCatalogEntry(
        "playstation:other-game",
        "Other Game",
        ("PS4",),
        ("RPG",),
        ("https://www.playstation.com/en-us/games/other/",),
        aliases=("ALPHA GAME",),
    )
    with pytest.raises(ValueError, match=message):
        await publish_playstation_catalog(db_session, entries=(alias_only,))
    # Withdrawn, the row no longer holds the name: the registry entry publishes.
    held.metadata_status = "withdrawn"
    held.platforms = []
    await db_session.flush()
    assert await publish_playstation_catalog(db_session, entries=(entry,)) == 1
