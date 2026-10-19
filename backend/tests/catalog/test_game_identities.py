"""Hyperion-owned identities: permanent, idempotent and conservative over legacy keys."""

import asyncio
import importlib.util
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text, update

from hyperion.catalog import identities
from hyperion.catalog.identities import (
    IdentityConflict,
    assign_catalog_identities,
    format_game_id,
    format_release_id,
    identities_for_app_ids,
    parse_game_id,
    parse_release_id,
    planned_releases,
    resolve_catalog_identity,
)
from hyperion.catalog.playstation import native_catalog_key
from hyperion.catalog.playstation_registry import PlaystationCatalogEntry
from hyperion.catalog.schemas import SteamSpyApp
from hyperion.catalog.store import publish_catalog_changes, upsert_catalog_batch
from hyperion.data_versions import get_catalog_version
from hyperion.ingestion.parsers import OwnedGameRow
from hyperion.ingestion.store import reconcile_library
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_identity import (
    CatalogGameIdentity,
    HyperionGame,
    HyperionProviderRef,
    HyperionRelease,
)

SEKIRO = "playstation:sekiro-shadows-die-twice"
UNTIL_DAWN = "playstation:until-dawn-2015"
STRIVE = "playstation:guilty-gear-strive"
UNTIL_DAWN_PRODUCT = "UP9000-CUSA00359_00-UNTILDAWN0000001"
NOW = datetime(2026, 10, 19, tzinfo=UTC)


def refs(release):
    return set(release.references)


def test_ids_are_prefixed_canonical_uuids_and_parse_strictly():
    value = UUID("12345678-1234-4123-8123-123456789abc")
    assert format_game_id(value) == "hyp_g_12345678-1234-4123-8123-123456789abc"
    assert format_release_id(value) == "hyp_r_12345678-1234-4123-8123-123456789abc"
    assert parse_game_id(format_game_id(value)) == value
    assert parse_release_id(format_release_id(value)) == value
    for bad in (
        "",
        "hyp_g_",
        format_release_id(value),
        "hyp_s_" + str(value),
        "hyp_g_" + str(value).upper(),
        "HYP_G_" + str(value),
        "hyp_g_" + value.hex,
        "hyp_g_" + str(value) + "0",
        " hyp_g_" + str(value),
        "hyp_g_" + str(value) + "\n",
    ):
        with pytest.raises(ValueError):
            parse_game_id(bad)
    with pytest.raises(ValueError):
        parse_release_id(format_game_id(value))


def test_merged_steam_and_playstation_editions_plan_separate_named_releases():
    pc, ps4 = planned_releases(
        814380, "Sekiro: Shadows Die Twice - GOTY Edition", SEKIRO, ["PC", "PS4"]
    )
    assert (pc.platform, pc.name) == ("PC", "Sekiro: Shadows Die Twice - GOTY Edition")
    assert refs(pc) == {("steam", "app_id", "814380")}
    # The reviewed PlayStation edition keeps its own (base) name, never the GOTY label.
    assert (ps4.platform, ps4.name) == ("PS4", "Sekiro: Shadows Die Twice")
    assert refs(ps4) == {("playstation", "hyperion_catalog_alias", SEKIRO)}


def test_native_release_never_gets_steam_reference_and_keeps_reviewed_sony_product():
    (ps4,) = planned_releases(native_catalog_key(UNTIL_DAWN), "Until Dawn", UNTIL_DAWN, ["PS4"])
    assert ps4.platform == "PS4"
    assert refs(ps4) == {
        ("playstation", "hyperion_catalog_alias", UNTIL_DAWN),
        ("playstation", "product_id", UNTIL_DAWN_PRODUCT),
    }


def test_ps4_and_ps5_releases_are_distinct_and_products_bind_by_title_platform():
    pc, ps4, ps5 = planned_releases(1384160, "GUILTY GEAR -STRIVE-", STRIVE, ["PC", "PS4", "PS5"])
    assert [r.platform for r in (pc, ps4, ps5)] == ["PC", "PS4", "PS5"]
    assert ("playstation", "product_id", "UP0036-PPSA02181_00-GGSTPS5US0000100") in refs(ps5)
    assert not any(namespace == "product_id" for _, namespace, _ in refs(ps4))


def test_plain_steam_rows_plan_one_pc_release_and_blank_names_get_a_label():
    (pc,) = planned_releases(2172010, "Until Dawn", None, [])
    assert refs(pc) == {("steam", "app_id", "2172010")}
    (blank,) = planned_releases(42, "  ", None, [])
    assert blank.name == "Steam app 42"


def legacy_rows():
    return [
        CatalogGame(app_id=2172010, name="Until Dawn"),
        CatalogGame(
            app_id=native_catalog_key(UNTIL_DAWN),
            name="Until Dawn",
            catalog_id=UNTIL_DAWN,
            playstation_catalog_id=UNTIL_DAWN,
            platforms=["PS4"],
            store_links=[{"provider": "playstation", "url": "https://example.invalid/"}],
        ),
        CatalogGame(
            app_id=814380,
            name="Sekiro: Shadows Die Twice - GOTY Edition",
            catalog_id="steam:814380",
            playstation_catalog_id=SEKIRO,
            platforms=["PC", "PS4"],
        ),
    ]


