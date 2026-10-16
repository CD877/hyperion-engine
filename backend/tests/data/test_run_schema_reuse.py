"""P1 fixed schema compilation stays outside persisted-run request work."""

from copy import deepcopy

import pytest
from sqlalchemy import select

from hyperion.models.recommendation_run import RecommendationRun
from hyperion.recommendation_runs import repository


async def test_persisted_read_reuses_schema_and_preserves_validation(
    db_factory, saved_run, monkeypatch
):
    compiled = []
    real_adapter = repository.TypeAdapter

    def observe_schema(schema, *args, **kwargs):
        compiled.append(schema)
        return real_adapter(schema, *args, **kwargs)

    monkeypatch.setattr(repository, "TypeAdapter", observe_schema)
    async with db_factory() as session:
        row = await session.scalar(select(RecommendationRun))
        expected = deepcopy(row.content)
        for _ in range(2):
            content = await repository.read_saved_content(session, row)
            assert content.model_dump(mode="json") == expected
            assert content.run.items[0].app_id == 730
            assert content.run.items[0].shown_reason == "Matches an explicit interest."
        assert compiled == [], "persisted reads must not compile fixed item schemas"
        row.content = deepcopy(expected)
        row.content["run"]["items"][0]["shown_reason"] = "Unsupported changed evidence"
        with pytest.raises(repository.ContractError, match="impression content"):
            repository.read_content(row)


async def test_persistence_reuses_item_and_context_schemas(saved_run_factory, monkeypatch):
    compiled = []
    real_adapter = repository.TypeAdapter

    def observe_schema(schema, *args, **kwargs):
        compiled.append(schema)
        return real_adapter(schema, *args, **kwargs)

    monkeypatch.setattr(repository, "TypeAdapter", observe_schema)
    run = await saved_run_factory()
    assert run.items[0].app_id == 730
    assert run.items[0].shown_reason == "Matches an explicit interest."
    assert compiled == [], "persistence must not compile fixed item/context schemas"
