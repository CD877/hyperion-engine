"""Unit tests for the tag_idf helper."""

from __future__ import annotations

import math
from unittest.mock import AsyncMock, MagicMock

import pytest

from hyperion.recommender import tag_idf


@pytest.fixture(autouse=True)
def _reset_cache() -> None:
    """Ensure each test starts with a fresh cache — tag_idf caches globally."""
    tag_idf.reset_cache()
    yield
    tag_idf.reset_cache()


def _mock_session(
    total_with_tags: int, rows: list[tuple[str, int]]
) -> MagicMock:
    """Build a fake AsyncSession whose execute(..) returns the right shape.

    First call: SELECT COUNT(*) for tagged rows  → scalar() returns total_with_tags
    Second call: jsonb_object_keys aggregation   → fetchall() returns rows
    """
    session = MagicMock()
    scalar_result = MagicMock()
    scalar_result.scalar.return_value = total_with_tags

    fetchall_result = MagicMock()
    fetchall_result.fetchall.return_value = [
        MagicMock(tag=t, doc_count=c) for t, c in rows
    ]

    session.execute = AsyncMock(side_effect=[scalar_result, fetchall_result])
    return session


@pytest.mark.asyncio
async def test_idf_generic_tag_gets_lower_weight_than_rare_tag() -> None:
    """Tag appearing in most games < tag appearing in few games (standard IDF)."""
    session = _mock_session(
        total_with_tags=1000,
        rows=[("Singleplayer", 950), ("Roguelike", 30)],
    )

    idf = await tag_idf.get_tag_idf(session)

    assert idf["Singleplayer"] < idf["Roguelike"]
    # Roguelike: log(1000/30) ≈ 3.51 → clamped to ceiling 3.0.
    assert idf["Roguelike"] == pytest.approx(3.0)
    # Singleplayer: log(1000/950) ≈ 0.051 → clamped up to floor 0.3.
    assert idf["Singleplayer"] == pytest.approx(0.3)


@pytest.mark.asyncio
async def test_idf_clamps_both_extremes() -> None:
    """Floor 0.3, ceiling 3.0 — prevents runaway weights in either direction."""
    session = _mock_session(
        total_with_tags=100,
        rows=[
            ("Everywhere", 100),  # present in every game → log(100/100) = 0, floored
            ("UltraRare", 1),     # present in 1 game → log(100/1) ≈ 4.6, ceilinged
        ],
    )
    idf = await tag_idf.get_tag_idf(session)

    assert idf["Everywhere"] == pytest.approx(0.3)  # floor
    assert idf["UltraRare"] == pytest.approx(3.0)   # ceiling


@pytest.mark.asyncio
async def test_idf_cache_hits_on_second_call() -> None:
    """Second call returns cached map without re-querying the DB."""
    session = _mock_session(
        total_with_tags=10,
        rows=[("Action", 5)],
    )
    first = await tag_idf.get_tag_idf(session)
    second = await tag_idf.get_tag_idf(session)

    assert first is second  # same dict object — cached
    # execute was called twice on the first invocation (count + aggregation)
    # and zero additional times on the second.
    assert session.execute.call_count == 2


@pytest.mark.asyncio
async def test_idf_empty_catalog_returns_empty_map() -> None:
    """No tagged rows → empty dict, no exceptions."""
    session = _mock_session(total_with_tags=0, rows=[])
    idf = await tag_idf.get_tag_idf(session)
    assert idf == {}
