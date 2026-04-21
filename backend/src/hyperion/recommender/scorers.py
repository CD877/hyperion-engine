"""SimilarScorer and PlaystyleScorer.

Both scorers are pure functions over in-memory data — no DB, no I/O.
Each returns a list of ScoredGame sorted descending by raw_score.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile

# Playstyle trait weights (must sum to 1.0)
_SESSION_W = 0.35
_ACHIEVE_W = 0.30
_DIFFICULTY_W = 0.20
_STICKINESS_W = 0.15

# Playstyle mode blend
_TASTE_BLEND = 0.20
_TRAIT_BLEND = 0.80


@dataclass
class ScoredGame:
    game: CatalogGame
    raw_score: float
    reasons: list[str] = field(default_factory=list)


def _cosine(a: list[float], b: list[float]) -> float:
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    denom = float(np.linalg.norm(va)) * float(np.linalg.norm(vb))
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


class SimilarScorer:
    """Ranks candidates by max cosine similarity to the user's top-3 played games."""

    def __init__(
        self,
        top3_embeddings: list[list[float]],
        top3_names: list[str] | None = None,
    ) -> None:
        self._top3 = top3_embeddings
        self._top3_names = top3_names or [
            f"your top game #{i + 1}" for i in range(len(top3_embeddings))
        ]

    def score(
        self,
        candidates: list[CatalogGame],
        taste_embedding: list[float],  # noqa: ARG002
    ) -> list[ScoredGame]:
        results: list[ScoredGame] = []
        for game in candidates:
            if game.embedding is None or len(game.embedding) == 0:
                continue
            sims = [
                (_cosine(game.embedding, emb), name)
                for emb, name in zip(self._top3, self._top3_names, strict=False)
            ]
            best_sim, best_name = max(sims, key=lambda x: x[0])
            results.append(
                ScoredGame(game=game, raw_score=best_sim, reasons=[f"Similar to {best_name}"])
            )
        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results


class PlaystyleScorer:
    """Ranks candidates by trait compatibility (80%) + taste similarity (20%)."""

    def score(
        self,
        candidates: list[CatalogGame],
        taste_embedding: list[float],
        profile: PlayerProfile,
    ) -> list[ScoredGame]:
        results: list[ScoredGame] = []
        for game in candidates:
            if game.embedding is None or len(game.embedding) == 0:
                continue
            taste_sim = _cosine(game.embedding, taste_embedding)
            trait_score, reasons = self._trait_match(game, profile)
            raw = taste_sim * _TASTE_BLEND + trait_score * _TRAIT_BLEND
            results.append(ScoredGame(game=game, raw_score=raw, reasons=reasons))
        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results

    def _trait_match(
        self,
        game: CatalogGame,
        profile: PlayerProfile,
    ) -> tuple[float, list[str]]:
        components: list[tuple[float, float, str]] = []

        # Session length fit
        target_hours = {"short": 2.0, "medium": 10.0, "long": 30.0, "marathon": 60.0}
        desired = target_hours.get(profile.session_profile, 10.0)
        game_hours = game.hltb_main_hours or (game.avg_playtime_forever / 60.0)
        ratio = min(game_hours, desired) / max(game_hours, desired, 0.01)
        components.append(
            (ratio, _SESSION_W, f"Matches your {profile.session_profile} session style")
        )

        # Achievement depth fit (completionist proxy via review ratio)
        total_reviews = game.positive + game.negative
        review_ratio = game.positive / total_reviews if total_reviews > 0 else 0.5
        achieve_fit = 1.0 - abs(review_ratio - profile.completionist)
        components.append(
            (achieve_fit, _ACHIEVE_W, "Achievement depth matches your completionist score")
        )

        # Difficulty fit
        difficulty_proxy = 1.0 - review_ratio
        difficulty_fit = 1.0 - abs(difficulty_proxy - profile.difficulty_seeker)
        components.append((difficulty_fit, _DIFFICULTY_W, "Difficulty curve fits how you play"))

        # Stickiness fit (has defined campaign length)
        has_hltb = 1.0 if game.hltb_main_hours is not None else 0.0
        stickiness_fit = 1.0 - abs(has_hltb - profile.stickiness)
        components.append((stickiness_fit, _STICKINESS_W, "Game length suits your play habits"))

        total = sum(score * weight for score, weight, _ in components)
        ranked = sorted(components, key=lambda c: c[0] * c[1], reverse=True)
        reasons = [r for _, _, r in ranked[:2]]

        return total, reasons
