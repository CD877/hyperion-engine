from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.psn import PsnConnection, PsnEvidence
from hyperion.profile.service import get_profile_snapshot
from hyperion.psn.service import disconnect, status
from hyperion.psn.worker import store_rows

NOW = datetime(2026, 10, 19, 10, tzinfo=UTC)


async def seed(factory, generations):
    async with factory.begin() as s:
        connection = PsnConnection(
            id=uuid4(), steam_id=101, auth_generation=generations[101], credentials=b"synthetic"
        )
        s.add(connection)
        s.add_all(
            [
                CatalogGame(app_id=1, name="Street Fighter 6", tags={"Fighting": 10}),
                CatalogGame(
                    app_id=1151640, name="Horizon Zero Dawn Complete Edition", tags={"RPG": 10}
                ),
                CatalogGame(app_id=3, name="Video Player", tags={"Video": 10}),
            ]
        )
        await s.flush()
        for key, name, category, seconds in [
            ("a", "Street Fighter™ 6", "ps5_native_game", 3600),
            ("b", "Street Fighter 6", "ps4_game", 1800),
            ("c", "Horizon Zero Dawn™", "ps4_game", 7200),
            ("d", "Video Player", "ps5_native_media_app", 999999),
            ("e", "A console exclusive", "ps5_native_game", 100),
        ]:
            s.add(
                PsnEvidence(
                    id=uuid4(),
                    steam_id=101,
                    auth_generation=generations[101],
                    connection_id=connection.id,
                    kind="game",
                    source_key=key,
                    data={
                        "name": name,
                        "category": category,
                        "playtime_seconds": seconds,
                        "lastPlayedDateTime": (NOW - timedelta(days=1)).isoformat(),
                    },
                    observed_at=NOW,
                )
            )
        return connection.id


async def test_playstation_history_contributes_to_profile_without_steam_rows(
    db_factory, account_generations
):
    await seed(db_factory, account_generations)
    async with db_factory.begin() as s:
        snapshot = await get_profile_snapshot(
            s, 101, NOW, expected_auth_generation=account_generations[101]
        )
        other = await get_profile_snapshot(
            s, 202, NOW, expected_auth_generation=account_generations[202]
        )
    assert {c.app_id for c in snapshot.source_contributions} == {1, 1151640}
    assert not other.source_contributions
    assert "Fighting" in snapshot.profile.genre_fingerprint
    assert "Video" not in snapshot.profile.genre_fingerprint
    assert any(e.source == "playstation_history" for e in snapshot.profile.evidence)


async def test_status_distinguishes_matched_games_from_media_and_unmatched_titles(
    db_factory, account_generations
):
    await seed(db_factory, account_generations)
    async with db_factory.begin() as s:
        result = await status(s, 101, account_generations[101])
    assert result["counts"]["game_history"] == 4
    assert result["counts"]["matched_games"] == 2
    assert result["counts"]["matched_game_records"] == 3
    assert result["counts"]["excluded_game_records"] == 1
    assert len(result["games"]) == 4
    assert [g["source_key"] for g in result["unmatched_games"]] == ["e"]
    assert {g["catalog_app_id"] for g in result["games"]} == {1, 1151640, None}


async def test_unmatched_history_remains_visible_beyond_recent_preview(
    db_factory, account_generations
):
    connection = await seed(db_factory, account_generations)
    async with db_factory.begin() as s:
        s.add_all(
            PsnEvidence(
                id=uuid4(),
                steam_id=101,
                auth_generation=account_generations[101],
                connection_id=connection,
                kind="game",
                source_key=f"new-{i}",
                data={
                    "name": "Street Fighter 6",
                    "category": "ps5_native_game",
                    "lastPlayedDateTime": NOW.isoformat(),
                },
                observed_at=NOW,
            )
            for i in range(51)
        )
    async with db_factory() as s:
        result = await status(s, 101, account_generations[101])
    assert len(result["games"]) == 50
    assert all(g["source_key"] != "e" for g in result["games"])
    assert [g["source_key"] for g in result["unmatched_games"]] == ["e"]


