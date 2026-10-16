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


@pytest.mark.parametrize("state_revision", [0, 1])
async def test_current_envelope_reuses_complete_validated_content(
    db_factory, saved_run, account_generations, event_run_inputs, monkeypatch, state_revision
):
    from sqlalchemy import update

    from hyperion.models.data_version import UserDataVersion
    from hyperion.recommendation_runs import service

    calls = []
    real_read = repository.read_content

    def observed_read(row):
        calls.append(row.id)
        return real_read(row)

    monkeypatch.setattr(repository, "read_content", observed_read)
    async with db_factory() as session:
        current = await service.get_current_run(
            session, 101, expected_auth_generation=account_generations[101]
        )
        await session.execute(
            update(UserDataVersion)
            .where(UserDataVersion.steam_id == 101)
            .values(state_revision=state_revision)
        )
        envelope = await service.build_run_response(
            session,
            101,
            current,
            saved_run.as_of,
            expected_auth_generation=account_generations[101],
            input_loader=event_run_inputs,
        )
        assert envelope.run.model_dump(mode="json") == saved_run.model_dump(mode="json")
        assert envelope.run.items[0].shown_reason == "Matches an explicit interest."
        assert envelope.quota.used == 0
        assert envelope.freshness.matches_current_inputs is (state_revision == 0)
        assert envelope.freshness.stale_reasons == (
            ["game_state_changed"] if state_revision else []
        )
        assert calls == [saved_run.run_id, saved_run.run_id], (
            "current and envelope boundaries each validate once; no third local parse"
        )


@pytest.mark.parametrize("corruption", ["issued_reason", "trace_digest", "trace_owner"])
async def test_envelope_reuse_retains_complete_corruption_checks(
    db_factory, saved_run, account_generations, event_run_inputs, corruption
):
    from fastapi import HTTPException

    from hyperion.models.recommendation_run import RecommendationCandidateFeature
    from hyperion.recommendation_runs import service

    async with db_factory() as session:
        row = await session.scalar(select(RecommendationRun))
        candidate = await session.scalar(select(RecommendationCandidateFeature))
        if corruption == "issued_reason":
            row.content = deepcopy(row.content)
            row.content["run"]["items"][0]["shown_reason"] = "Unsupported altered reason"
        elif corruption == "trace_digest":
            candidate.trace = {**candidate.trace, "trace_sha256": "0" * 64}
        else:
            candidate.steam_id = 202
        # Exercise real SQL reads against the hydrated identity map; never persist corruption.
        with session.no_autoflush, pytest.raises(HTTPException) as error:
            await service.build_run_response(
                session,
                101,
                saved_run,
                saved_run.as_of,
                expected_auth_generation=account_generations[101],
                input_loader=event_run_inputs,
            )
        assert error.value.status_code == 502
        assert error.value.detail == {"code": "run_contract_error"}
