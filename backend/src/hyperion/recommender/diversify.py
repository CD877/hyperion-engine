"""Score normalization and MMR (maximum marginal relevance) re-ranking."""

from __future__ import annotations

import numpy as np

from hyperion.recommender.scorers import ScoredGame


def normalize_scores(scored: list[ScoredGame]) -> list[ScoredGame]:
    """Min-max normalize raw_score to [0, 1] in-place. Returns same list.

    Mirrors the rescale onto `explanation.final_score` when present so the
    structured trace stays consistent with what the client sees in `score`.
    Base contributions stay at their pre-normalisation values — those are
    the scorer's actual computations and shouldn't be rewritten.
    """
    if not scored:
        return scored
    scores = [s.raw_score for s in scored]
    lo, hi = min(scores), max(scores)
    span = hi - lo
    for s in scored:
        if span > 0:
            s.raw_score = (s.raw_score - lo) / span
        elif len(scored) == 1:
            s.raw_score = 1.0
        else:
            s.raw_score = 0.0
        if s.explanation is not None:
            s.explanation.final_score = s.raw_score
    return scored


def _cosine_np(a: list[float], b: list[float]) -> float:
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    denom = float(np.linalg.norm(va)) * float(np.linalg.norm(vb))
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def mmr_rerank(
    candidates: list[ScoredGame],
    k: int,
    lam: float = 0.7,
) -> list[ScoredGame]:
    """Maximum marginal relevance re-rank.

    Iteratively selects the next item maximising:
        lam * relevance - (1 - lam) * max_similarity_to_selected

    lam=1.0 → pure relevance; lam=0.0 → pure diversity.
    Assumes scores are already normalized to [0, 1].
    """
    if not candidates:
        return []
    k = min(k, len(candidates))
    remaining = list(candidates)
    selected: list[ScoredGame] = []

    while len(selected) < k and remaining:
        best_idx = 0
        best_val = float("-inf")
        for i, cand in enumerate(remaining):
            relevance = cand.raw_score
            if selected and cand.game.embedding is not None and len(cand.game.embedding) > 0:
                max_sim = max(
                    _cosine_np(cand.game.embedding, s.game.embedding)
                    for s in selected
                    if s.game.embedding is not None and len(s.game.embedding) > 0
                )
            else:
                max_sim = 0.0
            val = lam * relevance - (1 - lam) * max_sim
            if val > best_val:
                best_val = val
                best_idx = i
        selected.append(remaining.pop(best_idx))

    return selected
