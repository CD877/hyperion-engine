"""Unit tests for SimilarScorer and PlaystyleScorer."""

from __future__ import annotations

import numpy as np
import pytest

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.scorers import PlaystyleScorer, SimilarScorer


def _norm(v: list[float]) -> list[float]:
    a = np.array(v, dtype=np.float32)
    n = float(np.linalg.norm(a))
    return (a / n).tolist() if n > 0 else v


def _embed(val: float, dim: int = 384) -> list[float]:
    return _norm([val] * dim)


def _make_game(
    app_id: int,
    embedding: list[float],
    avg_playtime: int = 600,
    positive: int = 1000,
    negative: int = 100,
    hltb_main_hours: float | None = 20.0,
    tags: dict | None = None,
) -> CatalogGame:
    g = CatalogGame()
    g.app_id = app_id
    g.name = f"Game {app_id}"
    g.embedding = embedding
    g.avg_playtime_forever = avg_playtime
    g.positive = positive
    g.negative = negative
    g.hltb_main_hours = hltb_main_hours
    g.hltb_extra_hours = None
    g.hltb_completionist_hours = None
    g.cover_url = ""
    g.tags = tags or {"Action": 100}
    return g


class TestSimilarScorer:
    def _make_candidates(self) -> list[CatalogGame]:
        similar     = _make_game(1, _embed(1.0))
        dissimilar  = _make_game(2, _embed(-1.0))
        mid         = _make_game(3, _embed(0.5))
        return [similar, dissimilar, mid]

    def test_similar_game_ranks_first(self) -> None:
        candidates = self._make_candidates()
        top3 = [_embed(1.0), _embed(0.9), _embed(0.95)]
        scorer = SimilarScorer(top3_embeddings=top3)
        results = scorer.score(candidates, taste_embedding=_embed(1.0))
        assert results[0].game.app_id == 1

    def test_dissimilar_game_ranks_last(self) -> None:
        candidates = self._make_candidates()
        top3 = [_embed(1.0)]
        scorer = SimilarScorer(top3_embeddings=top3)
        results = scorer.score(candidates, taste_embedding=_embed(1.0))
        assert results[-1].game.app_id == 2

    def test_reasons_are_non_empty(self) -> None:
        candidates = [_make_game(1, _embed(1.0))]
        scorer = SimilarScorer(top3_embeddings=[_embed(1.0)], top3_names=["Dark Souls III"])
        results = scorer.score(candidates, taste_embedding=_embed(1.0))
        assert len(results[0].reasons) >= 1
        assert any("Dark Souls III" in r for r in results[0].reasons)

    def test_returns_all_candidates(self) -> None:
        candidates = [_make_game(i, _embed(float(i))) for i in range(10)]
        scorer = SimilarScorer(top3_embeddings=[_embed(5.0)])
        results = scorer.score(candidates, taste_embedding=_embed(5.0))
        assert len(results) == 10


class TestPlaystyleScorer:
    def test_long_game_ranks_higher_for_marathon_player(self) -> None:
        long_game  = _make_game(1, _embed(0.5), avg_playtime=3600, hltb_main_hours=80.0)
        short_game = _make_game(2, _embed(0.5), avg_playtime=60,   hltb_main_hours=2.0)
        from datetime import UTC, datetime
        profile = PlayerProfile.__new__(PlayerProfile)
        profile.steam_id = 1
        profile.computed_at = datetime.now(UTC)
        profile.taste_embedding = _embed(0.5)
        profile.session_profile = "marathon"
        profile.completionist = 0.3
        profile.difficulty_seeker = 0.3
        profile.stickiness = 0.5
        profile.avg_session_hours = 4.0
        profile.recency_drift = 0.1
        profile.genre_fingerprint = {}

        scorer = PlaystyleScorer()
        results = scorer.score([long_game, short_game], taste_embedding=_embed(0.5), profile=profile)
        ranked_ids = [r.game.app_id for r in results]
        assert ranked_ids.index(1) < ranked_ids.index(2)

    def test_reasons_non_empty(self) -> None:
        game = _make_game(1, _embed(0.5), avg_playtime=600, hltb_main_hours=20.0)
        from datetime import UTC, datetime
        profile = PlayerProfile.__new__(PlayerProfile)
        profile.steam_id = 1
        profile.computed_at = datetime.now(UTC)
        profile.taste_embedding = _embed(0.5)
        profile.session_profile = "medium"
        profile.completionist = 0.5
        profile.difficulty_seeker = 0.5
        profile.stickiness = 0.5
        profile.avg_session_hours = 2.0
        profile.recency_drift = 0.1
        profile.genre_fingerprint = {}

        scorer = PlaystyleScorer()
        results = scorer.score([game], taste_embedding=_embed(0.5), profile=profile)
        assert len(results[0].reasons) >= 1