async def snapshot(session):
    mappings = dict(
        (await session.execute(select(CatalogGameIdentity.app_id, CatalogGameIdentity.game_id)))
        .tuples()
        .all()
    )
    releases = {
        (r.catalog_app_id, r.platform): (r.id, r.game_id, r.name)
        for r in await session.scalars(select(HyperionRelease))
    }
    references = set(
        (
            await session.execute(
                select(
                    HyperionProviderRef.release_id,
                    HyperionProviderRef.provider,
                    HyperionProviderRef.namespace,
                    HyperionProviderRef.external_id,
                )
            )
        )
        .tuples()
        .all()
    )
    return mappings, releases, references


async def test_backfill_covers_every_row_once_and_reruns_without_rotation(db_session):
    db_session.add_all(legacy_rows())
    await db_session.flush()
    first = await assign_catalog_identities(db_session)
    assert (first.catalog_rows, first.games_created, first.releases_created) == (3, 3, 4)
    assert first.references_created == 5
    mappings, releases, references = await snapshot(db_session)
    assert set(mappings) == {2172010, native_catalog_key(UNTIL_DAWN), 814380}
    # The PS4 original and the same-named remake never share a game.
    assert len(set(mappings.values())) == 3
    assert await db_session.scalar(select(func.count()).select_from(HyperionGame)) == 3
    again = await assign_catalog_identities(db_session)
    assert (
        again.games_created,
        again.releases_created,
        again.references_created,
        again.releases_renamed,
    ) == (0, 0, 0, 0)
    assert await snapshot(db_session) == (mappings, releases, references)


async def test_rename_and_republication_keep_every_identity(db_session):
    db_session.add_all(legacy_rows())
    await db_session.flush()
    await assign_catalog_identities(db_session)
    before = await snapshot(db_session)
    assert await publish_catalog_changes(db_session, 2172010, {"name": "Until Dawn (2024)"})
    result = await assign_catalog_identities(db_session, [2172010])
    assert (result.games_created, result.releases_renamed) == (0, 1)
    mappings, releases, references = await snapshot(db_session)
    assert mappings == before[0] and references == before[2]
    old_id, old_game, _ = before[1][(2172010, "PC")]
    assert releases[(2172010, "PC")] == (old_id, old_game, "Until Dawn (2024)")


async def test_concurrent_assignment_never_duplicates_or_rotates(db_factory):
    async with db_factory.begin() as session:
        session.add_all(legacy_rows())

    async def assign():
        async with db_factory.begin() as session:
            return await assign_catalog_identities(session)

    results = await asyncio.gather(*(assign() for _ in range(4)))
    assert sum(r.games_created for r in results) == 3
    assert sum(r.releases_created for r in results) == 4
    async with db_factory() as session:
        for model, expected in (
            (HyperionGame, 3),
            (CatalogGameIdentity, 3),
            (HyperionRelease, 4),
            (HyperionProviderRef, 5),
        ):
            assert await session.scalar(select(func.count()).select_from(model)) == expected


async def test_identity_assignment_is_not_a_catalog_ranking_change(db_session):
    db_session.add_all(legacy_rows())
    await db_session.flush()
    version = await get_catalog_version(db_session)
    await assign_catalog_identities(db_session)
    assert await get_catalog_version(db_session) == version


async def test_moved_alias_is_refused_before_any_write(db_session):
    db_session.add_all(legacy_rows())
    await db_session.flush()
    await assign_catalog_identities(db_session)
    before = await snapshot(db_session)
    await db_session.execute(
        update(CatalogGame)
        .where(CatalogGame.app_id == 814380)
        .values(playstation_catalog_id=None, platforms=["PC"])
    )
    await db_session.execute(
        update(CatalogGame)
        .where(CatalogGame.app_id == 2172010)
        .values(playstation_catalog_id=SEKIRO, platforms=["PC", "PS4"])
    )
    with pytest.raises(IdentityConflict, match="reference"):
        await assign_catalog_identities(db_session)
    assert await snapshot(db_session) == before


async def test_duplicate_reviewed_product_is_refused(db_session, monkeypatch):
    impostor = PlaystationCatalogEntry(
        "playstation:impostor",
        "Impostor",
        ("PS4",),
        ("Horror",),
        (f"https://store.playstation.com/en-us/product/{UNTIL_DAWN_PRODUCT}/",),
    )
    monkeypatch.setitem(identities.REGISTRY, impostor.catalog_id, impostor)
    db_session.add_all(legacy_rows())
    await db_session.flush()
    await assign_catalog_identities(db_session)
    before = await snapshot(db_session)
    db_session.add(
        CatalogGame(
            app_id=native_catalog_key(impostor.catalog_id),
            name="Impostor",
            catalog_id=impostor.catalog_id,
            playstation_catalog_id=impostor.catalog_id,
            platforms=["PS4"],
        )
    )
    await db_session.flush()
    # Both a full backfill and a targeted publication refuse the stolen product.
    for selection in (None, [native_catalog_key(impostor.catalog_id)]):
        with pytest.raises(IdentityConflict, match="reference"):
            await assign_catalog_identities(db_session, selection)
        assert await snapshot(db_session) == before


