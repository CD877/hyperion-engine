"""Publish vectors only after encoding their current canonical input locally."""

from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.encoder import ENCODER_VERSION, load_encoder
from hyperion.catalog.feature_contracts import make_encoder_input
from hyperion.data_versions import bump_catalog_version
from hyperion.models.catalog_game import CatalogGame

_BATCH_SIZE = 256


def _make_input(game: CatalogGame) -> str:
    return make_encoder_input(game.name, game.tags).text


@dataclass
class EmbedResult:
    total: int
    elapsed_ms: int


async def embed_catalog(session: AsyncSession, batch_size: int = _BATCH_SIZE) -> EmbedResult:
    model = await asyncio.to_thread(load_encoder)
    started = time.monotonic()
    # Include NULL-provenance legacy vectors. Nothing is stamped until actually encoded.
    games = list(
        (
            await session.scalars(
                select(CatalogGame).order_by(CatalogGame.app_id).with_for_update()
            )
        ).all()
    )
    stale = [
        g
        for g in games
        if g.embedding is None
        or g.canonical_input_hash != make_encoder_input(g.name, g.tags).input_hash
        or g.embedding_input_hash != make_encoder_input(g.name, g.tags).input_hash
        or g.embedding_encoder_version != ENCODER_VERSION
    ]
    total = 0
    for start in range(0, len(stale), batch_size):
        batch = stale[start : start + batch_size]
        inputs = [make_encoder_input(g.name, g.tags) for g in batch]
        vectors = await asyncio.to_thread(
            model.encode,
            [value.text for value in inputs],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        for game, value, vector in zip(batch, inputs, vectors, strict=True):
            output = [float(v) for v in vector]
            if len(output) != 384 or not all(math.isfinite(v) for v in output):
                raise ValueError("encoder_output_invalid")
            game.embedding = output
            game.canonical_input_hash = value.input_hash
            game.embedding_input_hash = value.input_hash
            game.embedding_encoder_version = ENCODER_VERSION
        if batch:
            await bump_catalog_version(session)
        total += len(batch)
    return EmbedResult(total, int((time.monotonic() - started) * 1000))