async def test_cached_profile_sources_expire_independently_at_request_time(
    db_factory, account_generations
):
    from hyperion.recommendation_runs.inputs import load_inputs
    from hyperion.recommender.contracts import RunContext, RunRequest

    await seed(db_factory, account_generations)
    gen = account_generations[101]
    async with db_factory.begin() as s:
        games = (
            await s.scalars(select(PsnEvidence).where(PsnEvidence.source_key.in_(["a", "b"])))
        ).all()
        for game in games:
            game.observed_at = NOW - timedelta(hours=24) + timedelta(minutes=1)
        original = await get_profile_snapshot(s, 101, NOW, expected_auth_generation=gen)
        assert all(source.recent_weight > 0 for source in original.source_contributions)
    async with db_factory.begin() as s:
        captured = await load_inputs(
            s,
            101,
            RunRequest(uuid4(), "mood", RunContext(), NOW + timedelta(minutes=2)),
            expected_auth_generation=gen,
        )
    assert captured.ranking.profile_snapshot.snapshot_id == original.snapshot_id
    sources = {
        source.app_id: source for source in captured.ranking.profile_snapshot.source_contributions
    }
    assert sources[1].recent_weight == 0
    assert sources[1151640].recent_weight > 0


async def test_private_steam_with_psn_history_gets_actionable_discovery_error(
    db_factory, account_generations
):
    import pytest
    from fastapi import HTTPException

    from hyperion.recommendation_runs.inputs import load_inputs, prepare_inputs
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    await seed(db_factory, account_generations)
    with pytest.raises(HTTPException) as error:
        await create_or_reuse_run(
            db_factory,
            101,
            RunCreate(request_id=uuid4(), mode="playstyle", scope="discovery"),
            generate_ranked_run,
            NOW,
            expected_auth_generation=account_generations[101],
            input_loader=load_inputs,
            input_preparer=prepare_inputs,
        )
    assert error.value.detail["reason_code"] == "membership_unknown"
    assert error.value.detail["suggested_scope"] == "either"


async def test_psn_write_and_disconnect_invalidate_profile_in_same_transaction(
    db_factory, account_generations
):
    connection_id = await seed(db_factory, account_generations)
    gen = account_generations[101]
    async with db_factory.begin() as s:
        before = await get_profile_snapshot(s, 101, NOW, expected_auth_generation=gen)
    async with db_factory.begin() as s:
        await store_rows(
            s,
            {"owner": 101, "generation": gen, "connection_id": connection_id},
            [
                (
                    "game",
                    "a",
                    {
                        "name": "Street Fighter 6",
                        "category": "ps5_native_game",
                        "playtime_seconds": 36000,
                    },
                )
            ],
            NOW,
        )
        assert (await s.get(UserDataVersion, 101)).ingestion_revision > before.ingestion_revision
    async with db_factory.begin() as s:
        after = await get_profile_snapshot(s, 101, NOW, expected_auth_generation=gen)
        assert after.profile_version != before.profile_version
        await disconnect(s, 101, gen)
    async with db_factory.begin() as s:
        removed = await get_profile_snapshot(s, 101, NOW, expected_auth_generation=gen)
        assert removed.profile_version != after.profile_version
        assert not removed.source_contributions
        assert not (await s.scalars(select(PsnEvidence))).all()


async def test_real_saved_runs_use_psn_then_refresh_alternatives_and_replay_once(
    db_factory, account_generations
):
    from time import monotonic

    from hyperion.ingestion.store import reconcile_library
    from hyperion.recommendation_runs.inputs import load_inputs, prepare_inputs
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    await seed(db_factory, account_generations)
    gen = account_generations[101]
    async with db_factory.begin() as s:
        await reconcile_library(s, 101, [], uuid4(), NOW, expected_auth_generation=gen)
        s.add_all(
            CatalogGame(app_id=i, name=f"RPG {i}", tags={"RPG": 10}, positive=1000 - i)
            for i in range(20, 50)
        )

    started = monotonic()

    async def save(request):
        return await create_or_reuse_run(
            db_factory,
            101,
            request,
            generate_ranked_run,
            NOW + timedelta(seconds=monotonic() - started),
            expected_auth_generation=gen,
            input_loader=load_inputs,
            input_preparer=prepare_inputs,
        )

    library = await save(RunCreate(request_id=uuid4(), mode="playstyle", scope="library"))
    assert {i.app_id for i in library.run.items} == {1, 1151640}
    assert all(i.explanation["library_sources"] == ["playstation"] for i in library.run.items)
    assert all(i.ownership_label == "Played on PlayStation" for i in library.run.items)
    original_request = RunCreate(request_id=uuid4(), mode="playstyle", scope="discovery")
    discovery = await save(original_request)
    assert all(i.app_id not in {1, 1151640} for i in discovery.run.items)
    assert any(1151640 in f["app_ids"] for i in discovery.run.items for f in i.explanation["facts"])
    refresh = RunCreate(request_id=uuid4(), mode="playstyle", scope="discovery", force_refresh=True)
    changed = await save(refresh)
    before = {i.app_id for i in discovery.run.items}
    assert changed.run.lead.app_id not in before
    assert all(i.app_id not in before for i in changed.run.alternatives)
    replay = await save(refresh)
    assert replay.run == changed.run and not replay.created
    # Recovering an earlier issued report makes that the user's current report.
    recovered = await save(original_request)
    assert recovered.run.run_id == discovery.run.run_id
    from hyperion.recommender.contracts import RunContext, RunRequest

    async with db_factory.begin() as s:
        next_inputs = await load_inputs(
            s,
            101,
            RunRequest(uuid4(), "playstyle", RunContext(), NOW, True, "discovery"),
            expected_auth_generation=gen,
        )
    assert next_inputs.ranking.previous_suggested_app_ids == before