async def test_lookup_and_resolver_return_every_release_and_legacy_key(db_session):
    db_session.add_all(legacy_rows())
    await db_session.flush()
    await assign_catalog_identities(db_session)
    native = native_catalog_key(UNTIL_DAWN)
    found = await identities_for_app_ids(db_session, [814380, native, 999])
    assert set(found) == {814380, native}
    sekiro = found[814380]
    assert sekiro.legacy_app_ids == [814380]
    assert [(r.platforms, r.name) for r in sekiro.releases] == [
        (["PC"], "Sekiro: Shadows Die Twice - GOTY Edition"),
        (["PS4"], "Sekiro: Shadows Die Twice"),
    ]
    assert [ref.model_dump() for ref in sekiro.releases[0].provider_references] == [
        {"provider": "steam", "namespace": "app_id", "external_id": "814380"}
    ]
    original = found[native]
    assert all(
        ref.provider == "playstation"
        for release in original.releases
        for ref in release.provider_references
    )
    assert original.hyperion_game_id != sekiro.hyperion_game_id
    assert await resolve_catalog_identity(db_session, parse_game_id(sekiro.hyperion_game_id)) == (
        sekiro
    )
    assert await resolve_catalog_identity(db_session, uuid4()) is None


async def test_every_production_insert_path_assigns_identities(
    db_factory, account_generations, monkeypatch
):
    async with db_factory.begin() as session:
        await upsert_catalog_batch(session, [SteamSpyApp(700, "Seeded", 10, 2, 100, 30)])
        assert await session.get(CatalogGameIdentity, 700) is not None
    async with db_factory.begin() as session:
        await reconcile_library(
            session,
            101,
            [OwnedGameRow(101, 701, 120, 120, 0, 0, 0, None, "Admitted")],
            uuid4(),
            NOW,
            expected_auth_generation=account_generations[101],
        )
        assert await session.get(CatalogGameIdentity, 701) is not None

    from hyperion.catalog import encoder
    from hyperion.catalog.playstation import publish_playstation_catalog
    from tests.recommender.test_channels import V1

    class Encoder:
        def encode(self, texts, **kwargs):
            return [V1 for _ in texts]

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: "verified-test")
    monkeypatch.setattr(encoder, "load_encoder", lambda: Encoder())
    entry = PlaystationCatalogEntry(
        "playstation:bloodborne",
        "Bloodborne",
        ("PS4",),
        ("RPG",),
        ("https://www.playstation.com/en-us/games/bloodborne/",),
    )
    async with db_factory.begin() as session:
        await publish_playstation_catalog(session, entries=(entry,))
    async with db_factory() as session:
        found = await identities_for_app_ids(
            session, [700, 701, native_catalog_key(entry.catalog_id)]
        )
    assert found[700].releases[0].provider_references[0].external_id == "700"
    assert found[701].releases[0].name == "Admitted"
    (ps4,) = found[native_catalog_key(entry.catalog_id)].releases
    assert ps4.platforms == ["PS4"]


async def test_catalog_bootstrap_import_assigns_identities(db_factory):
    module = Path(__file__).resolve().parents[3] / "scripts" / "private_catalog_bootstrap.py"
    spec = importlib.util.spec_from_file_location("identity_catalog_bootstrap", module)
    assert spec and spec.loader
    bootstrap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bootstrap)
    rows = [
        {
            "app_id": app_id,
            "name": f"Imported {app_id}",
            "tags": {"Strategy": 1},
            "positive": 1,
            "negative": 0,
            "owners_min": 0,
            "avg_playtime_forever": 0,
            "cover_url": "",
            "hltb_main_hours": None,
            "hltb_extra_hours": None,
            "hltb_completionist_hours": None,
            "embedding": None,
            "igdb_game_id": None,
            "igdb_external_game_id": None,
            "seeded_at": NOW,
            "updated_at": NOW,
            "metadata_status": "ready",
            "canonical_input_hash": None,
            "embedding_input_hash": None,
            "embedding_encoder_version": None,
        }
        for app_id in (11, 12)
    ]
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(bootstrap, "iter_catalog", lambda accepted: iter(rows))
    try:
        async with db_factory.begin() as session:
            database = await session.scalar(text("SELECT current_database()"))
            await bootstrap.import_rows(session, {"rows": 2}, database)
    finally:
        monkeypatch.undo()
    async with db_factory() as session:
        assert set(await identities_for_app_ids(session, [11, 12])) == {11, 12}
