"""Publish reviewed public PlayStation records; never infer provider IDs or editions.

Negative numeric keys are stable compatibility keys, never Steam app IDs.
The caller owns the additive transaction. Existing identities are never moved.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog import encoder
from hyperion.catalog.feature_contracts import StoreLink, make_encoder_input
from hyperion.catalog.identities import assign_catalog_identities
from hyperion.catalog.playstation_registry import PLAYSTATION_CATALOG, PlaystationCatalogEntry
from hyperion.catalog.store import (
    catalog_feature_from_game,
    ensure_public_features,
    publish_catalog_changes,
)
from hyperion.data_versions import bump_catalog_version
from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.connected import title_key

# Native rows published from IGDB by ``playstation-catalog`` carry this catalog-id prefix.
IGDB_NATIVE_PREFIX = "playstation:igdb-"


def native_catalog_key(catalog_id: str) -> int:
    if not re.fullmatch(r"playstation:[a-z0-9]+(?:-[a-z0-9]+)*", catalog_id):
        raise ValueError("invalid PlayStation catalog namespace")
    return -(
        int.from_bytes(hashlib.sha256(catalog_id.encode()).digest()[:4], "big") % 2147483647 + 1
    )


def _validate(entries: Sequence[PlaystationCatalogEntry]) -> None:
    identities: set[str] = set()
    keys: set[int] = set()
    names: set[str] = set()
    for entry in entries:
        key = native_catalog_key(entry.catalog_id)
        if entry.catalog_id in identities or key in keys or title_key(entry.name) in names:
            raise ValueError("duplicate catalog identity, title, or key collision")
        identities.add(entry.catalog_id)
        keys.add(key)
        names.add(title_key(entry.name))
        if not entry.name.strip() or not entry.platforms or set(entry.platforms) - {"PS4", "PS5"}:
            raise ValueError("invalid name or platform")
        if (
            not entry.tags
            or any(not tag.strip() for tag in entry.tags)
            or len(set(entry.tags)) != len(entry.tags)
        ):
            raise ValueError("invalid public tags")
        if not entry.source_urls:
            raise ValueError("missing public provenance")
        StoreLink("playstation", entry.source_urls[0])
        for url in (*entry.source_urls, *((entry.cover_url,) if entry.cover_url else ())):
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError("invalid public source URL")


async def embed_catalog_rows(
    session: AsyncSession, games: Sequence[CatalogGame], version: str
) -> set[int]:
    """Re-embed every row whose vector is missing, stale or from another encoder version.

    Returns the changed app IDs. Raises if the verified encoder identity changes mid-run or
    an output vector is invalid, exactly as the registry publisher always has; nothing is
    committed here (the caller owns the transaction)."""
    stale = [
        g
        for g in games
        if g.embedding is None
        or g.embedding_input_hash != make_encoder_input(g.name, g.tags).input_hash
        or g.canonical_input_hash != make_encoder_input(g.name, g.tags).input_hash
        or g.embedding_encoder_version != version
    ]
    changed: set[int] = set()
    if stale:
        model = await asyncio.to_thread(encoder.load_encoder)
        values = [make_encoder_input(g.name, g.tags) for g in stale]
        vectors = await asyncio.to_thread(
            model.encode,
            [value.text for value in values],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        if encoder.verified_encoder_version() != version:
            raise RuntimeError("encoder_identity_changed")
        for game, value, vector in zip(stale, values, vectors, strict=True):
            output = [float(v) for v in vector]
            if len(output) != 384 or not all(math.isfinite(v) for v in output):
                raise ValueError("encoder_output_invalid")
            game.embedding = output
            game.canonical_input_hash = value.input_hash
            game.embedding_input_hash = value.input_hash
            game.embedding_encoder_version = version
            game.updated_at = datetime.now(UTC)
            changed.add(game.app_id)
        await session.flush()
    return changed


async def publish_playstation_catalog(
    session: AsyncSession, *, entries: Sequence[PlaystationCatalogEntry] = PLAYSTATION_CATALOG
) -> int:
    """Validate first, preserve old keys/vectors, publish one meaningful version.

    Explicit steam_names are the ONLY release equivalence allowlist. An existing
    native identity that subsequently gains a distinct Steam row fails atomically
    for operator review; no history, feedback, or relational key is migrated.
    """
    _validate(entries)
    version = encoder.verified_encoder_version()
    if version is None:
        raise RuntimeError("verified_local_encoder_unavailable")
    # Serialize competing publications without any persistent lock/table/schema.
    await session.execute(text("SELECT pg_advisory_xact_lock(1879385015)"))
    games = list((await session.scalars(select(CatalogGame).with_for_update())).all())
    by_id = {g.app_id: g for g in games}
    by_native = {g.playstation_catalog_id: g for g in games if g.playstation_catalog_id}
    names: dict[str, list[CatalogGame]] = defaultdict(list)
    for existing_game in games:
        if existing_game.app_id > 0:
            names[title_key(existing_game.name)].append(existing_game)
    # An IGDB-native row (playstation-catalog) holds its name until that command withdraws it:
    # publishing a reviewed entry for the same title now would put two rows in the scope.
    held = {
        title_key(g.name)
        for g in games
        if g.metadata_status != "withdrawn"
        and (g.playstation_catalog_id or "").startswith(IGDB_NATIVE_PREFIX)
    }
    for entry in entries:
        if held & {title_key(n) for n in (entry.name, *entry.aliases, *entry.steam_names)}:
            raise ValueError(
                "registry entry name is held by an IGDB-native row; run playstation-catalog first"
            )
    planned: list[tuple[PlaystationCatalogEntry, CatalogGame | None, int]] = []
    claimed: set[int] = set()
    for entry in entries:
        matches = {g.app_id: g for name in entry.steam_names for g in names[title_key(name)]}
        current = by_native.get(entry.catalog_id)
        if len(matches) > 1:
            raise ValueError("ambiguous exact Steam release match")
        match = next(iter(matches.values()), None)
        if current is not None and match is not None and current.app_id != match.app_id:
            raise ValueError(
                "existing native identity conflicts with new Steam release; "
                "operator review required"
            )
        game = current or match
        app_id = game.app_id if game is not None else native_catalog_key(entry.catalog_id)
        if (
            app_id in claimed
            or (game is None and app_id in by_id)
            or (game is not None and game.playstation_catalog_id not in (None, entry.catalog_id))
        ):
            raise ValueError("catalog identity/key collision")
        claimed.add(app_id)
        planned.append((entry, game, app_id))
    changed: set[int] = set()
    retained: list[CatalogGame] = []
    for entry, game, app_id in planned:
        steam = app_id > 0
        links = (
            [{"provider": "steam", "url": f"https://store.steampowered.com/app/{app_id}/"}]
            if steam
            else []
        ) + [{"provider": "playstation", "url": entry.source_urls[0]}]
        metadata: dict[str, object] = {
            "catalog_id": f"steam:{app_id}" if steam else entry.catalog_id,
            "playstation_catalog_id": entry.catalog_id,
            "platforms": (["PC"] if steam else []) + list(entry.platforms),
            "store_links": links,
        }
        if game is None:
            game = CatalogGame(
                app_id=app_id,
                name=entry.name,
                tags=dict.fromkeys(entry.tags, 1),
                positive=0,
                negative=0,
                owners_min=0,
                avg_playtime_forever=0,
                cover_url=entry.cover_url or "",
                metadata_status="ready",
                **metadata,
            )
            session.add(game)
            changed.add(app_id)
        else:
            if not steam:
                metadata.update(
                    name=entry.name,
                    tags=dict.fromkeys(entry.tags, 1),
                    cover_url=entry.cover_url or "",
                    metadata_status="ready",
                )
            elif not game.tags:
                metadata["tags"] = dict.fromkeys(entry.tags, 1)
            if steam and not game.cover_url and entry.cover_url:
                metadata["cover_url"] = entry.cover_url
            if await publish_catalog_changes(session, app_id, metadata, bump=False):
                changed.add(app_id)
        retained.append(game)
    changed |= await embed_catalog_rows(session, retained, version)
    await session.flush()
    await ensure_public_features(session, (catalog_feature_from_game(g) for g in retained))
    # Reviewed releases receive permanent identities inside this publication.
    await assign_catalog_identities(session, [g.app_id for g in retained])
    if changed:
        await bump_catalog_version(session)
    return len(changed)
