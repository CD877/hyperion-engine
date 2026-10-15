from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from hyperion.catalog.schemas import SteamSpyApp
from hyperion.catalog.store import upsert_catalog_batch
from hyperion.data_versions import get_catalog_version
from hyperion.ingestion.parsers import OwnedGameRow
from hyperion.ingestion.store import reconcile_library
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.library_membership import CurrentLibraryMembership, LibraryMembershipSnapshot
from hyperion.models.recommendation_event import ActivityObservation

NOW = datetime(2026, 10, 15, tzinfo=UTC)


def app(tags=None, name="Example"):
    return SteamSpyApp(700, name, 10, 2, 100, 30, tags=tags)


async def test_catalog_preserves_omitted_tags_and_bumps_only_changes(db_factory):
    async with db_factory.begin() as s:
        await upsert_catalog_batch(s, [app({"RPG": 5})])
        first = await get_catalog_version(s)
    async with db_factory.begin() as s:
        await upsert_catalog_batch(s, [app()])
        assert (await s.get(CatalogGame, 700)).tags == {"RPG": 5}
        assert await get_catalog_version(s) == first
    async with db_factory.begin() as s:
        await upsert_catalog_batch(s, [app({})])
        assert (await s.get(CatalogGame, 700)).tags == {}
        assert await get_catalog_version(s) != first
    async with db_factory() as s:
        await upsert_catalog_batch(s, [app({"New": 1})])
        await s.rollback()
    async with db_factory() as s:
        assert (await s.get(CatalogGame, 700)).tags == {}


async def test_complete_membership_reconciles_empty_and_preserves_history(
    db_factory, account_generations
):
    row = OwnedGameRow(101, 700, 120, 120, 0, 0, 0, None)

    async def reconcile(rows):
        async with db_factory.begin() as s:
            await reconcile_library(
                s, 101, rows, uuid4(), NOW, expected_auth_generation=account_generations[101]
            )

    await reconcile([row])
    async with db_factory() as s:
        assert (await s.get(CatalogGame, 700)).metadata_status == "minimal"
        assert not list((await s.scalars(select(ActivityObservation))).all())
    await reconcile([])
    async with db_factory() as s:
        assert (await s.get(CurrentLibraryMembership, (101, 700))).present is False
    await reconcile([row])
    async with db_factory() as s:
        assert (await s.get(CurrentLibraryMembership, (101, 700))).present is True
        observations = list((await s.scalars(select(ActivityObservation))).all())
        assert [o.kind for o in observations] == ["ownership_first_seen"]
        assert len(list((await s.scalars(select(LibraryMembershipSnapshot))).all())) == 3


async def test_repeated_present_is_not_newly_present_and_embeddings_rebuild(
    db_factory, account_generations, monkeypatch
):
    import hyperion.catalog.embedder as module
    from hyperion.catalog.embedder import embed_catalog
    from hyperion.catalog.encoder import ENCODER_VERSION
    from hyperion.catalog.store import publish_catalog_changes

    class Model:
        def encode(self, texts, **kwargs):
            return [[1.0] + [0.0] * 383 for _ in texts]

    monkeypatch.setattr(module, "load_encoder", lambda: Model())
    async with db_factory.begin() as s:
        await upsert_catalog_batch(s, [app({"RPG": 1})])
        assert (await embed_catalog(s)).total == 1
        game = await s.get(CatalogGame, 700)
        assert game.embedding_encoder_version == ENCODER_VERSION
        assert (await embed_catalog(s)).total == 0
        await publish_catalog_changes(s, 700, {"name": "Changed"})
        assert game.embedding is None
        assert game.embedding_input_hash is None
        assert (await embed_catalog(s)).total == 1
    row = OwnedGameRow(101, 700, 120, 120, 0, 0, 0, None)
    for _ in range(2):
        async with db_factory.begin() as s:
            await reconcile_library(
                s, 101, [row], uuid4(), NOW, expected_auth_generation=account_generations[101]
            )
    async with db_factory() as s:
        assert not list((await s.scalars(select(ActivityObservation))).all())
