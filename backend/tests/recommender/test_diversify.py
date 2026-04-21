"""Unit tests for score normalization and MMR re-ranking."""

from __future__ import annotations

import numpy as np
import pytest

from hyperion.models.catalog_game import CatalogGame
from hyperion.recommender.diversify import mmr_rerank, normalize_scores
from hyperion.recommender.scorers import ScoredGame


def _make_scored(app_id: int, score: float, embedding_val: float) -> ScoredGame:
    g = CatalogGame()
    g.app_id = app_id
    g.name = f"Game {app_id}"
    raw = [embedding_val] * 384
    norm = float(np.linalg.norm(raw))
    g.embedding = [v / norm for v in raw] if norm > 0 else raw
    g.avg_playtime_forever = 600
    g.positive = 1000
    g.negative = 100
    g.hltb_main_hours = 20.0
    g.hltb_extra_hours = None
    g.hltb_completionist_hours = None
    g.cover_url = ""
    g.tags = {}
    return ScoredGame(game=g, raw_score=score, reasons=["test reason"])


class TestNormalizeScores:
    def test_output_range_is_zero_to_one(self) -> None:
        scored = [_make_scored(i, float(i), float(i)) for i in range(5)]
        normalized = normalize_scores(scored)
        scores = [s.raw_score for s in normalized]
        assert min(scores) == pytest.approx(0.0)
        assert max(scores) == pytest.approx(1.0)

    def test_relative_order_preserved(self) -> None:
        scored = [_make_scored(1, 0.9, 1.0),
                  _make_scored(2, 0.5, 0.5),
                  _make_scored(3, 0.1, 0.1)]
        normalized = normalize_scores(scored)
        scores = [s.raw_score for s in normalized]
        assert scores[0] > scores[1] > scores[2]

    def test_single_item_returns_score_one(self) -> None:
        scored = [_make_scored(1, 0.7, 1.0)]
        normalized = normalize_scores(scored)
        assert normalized[0].raw_score == pytest.approx(1.0)

    def test_all_same_score_returns_zeros(self) -> None:
        scored = [_make_scored(i, 0.5, float(i)) for i in range(3)]
        normalized = normalize_scores(scored)
        assert all(s.raw_score == pytest.approx(0.0) for s in normalized)


class TestMMRRerank:
    def test_diverse_result_beats_duplicates(self) -> None:
        """Five near-identical games + one different: MMR should pick the different one."""
        near_dupes = [_make_scored(i, 0.9 - i * 0.01, 1.0) for i in range(5)]
        different  = _make_scored(99, 0.7, -1.0)
        candidates = near_dupes + [different]
        result = mmr_rerank(candidates, k=3, lam=0.7)
        result_ids = [r.game.app_id for r in result]
        assert 99 in result_ids

    def test_returns_k_items(self) -> None:
        candidates = [_make_scored(i, 1.0 - i * 0.05, float(i)) for i in range(10)]
        result = mmr_rerank(candidates, k=5, lam=0.7)
        assert len(result) == 5

    def test_returns_all_when_k_exceeds_candidates(self) -> None:
        candidates = [_make_scored(i, float(i), float(i)) for i in range(3)]
        result = mmr_rerank(candidates, k=10, lam=0.7)
        assert len(result) == 3
