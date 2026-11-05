"""IDF math and generation cache ownership; versions are read on each call."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from hyperion.recommender import tag_idf


@pytest.fixture(autouse=True)
def reset_cache():
    tag_idf.reset_cache()
    yield
    tag_idf.reset_cache()


def session_for(total, rows):
    session = MagicMock()
    session.info = {}
    session.scalar = AsyncMock(side_effect=[7, total])
    result = MagicMock()
    result.__iter__.return_value = [MagicMock(tag=t, doc_count=c) for t, c in rows]
    session.execute = AsyncMock(return_value=result)
    return session


async def test_idf_generic_tag_gets_lower_weight_than_rare_tag():
    session = session_for(1000, [("Singleplayer", 950), ("Roguelike", 30)])
    result = await tag_idf.get_tag_idf(session)
    assert result["Singleplayer"] == pytest.approx(0.3)
    assert result["Roguelike"] == pytest.approx(3)


async def test_a_cold_cache_reads_through_a_select_the_run_generator_guard_admits():
    from sqlalchemy.sql import Select

    session = session_for(10, [("Action", 5)])
    await tag_idf.get_tag_idf(session)
    assert isinstance(session.execute.await_args.args[0], Select)


async def test_idf_clamps_both_extremes():
    result = await tag_idf.get_tag_idf(session_for(100, [("Everywhere", 100), ("UltraRare", 1)]))
    assert result == pytest.approx({"Everywhere": 0.3, "UltraRare": 3})


async def test_idf_cache_rechecks_version_and_is_not_mutable_by_caller():
    session = session_for(10, [("Action", 5)])
    session.scalar.side_effect = [7, 10, 7]
    first = await tag_idf.get_tag_idf(session)
    first["Injected"] = 999
    second = await tag_idf.get_tag_idf(session)
    assert "Injected" not in second
    assert session.execute.await_count == 1
    assert session.scalar.await_count == 3


async def test_idf_empty_catalog_returns_empty_map():
    session = session_for(0, [])
    assert await tag_idf.get_tag_idf(session) == {}
    session.execute.assert_not_awaited()


async def test_catalog_generation_change_selects_new_idf():
    first = session_for(10, [("Old", 5)])
    assert "Old" in await tag_idf.get_tag_idf(first)
    second = session_for(10, [("New", 5)])
    second.scalar.side_effect = [8, 10]
    result = await tag_idf.get_tag_idf(second)
    assert "New" in result and "Old" not in result
