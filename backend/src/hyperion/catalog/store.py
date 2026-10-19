"""Catalog publication. All version/provenance changes share the caller transaction."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import cast

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.feature_contracts import (
    CatalogFeatureData,
    EncoderInput,
    StoreLink,
    make_encoder_input,
)
from hyperion.catalog.identities import assign_catalog_identities
from hyperion.catalog.schemas import SteamSpyApp
from hyperion.data_versions import bump_catalog_version
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.catalog_game import CatalogGame


async def publish_catalog_changes(
    session: AsyncSession, app_id: int, changes: dict[str, object], *, bump: bool = True
) -> bool:
    game = await session.scalar(
        select(CatalogGame)
        .where(CatalogGame.app_id == app_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if game is None:
        return False
    changed = any(getattr(game, key) != value for key, value in changes.items())
    if not changed:
        return False
    old_input = make_encoder_input(game.name, game.tags).input_hash
    for key, value in changes.items():
        setattr(game, key, value)
    new_input = make_encoder_input(game.name, game.tags).input_hash
    game.canonical_input_hash = new_input
    if new_input != old_input:
        game.embedding = None
        game.embedding_input_hash = None
        game.embedding_encoder_version = None
    game.updated_at = datetime.now(UTC)
    if bump:
        await bump_catalog_version(session)
    return True


async def upsert_catalog_batch(session: AsyncSession, apps: list[SteamSpyApp]) -> int:
    changed = 0
    for app in sorted({a.app_id: a for a in apps}.values(), key=lambda a: a.app_id):
        values: dict[str, object] = {
            "app_id": app.app_id,
            "name": app.name,
            "tags": app.tags if app.tags is not None else {},
            "positive": app.positive,
            "negative": app.negative,
            "owners_min": app.owners_min,
            "avg_playtime_forever": app.avg_playtime_forever,
            "cover_url": app.cover_url,
            "metadata_status": "ready",
            "canonical_input_hash": make_encoder_input(app.name, app.tags or {}).input_hash,
        }
        inserted = await session.scalar(
            insert(CatalogGame)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["app_id"])
            .returning(CatalogGame.app_id)
        )
        if inserted is not None:
            changed += 1
            continue
        updates = {
            key: value
            for key, value in values.items()
            if key not in ("app_id", "canonical_input_hash")
            and not (key == "tags" and app.tags is None)
        }
        # publish helper bumps only a meaningful change, preserving missing tags.
        changed += int(await publish_catalog_changes(session, app.app_id, updates, bump=False))
    # Same transaction: inserted rows never exist without a Hyperion identity.
    await assign_catalog_identities(session, [app.app_id for app in apps])
    if any(app.app_id for app in apps) and changed:
        # Publish all meaningful inserts/updates as one transaction generation.
        # A batch version is opaque; consumers only rely on equality.
        await bump_catalog_version(session)
    return len(apps)


async def retain_public_features(
    session: AsyncSession, features: tuple[CatalogFeatureData, ...]
) -> None:
    """Store only referenced immutable public blobs, hashed by the sole pure producer."""
    for feature in features:
        await session.execute(
            insert(CatalogFeature)
            .values(feature_hash=feature.feature_hash, **feature.to_payload())
            .on_conflict_do_nothing(index_elements=["feature_hash"])
        )


def catalog_feature_from_game(game: CatalogGame) -> CatalogFeatureData:
    """Sole reviewed conversion, publicly exposed without duplicating R1 policy."""
    from hyperion.profile.builder import _public_feature

    return _public_feature(game)


async def ensure_public_features(
    session: AsyncSession, features: Iterable[CatalogFeatureData]
) -> None:
    await retain_public_features(session, tuple(features))


async def load_public_features(
    session: AsyncSession, feature_hashes: Iterable[str]
) -> dict[str, CatalogFeatureData]:
    """Read immutable public blobs by canonical hash. Missing refs are omitted."""
    rows = (
        await session.scalars(
            select(CatalogFeature).where(CatalogFeature.feature_hash.in_(set(feature_hashes)))
        )
    ).all()
    result = {}
    for row in rows:
        feature = CatalogFeatureData(
            app_id=row.app_id,
            name=row.name,
            tags=tuple((key, int(cast(int, value))) for key, value in row.tags.items()),
            facets=tuple(row.facets),
            reviews=row.reviews,
            positive_ratio=row.positive_ratio,
            hltb_main_hours=row.hltb_main_hours,
            embedding=tuple(row.embedding) if row.embedding is not None else None,
            canonical_input_hash=row.canonical_input_hash,
            embedding_input_hash=row.embedding_input_hash,
            embedding_encoder_version=row.embedding_encoder_version,
            encoder_input=TypeAdapter(EncoderInput).validate_python(row.encoder_input)
            if row.encoder_input is not None
            else None,
            schema_version=row.schema_version,
            catalog_id=row.catalog_id,
            platforms=tuple(row.platforms or ()),
            store_links=tuple(
                TypeAdapter(StoreLink).validate_python(link) for link in (row.store_links or ())
            ),
            cover_url=row.cover_url,
        )
        if feature.feature_hash != row.feature_hash:
            raise ValueError("immutable public feature hash mismatch")
        result[row.feature_hash] = feature
    return result
