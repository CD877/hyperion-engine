"""Compute and store sentence-transformer embeddings for catalog_games.

Uses all-MiniLM-L6-v2 (384-dim, runs locally, no API key needed).
Processes rows with embedding IS NULL in batches to allow resumability.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.catalog_game import CatalogGame

log = logging.getLogger(__name__)

_MODEL_NAME = "all-MiniLM-L6-v2"
_BATCH_SIZE = 256


def _make_input(game: CatalogGame) -> str:
    tags = " ".join(game.tags.keys()) if isinstance(game.tags, dict) else ""
    return f"{game.name} {tags}".strip()


@dataclass
class EmbedResult:
    total: int
    elapsed_ms: int

    def __str__(self) -> str:
        return f"embedded={self.total} elapsed_ms={self.elapsed_ms}"


async def embed_catalog(session: AsyncSession, batch_size: int = _BATCH_SIZE) -> EmbedResult:
    import time

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(_MODEL_NAME)
    total = 0
    start = time.monotonic()

    while True:
        result = await session.execute(
            select(CatalogGame)
            .where(CatalogGame.embedding.is_(None))
            .limit(batch_size)
        )
        games = list(result.scalars())
        if not games:
            break

        texts = [_make_input(g) for g in games]
        vectors = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)

        for game, vec in zip(games, vectors, strict=True):
            await session.execute(
                update(CatalogGame)
                .where(CatalogGame.app_id == game.app_id)
                .values(embedding=vec.tolist())
            )

        total += len(games)
        log.info("embedded batch", extra={"count": len(games), "total": total})

        if len(games) < batch_size:
            break

    elapsed_ms = int((time.monotonic() - start) * 1000)
    return EmbedResult(total=total, elapsed_ms=elapsed_ms)
