"""Legacy local consumers project the same immutable, generation-bound saved run."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import delete, func, select

from hyperion.auth.models import User
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.library_membership import CurrentLibraryMembership, LibraryMembershipSnapshot
from hyperion.models.owned_game import OwnedGame
from hyperion.models.recommendation_run import RecommendationRun
from hyperion.preferences.contracts import UserGameState
from hyperion.preferences.service import replace_game_state, replace_preferences
from hyperion.recommendation_runs import inputs, repository, service
from hyperion.recommendation_runs.schemas import RunCreate
from hyperion.recommender.run_adapter import generate_ranked_run

AT = datetime(2026, 10, 16, 12, tzinfo=UTC)


@pytest.fixture
async def catalog(db_factory, account_generations):
    generation = account_generations[101]
    async with db_factory.begin() as db:
        db.add_all(
            [
                CatalogGame(
                    app_id=app, name=f"Synthetic {app}", tags={tag: 10}, positive=100, negative=0
                )
                for app, tag in [(1, "JRPG"), (2, "RTS")]
                + [(i, "JRPG" if i % 2 == 0 else "RTS") for i in range(10, 26)]
                + [(i, "JRPG" if i % 2 == 0 else "RTS") for i in range(30, 38)]
            ]
        )
        await db.flush()
        snapshot = LibraryMembershipSnapshot(
            id=uuid4(),
            steam_id=101,
            auth_generation=generation,
            revision=1,
            complete=True,
            include_played_free_games=True,
            game_count=18,
            source_job_id=uuid4(),
            observed_at=AT,
        )
        db.add(snapshot)
        await db.flush()
        for app in [1, 2, *range(10, 26)]:
            db.add(
                CurrentLibraryMembership(
                    steam_id=101,
                    auth_generation=generation,
                    app_id=app,
                    present=True,
                    revision=1,
                    last_seen_snapshot_id=snapshot.id,
                    reconciled_snapshot_id=snapshot.id,
                )
            )
        db.add_all([OwnedGame(steam_id=101, app_id=app, playtime_forever=600) for app in [1, 2]])
        for app in [1, 2]:
            await replace_game_state(
                db,
                101,
                app,
                0,
                UserGameState(app, status="completed"),
                expected_auth_generation=generation,
            )
        await replace_preferences(
            db, 101, 0, {"jrpg": 2.0, "rts": 0.25}, expected_auth_generation=generation
        )
    return generation


async def save(factory, generation, *, mode="playstyle", scope="either"):
    return await service.create_or_reuse_run(
        factory,
        101,
        RunCreate(request_id=uuid4(), mode=mode, scope=scope),
        generate_ranked_run,
        AT,
        expected_auth_generation=generation,
        input_loader=inputs.load_inputs,
        input_preparer=inputs.prepare_inputs,
    )


async def views(factory, generation, result, *, mode="playstyle", scope="either"):
    from hyperion.decision.service import build_decision_report
    from hyperion.recommender.engine import run_recommendation

    async with factory() as db:
        recs = await run_recommendation(
            db,
            101,
            mode,
            limit=20,
            expected_auth_generation=generation,
            run_id=result.run.run_id,
            scope=scope,
        )
        sections, items, notes, source_mode = await build_decision_report(
            db,
            101,
            mode,
            limit_per_section=20,
            expected_auth_generation=generation,
            run_id=result.run.run_id,
            scope=scope,
        )
        assert source_mode == mode and notes == result.run.notes
        assert {i.app_id for s in sections for i in s.items} == {i.app_id for i in items}
        return recs, items


@pytest.mark.parametrize("mode", ["similar", "playstyle", "mood"])
async def test_limits_project_same_saved_trace_and_mutable_catalog_cannot_change_facts(
    db_factory,
    catalog,
    mode,
):
    from hyperion.recommender.engine import run_recommendation

    result = await save(db_factory, catalog, mode=mode)
    recs, decisions = await views(db_factory, catalog, result, mode=mode)
    assert recs and decisions
    async with db_factory() as db:
        short = await run_recommendation(
            db,
            101,
            mode,
            limit=5,
            run_id=result.run.run_id,
            expected_auth_generation=catalog,
            scope="either",
        )
        row = await repository.find_run(db, 101, catalog, result.run.run_id)
        stored = await repository.read_saved_content(db, row)
    assert short == recs[:5]
    trace_by_id = {t.app_id: t for t in stored.generated.candidate_snapshot}
    canonical = {i.app_id: i for i in stored.generated.items}
    decision_by_id = {i.app_id: i for i in decisions}
    for rec in recs:
        item = canonical[rec["app_id"]]
        trace = trace_by_id[item.app_id]
        decision = decision_by_id[item.app_id]
        assert rec["score"] == decision.score == item.score == trace.adjusted_score
        assert (
            rec["explanation"]
            == TypeAdapter(type(item)).dump_python(item, mode="json")["explanation"]
        )
        assert decision.why_this_fits == item.shown_reason
        assert decision.evidence_tags == list(item.reasons) == rec["reasons"]
        assert trace.eligible and trace.exclusion_codes == () and trace.evidence_refs
        assert trace.adjustments  # Real persisted declarations are applied before both views.
    async with db_factory.begin() as db:
        game = await db.get(CatalogGame, recs[0]["app_id"])
        game.name, game.tags = "Changed mutable name", {"Other": 99}
    assert await views(db_factory, catalog, result, mode=mode) == (recs, decisions)


async def test_persisted_corrections_change_both_views_for_free_and_remove_rejected_support(
    db_factory,
    catalog,
):
    before = await save(db_factory, catalog)
    first, first_decisions = await views(db_factory, catalog, before)
    assert first[0]["app_id"] % 2 == 0
    async with db_factory.begin() as db:
        await replace_preferences(
            db, 101, 1, {"jrpg": 0.25, "rts": 2.0}, expected_auth_generation=catalog
        )
        await replace_game_state(
            db,
            101,
            1,
            1,
            UserGameState(1, status="completed", enjoyment="not_for_me"),
            expected_auth_generation=catalog,
        )
        await replace_game_state(
            db,
            101,
            first[0]["app_id"],
            0,
            UserGameState(first[0]["app_id"], excluded=True),
            expected_auth_generation=catalog,
        )
    after = await save(db_factory, catalog)
    recs, decisions = await views(db_factory, catalog, after)
    assert after.run.run_id != before.run.run_id
    assert recs[0]["app_id"] % 2 == 1 and decisions[0].app_id == recs[0]["app_id"]
    assert first[0]["app_id"] not in {r["app_id"] for r in recs}
    async with db_factory() as db:
        row = await repository.find_run(db, 101, catalog, after.run.run_id)
        stored = await repository.read_saved_content(db, row)
        from hyperion.profile.service import get_current_profile_snapshot

        current = await get_current_profile_snapshot(db, 101, AT, expected_auth_generation=catalog)
        assert {1, 2} <= {s.app_id for s in current.snapshot.source_contributions}
        for trace in stored.generated.candidate_snapshot:
            for ref in trace.evidence_refs:
                if ref.source == "observed_play":
                    assert 1 not in ref.app_ids
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 2
        assert (
            await db.scalar(
                select(func.count())
                .select_from(RecommendationRun)
                .where(RecommendationRun.force_refresh.is_(True))
            )
            == 0
        )
    assert await views(db_factory, catalog, before) == (first, first_decisions)


@pytest.mark.parametrize("adapter", ["recommendation", "decision"])
@pytest.mark.parametrize("selection", ["mode", "scope"])
async def test_saved_selection_cannot_be_relabelled(db_factory, catalog, selection, adapter):
    result = await save(db_factory, catalog)
    kwargs = {"mode": "similar"} if selection == "mode" else {"scope": "library"}
    with pytest.raises(ValueError, match="saved selection"):
        await adapter_read(adapter, db_factory, catalog, result, **kwargs)


@pytest.mark.parametrize("adapter", ["recommendation", "decision"])
async def test_late_old_adapter_and_same_identity_replacement_cannot_read_erased_run(
    db_factory,
    catalog,
    adapter,
):
    result = await save(db_factory, catalog)
    async with db_factory.begin() as db:
        await db.execute(delete(User).where(User.steam_id == 101))
        new = User(steam_id=101)
        db.add(new)
        await db.flush()
        replacement = new.auth_generation
    assert replacement != catalog
    for generation, status in [(catalog, 401), (replacement, 404)]:
        with pytest.raises(HTTPException) as caught:
            await adapter_read(adapter, db_factory, generation, result)
        assert caught.value.status_code == status


@pytest.mark.parametrize("mode", ["similar", "playstyle", "mood"])
async def test_repository_generator_has_exact_sql_policy_reason_seed_and_owner_parity(
    db_factory,
    catalog,
    monkeypatch,
    mode,
):
    from hyperion.catalog import encoder
    from hyperion.recommender import channels
    from hyperion.recommender.contracts import RunContext, RunRequest
    from hyperion.recommender.retrieval import SQLCandidateRepository
    from hyperion.recommender.run_adapter import generate_ranked_run_from_repository
    from hyperion.recommender.tag_idf import get_tag_idf

    monkeypatch.setattr(encoder, "verified_encoder_version", lambda: None)
    monkeypatch.setattr(channels, "perf_counter", lambda: 0.0)
    # Preparation uses the real loader/build, outside generation exactly as D3 does.
    await inputs.prepare_inputs(db_factory, 101, AT, expected_auth_generation=catalog)
    request = RunRequest(uuid4(), mode, RunContext(), AT, scope="either")
    async with db_factory.begin() as db:
        captured = await inputs.load_inputs(db, 101, request, expected_auth_generation=catalog)
        repo = SQLCandidateRepository(db, captured.ranking, request, None)
        idf = await get_tag_idf(db)
        offline = await generate_ranked_run_from_repository(
            repo, 101, request, captured.ranking, expected_encoder_version=None, tag_idf=idf
        )
        sql = await generate_ranked_run(db, 101, request, captured.ranking)
        assert offline == sql
        assert offline.items and offline.sampling_seed
        with pytest.raises(ValueError, match="owner mismatch"):
            await generate_ranked_run_from_repository(
                repo, 202, request, captured.ranking, expected_encoder_version=None, tag_idf=idf
            )


async def test_all_excluded_cannot_generate_or_charge_through_legacy_local_path(
    db_factory, catalog
):
    async with db_factory.begin() as db:
        for app in [*range(10, 26), *range(30, 38)]:
            await replace_game_state(
                db, 101, app, 0, UserGameState(app, excluded=True), expected_auth_generation=catalog
            )
    with pytest.raises(HTTPException) as empty:
        await save(db_factory, catalog)
    assert empty.value.status_code == 409
    assert empty.value.detail["code"] == "no_eligible_candidates"
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 0


async def adapter_read(adapter, factory, generation, result, *, mode="playstyle", scope="either"):
    from hyperion.decision.service import build_decision_report
    from hyperion.recommender.engine import run_recommendation

    async with factory() as db:
        if adapter == "recommendation":
            return await run_recommendation(
                db,
                101,
                mode,
                expected_auth_generation=generation,
                run_id=result.run.run_id,
                scope=scope,
            )
        return await build_decision_report(
            db,
            101,
            mode,
            expected_auth_generation=generation,
            run_id=result.run.run_id,
            scope=scope,
        )


async def test_preview_cli_creates_through_canonical_service_and_reads_without_charging(
    db_factory,
    catalog,
    monkeypatch,
    capsys,
):
    import runpy
    from pathlib import Path

    from hyperion import db as database

    monkeypatch.setattr(database, "get_sessionmaker", lambda: db_factory)
    cli = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "scripts/preview_decision_report.py")
    )
    await cli["main"](101, catalog, scope="either")
    assert "Decision Report" in capsys.readouterr().out
    async with db_factory() as db:
        row = await db.scalar(select(RecommendationRun))
        assert row is not None and row.auth_generation == catalog and not row.force_refresh
        run_id = row.id
    await cli["main"](101, catalog, scope="either", run_id=run_id)
    assert str(run_id) in capsys.readouterr().out
    async with db_factory() as db:
        assert await db.scalar(select(func.count()).select_from(RecommendationRun)) == 1
        assert (
            await db.scalar(
                select(func.count())
                .select_from(RecommendationRun)
                .where(RecommendationRun.force_refresh.is_(True))
            )
            == 0
        )