async def test_disconnect_invalidates_reports_and_preserves_historical_records(
    db_factory, account_generations
):
    from hyperion.models.profile_snapshot import ProfileSnapshotRow
    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.recommendation_runs.inputs import load_inputs, prepare_inputs
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    gen = account_generations[101]
    async with db_factory.begin() as s:
        steam_only = await get_profile_snapshot(
            s, 202, NOW, expected_auth_generation=account_generations[202]
        )
    await seed(db_factory, account_generations)
    result = await create_or_reuse_run(
        db_factory,
        101,
        RunCreate(request_id=uuid4(), mode="playstyle", scope="library"),
        generate_ranked_run,
        NOW,
        expected_auth_generation=gen,
        input_loader=load_inputs,
        input_preparer=prepare_inputs,
    )
    async with db_factory.begin() as s:
        await disconnect(s, 101, gen)
    async with db_factory() as s:
        from hyperion.recommendation_runs.inputs import load_identity
        from hyperion.recommendation_runs.service import build_run_response

        assert await s.get(RecommendationRun, result.run.run_id) is not None
        envelope = await build_run_response(
            s, 101, result.run, NOW, expected_auth_generation=gen, identity_loader=load_identity
        )
        assert "profile_changed" in envelope.freshness.stale_reasons
        assert await s.get(ProfileSnapshotRow, steam_only.snapshot_id) is not None


async def test_concurrent_refreshes_recheck_previous_report_before_charging(
    db_factory, account_generations
):
    import asyncio
    from time import monotonic

    from hyperion.ingestion.store import reconcile_library
    from hyperion.recommendation_runs.inputs import load_inputs, prepare_inputs
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run
    from hyperion.recommender.run_adapter import generate_ranked_run

    await seed(db_factory, account_generations)
    gen = account_generations[101]
    async with db_factory.begin() as s:
        await reconcile_library(s, 101, [], uuid4(), NOW, expected_auth_generation=gen)
        s.add_all(
            CatalogGame(app_id=i, name=f"RPG {i}", tags={"RPG": 10}, positive=1000 - i)
            for i in range(20, 80)
        )
    entered, release = asyncio.Event(), asyncio.Event()
    calls = 0
    started = monotonic()

    async def slow(session, owner, request, inputs):
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            await release.wait()
        return await generate_ranked_run(session, owner, request, inputs)

    async def save(forced=False, generator=generate_ranked_run):
        return await create_or_reuse_run(
            db_factory,
            101,
            RunCreate(
                request_id=uuid4(), mode="playstyle", scope="discovery", force_refresh=forced
            ),
            generator,
            NOW + timedelta(seconds=monotonic() - started),
            expected_auth_generation=gen,
            input_loader=load_inputs,
            input_preparer=prepare_inputs,
        )

    await save()
    pending = asyncio.create_task(save(True, slow))
    await asyncio.wait_for(entered.wait(), 10)
    try:
        other = await save(True)
    finally:
        release.set()
    last = await asyncio.wait_for(pending, 10)
    assert last.run.lead.app_id not in {i.app_id for i in other.run.items}
    assert calls == 2
