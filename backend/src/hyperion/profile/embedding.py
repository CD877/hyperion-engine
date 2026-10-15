"""Compute a player's taste embedding as a playtime-weighted average of game embeddings."""

from __future__ import annotations

import logging
from collections.abc import Sequence

import numpy as np

log = logging.getLogger(__name__)


def compute_taste_embedding(
    game_embeddings: Sequence[tuple[Sequence[float], float]],
) -> list[float]:
    """
    game_embeddings: list of (embedding_vector, playtime_minutes)
    Returns a L2-normalised weighted-average embedding, or [] if no embeddings.
    """
    weighted = [(np.array(emb, dtype=np.float32), float(pt)) for emb, pt in game_embeddings if emb]
    if not weighted:
        return []

    total_weight = sum(pt for _, pt in weighted)
    vecs = np.stack([v for v, _ in weighted])

    if total_weight == 0:
        avg: np.ndarray = vecs.mean(axis=0)
    else:
        weights = np.array([pt / total_weight for _, pt in weighted], dtype=np.float32)
        avg = (vecs * weights[:, np.newaxis]).sum(axis=0)

    norm = float(np.linalg.norm(avg))
    if norm == 0:
        return avg.tolist()  # type: ignore[no-any-return]
    return (avg / norm).tolist()  # type: ignore[no-any-return]
