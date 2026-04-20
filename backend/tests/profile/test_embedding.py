"""Tests that taste_embedding is weighted toward top-10 played games only."""
import numpy as np
import pytest

from hyperion.profile.embedding import compute_taste_embedding


def _make_embed(val: float) -> list[float]:
    """384-dim embedding with all values = val, will be normalised."""
    raw = [val] * 384
    norm = float(np.linalg.norm(raw))
    return [v / norm for v in raw]


def test_top10_dominates_low_playtime() -> None:
    """A game with 10x more playtime should dominate the centroid direction."""
    high_pt = (_make_embed(1.0), 10_000)   # dominant
    low_pt  = (_make_embed(-1.0), 100)      # should barely move centroid
    result = compute_taste_embedding([high_pt, low_pt])
    # centroid should be in the positive direction
    assert result[0] > 0


def test_empty_returns_empty() -> None:
    assert compute_taste_embedding([]) == []


def test_zero_playtime_uses_equal_weight() -> None:
    """All-zero playtime falls back to equal weighting — no crash."""
    e1 = (_make_embed(1.0), 0)
    e2 = (_make_embed(1.0), 0)
    result = compute_taste_embedding([e1, e2])
    assert len(result) == 384
