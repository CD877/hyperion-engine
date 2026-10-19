"""D3 SQL regressions: immutable successful runs and account-fenced single flight."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import delete, func, select, update

from hyperion.auth.models import User
from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.profile_snapshot import ProfileSnapshotRow
from hyperion.models.recommendation_run import (
    GenerationClaim,
    RecommendationCandidateFeature,
    RecommendationImpression,
    RecommendationRequest,
    RecommendationRun,
)
from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.contracts import ProfileSnapshot
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.contracts import (
    CandidateTrace,
    GeneratedItem,
    GeneratedRun,
    RankingInputs,
)

AT = datetime(2026, 10, 15, 12, tzinfo=UTC)
FEATURE = CatalogFeatureData(730, "Synthetic Choice", (("Strategy", 5),), (), 100, 0.9, None)


@pytest.fixture
async def run_setup(db_factory, account_generations):
    from hyperion.recommendation_runs.service import CapturedInputs

    async with db_factory.begin() as session:
        session.add(CatalogGame(app_id=730, name=FEATURE.name))
        await session.flush()
        session.add(CatalogFeature(feature_hash=FEATURE.feature_hash, **FEATURE.to_payload()))
        for steam_id, generation in account_generations.items():
            profile = PlayerProfile(
                steam_id, AT, games_owned=0, profile_schema_version="evidence-v1"
            )
            session.add(
                ProfileSnapshotRow(
                    id=uuid4(),
                    steam_id=steam_id,
                    auth_generation=generation,
                    profile_version=f"profile-{steam_id}",
                    builder_version="test-builder",
                    ingestion_revision=1,
                    catalog_version="1",
                    as_of=AT,
                    profile=TypeAdapter(PlayerProfile).dump_python(profile, mode="json"),
                    provenance={},
                )
            )
            session.add(
                UserDataVersion(steam_id=steam_id, auth_generation=generation, ingestion_revision=1)
            )

    async def load(session, steam_id, request, *, expected_auth_generation):
        row = await session.scalar(
            select(ProfileSnapshotRow)
            .where(
                ProfileSnapshotRow.steam_id == steam_id,
                ProfileSnapshotRow.auth_generation == expected_auth_generation,
            )
            .order_by(ProfileSnapshotRow.ingestion_revision.desc())
            .limit(1)
        )
        if row is None:
            raise HTTPException(409, detail={"code": "sync_required"})
        versions = await session.get(UserDataVersion, steam_id)
        snapshot = ProfileSnapshot(
            row.id,
            row.profile_version,
            TypeAdapter(PlayerProfile).validate_python(row.profile),
            row.builder_version,
            row.ingestion_revision,
            row.catalog_version,
        )
        return CapturedInputs(
            RankingInputs(
                expected_auth_generation,
                snapshot,
                PreferencesOut(),
                {},
                "1",
                0,
                versions.state_revision,
                versions.feedback_revision,
                frozenset(),
                "no-dismissals",
                AT - timedelta(days=10),
                None,
                frozenset({730}),
            ),
            "test-policy1",
        )

    return load


@pytest.fixture
def generated_run():
    return GeneratedRun(
        (
            GeneratedItem(
                730,
                1,
                0.75,
                None,
                "Matches an explicit interest.",
                ("Declared interest",),
                {"strength": "limited"},
                "owned",
                "owned",
                (),
            ),
        ),
        (
            CandidateTrace(
                730,
                "owned",
                ("interest",),
                True,
                (),
                0.75,
                0.75,
                0.75,
                (),
                (),
                {"interest": 0.75},
                FEATURE.feature_hash,
            ),
        ),
        "test-policy1",
        {},
        ("Imported library is older than seven days.",),
        730,
        (),
        (730,),
        (),
        (),
        "test-sampling-seed",
    )


async def save(factory, loader, generated, generations, request=None, now=AT, generate=None):
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run

    async def fixture_generate(session, steam_id, internal_request, inputs):
        return replace(generated, sampling_seed=str(internal_request.request_id))

    return await create_or_reuse_run(
        factory,
        101,
        request or RunCreate(request_id=uuid4(), mode="playstyle"),
        generate or fixture_generate,
        now,
        expected_auth_generation=generations[101],
        input_loader=loader,
    )


async def row_count(factory, model):
    async with factory() as session:
        return await session.scalar(select(func.count()).select_from(model))


async def test_replay_cache_and_scope_are_immutable(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import get_run

    request = RunCreate(request_id=uuid4(), mode="playstyle")
    first = await save(db_factory, run_setup, generated_run, account_generations, request)
    again = await save(db_factory, run_setup, generated_run, account_generations, request)
    cached = await save(db_factory, run_setup, generated_run, account_generations)
    assert first.created and not again.created and not cached.created
    assert first.run == again.run == cached.run
    assert await row_count(db_factory, RecommendationRun) == 1
    assert await row_count(db_factory, RecommendationRequest) == 2
    with pytest.raises(HTTPException) as changed:
        await save(
            db_factory,
            run_setup,
            generated_run,
            account_generations,
            request.model_copy(update={"scope": "either"}),
        )
    assert changed.value.status_code == 409
    other = await save(
        db_factory,
        run_setup,
        generated_run,
        account_generations,
        RunCreate(request_id=uuid4(), mode="playstyle", scope="either"),
    )
    assert other.run.run_id != first.run.run_id
    async with db_factory() as session:
        restored = await get_run(
            session, 101, first.run.run_id, expected_auth_generation=account_generations[101]
        )
        hidden = await get_run(
            session, 202, first.run.run_id, expected_auth_generation=account_generations[202]
        )
    assert restored == first.run and hidden is None


@pytest.mark.parametrize("forced", [False, True])
async def test_independent_sessions_single_flight(
    db_factory, account_generations, run_setup, generated_run, forced
):
    from hyperion.recommendation_runs.schemas import RunCreate

    entered, release = asyncio.Event(), asyncio.Event()
    calls = 0

    async def generate(session, steam_id, request, inputs):
        nonlocal calls
        calls += 1
        assert await row_count(db_factory, GenerationClaim) == 1
        entered.set()
        await release.wait()
        return generated_run

    first_request = RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=forced)
    second_request = (
        first_request if forced else first_request.model_copy(update={"request_id": uuid4()})
    )
    first = asyncio.create_task(
        save(
            db_factory,
            run_setup,
            generated_run,
            account_generations,
            first_request,
            generate=generate,
        )
    )
    await asyncio.wait_for(entered.wait(), 3)
    second = asyncio.create_task(
        save(
            db_factory,
            run_setup,
            generated_run,
            account_generations,
            second_request,
            generate=generate,
        )
    )
    await asyncio.sleep(0.15)
    release.set()
    results = await asyncio.gather(first, second)
    assert calls == 1
    assert results[0].run == results[1].run
    assert sorted(result.created for result in results) == [False, True]
    assert await row_count(db_factory, RecommendationRun) == 1


async def test_input_correction_retries_once_without_holding_user_lock(
    db_factory, account_generations, run_setup, generated_run
):
    calls = 0

    async def generate(session, steam_id, request, inputs):
        nonlocal calls
        calls += 1
        if calls == 1:
            async with db_factory.begin() as other:
                await asyncio.wait_for(
                    other.execute(select(User).where(User.steam_id == 101).with_for_update()), 1
                )
                await other.execute(
                    update(UserDataVersion)
                    .where(UserDataVersion.steam_id == 101)
                    .values(state_revision=1)
                )
        return generated_run

    result = await save(
        db_factory, run_setup, generated_run, account_generations, generate=generate
    )
    assert result.run.versions.state_revision == 1
    assert calls == 2
    assert await row_count(db_factory, RecommendationRun) == 1


async def test_repeated_input_conflict_is_409_free(
    db_factory, account_generations, run_setup, generated_run
):
    async def generate(session, steam_id, request, inputs):
        async with db_factory.begin() as other:
            await other.execute(
                update(UserDataVersion)
                .where(UserDataVersion.steam_id == 101)
                .values(state_revision=UserDataVersion.state_revision + 1)
            )
        return generated_run

    with pytest.raises(HTTPException) as conflict:
        await save(db_factory, run_setup, generated_run, account_generations, generate=generate)
    assert conflict.value.status_code == 409
    assert conflict.value.detail["code"] == "inputs_changed"
    assert await row_count(db_factory, RecommendationRun) == 0


async def test_erased_generation_cannot_finish_or_recreate(
    db_factory, account_generations, run_setup, generated_run
):
    async def generate(session, steam_id, request, inputs):
        async with db_factory.begin() as other:
            await other.execute(delete(User).where(User.steam_id == 101))
            other.add(User(steam_id=101))
        return generated_run

    with pytest.raises(HTTPException) as old:
        await save(db_factory, run_setup, generated_run, account_generations, generate=generate)
    assert old.value.status_code == 401
    assert await row_count(db_factory, RecommendationRun) == 0


async def test_cancelled_generator_releases_claim_without_charge(
    db_factory, account_generations, run_setup, generated_run
):
    entered = asyncio.Event()

    async def generate(session, steam_id, request, inputs):
        entered.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(
        save(db_factory, run_setup, generated_run, account_generations, generate=generate)
    )
    await asyncio.wait_for(entered.wait(), 3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await row_count(db_factory, RecommendationRun) == 0
    async with db_factory() as session:
        assert await session.scalar(select(GenerationClaim.status)) == "failed"
    recovered = await save(db_factory, run_setup, generated_run, account_generations)
    assert recovered.created


async def test_shared_feature_references_and_exact_impressions(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import get_owned_impression

    first = await save(db_factory, run_setup, generated_run, account_generations)
    second = await save(
        db_factory,
        run_setup,
        generated_run,
        account_generations,
        RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True),
    )
    assert first.run.items[0].impression_id != second.run.items[0].impression_id
    assert await row_count(db_factory, CatalogFeature) == 1
    assert await row_count(db_factory, RecommendationCandidateFeature) == 2
    async with db_factory() as session:
        item = await get_owned_impression(
            session,
            101,
            first.run.run_id,
            first.run.items[0].impression_id,
            expected_auth_generation=account_generations[101],
        )
        assert item.shown_reason == "Matches an explicit interest."
        assert item.position == 1
        assert (
            await get_owned_impression(
                session,
                202,
                first.run.run_id,
                item.id,
                expected_auth_generation=account_generations[202],
            )
            is None
        )


@pytest.mark.parametrize("malformed", ["nan", "notes", "missing_feature", "wrong_scope", "huge"])
async def test_invalid_generator_contract_is_sanitized_and_not_saved(
    db_factory, account_generations, run_setup, generated_run, malformed
):
    if malformed == "nan":
        generated_run = replace(
            generated_run, items=(replace(generated_run.items[0], score=float("nan")),)
        )
    elif malformed == "notes":
        generated_run = replace(generated_run, notes=("x" * 501,))
    elif malformed == "missing_feature":
        generated_run = replace(
            generated_run,
            candidate_snapshot=(
                replace(generated_run.candidate_snapshot[0], feature_hash="a" * 64),
            ),
        )
    elif malformed == "wrong_scope":
        generated_run = replace(
            generated_run,
            items=(replace(generated_run.items[0], pool="unowned"),),
            owned_app_ids=(),
            discovery_app_ids=(730,),
        )
    else:
        generated_run = replace(
            generated_run,
            items=(
                replace(generated_run.items[0], explanation={"too_large": "x" * (4 * 1024 * 1024)}),
            ),
        )
    with pytest.raises(HTTPException) as invalid:
        await save(db_factory, run_setup, generated_run, account_generations)
    assert invalid.value.status_code == 502
    assert invalid.value.detail == {"code": "run_contract_error"}
    assert await row_count(db_factory, RecommendationRun) == 0
    assert await row_count(db_factory, RecommendationImpression) == 0


async def test_expired_claim_recovery_fences_old_worker(
    db_factory, account_generations, run_setup, generated_run
):
    started, finish = asyncio.Event(), asyncio.Event()

    async def old_generate(session, steam_id, request, inputs):
        started.set()
        await finish.wait()
        return generated_run

    old = asyncio.create_task(
        save(db_factory, run_setup, generated_run, account_generations, generate=old_generate)
    )
    await asyncio.wait_for(started.wait(), 3)
    async with db_factory.begin() as session:
        await session.execute(update(GenerationClaim).values(lease_until=AT - timedelta(seconds=1)))
    replacement = await save(db_factory, run_setup, generated_run, account_generations)
    finish.set()
    with pytest.raises(HTTPException) as fenced:
        await old
    assert fenced.value.detail["code"] == "generation_busy"
    assert replacement.created and await row_count(db_factory, RecommendationRun) == 1
    async with db_factory() as session:
        claim = await session.scalar(select(GenerationClaim))
        assert claim.attempt_count == 2 and claim.run_id == replacement.run.run_id


async def test_busy_timeout_is_retryable_free_and_does_not_steal_lease(
    db_factory, account_generations, run_setup, generated_run, monkeypatch
):
    from hyperion.recommendation_runs import service

    monkeypatch.setattr(service, "WAIT_SECONDS", 0.1)
    started, finish = asyncio.Event(), asyncio.Event()

    async def generate(session, steam_id, request, inputs):
        started.set()
        await finish.wait()
        return generated_run

    task = asyncio.create_task(
        save(db_factory, run_setup, generated_run, account_generations, generate=generate)
    )
    await asyncio.wait_for(started.wait(), 3)
    with pytest.raises(HTTPException) as busy:
        await save(db_factory, run_setup, generated_run, account_generations)
    assert busy.value.status_code == 503
    assert busy.value.detail == {
        "code": "generation_busy",
        "retryable": True,
        "retry_after_seconds": 2,
    }
    assert await row_count(db_factory, RecommendationRun) == 0
    finish.set()
    await task


async def test_lease_renews_during_expensive_work(
    db_factory, account_generations, run_setup, generated_run, monkeypatch
):
    from hyperion.recommendation_runs import service

    monkeypatch.setattr(service, "LEASE_SECONDS", 0.5)
    monkeypatch.setattr(service, "HEARTBEAT_SECONDS", 0.1)

    async def generate(session, steam_id, request, inputs):
        await asyncio.sleep(0.7)
        return generated_run

    result = await save(
        db_factory, run_setup, generated_run, account_generations, generate=generate
    )
    assert result.created
    async with db_factory() as session:
        claim = await session.scalar(select(GenerationClaim))
        assert claim.attempt_count == 1 and claim.status == "succeeded"
        assert claim.lease_until > AT + timedelta(seconds=0.8)


async def test_read_rejects_changed_issued_evidence(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.recommendation_runs.repository import ContractError, read_content

    result = await save(db_factory, run_setup, generated_run, account_generations)
    async with db_factory() as session:
        row = await session.get(RecommendationRun, result.run.run_id)
        session.expunge(row)
    # DB triggers already prevent updates. Exercise the deserialize boundary on
    # a detached loaded value, without disabling those production safeguards.
    row.content = {**row.content, "run": {**row.content["run"], "notes": ["Changed note"]}}
    with pytest.raises(ContractError):
        read_content(row)


async def test_dismissal_expiring_during_generation_rechecks_current_time(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.recommendation_runs.service import build_run_response

    calls = 0

    async def load(session, steam_id, request, *, expected_auth_generation):
        captured = await run_setup(
            session, steam_id, request, expected_auth_generation=expected_auth_generation
        )
        digest = "active" if request.as_of < AT + timedelta(seconds=0.2) else "expired"
        return replace(captured, ranking=replace(captured.ranking, active_dismissal_digest=digest))

    async def generate(session, steam_id, request, inputs):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(0.3)
        return generated_run

    result = await save(db_factory, load, generated_run, account_generations, generate=generate)
    assert calls == 2
    async with db_factory() as session:
        response = await build_run_response(
            session,
            101,
            result.run,
            AT + timedelta(seconds=1),
            expected_auth_generation=account_generations[101],
            input_loader=load,
        )
        assert response.freshness.matches_current_inputs


async def test_wrong_generation_reads_and_missing_profile_are_fenced(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import get_current_run, get_owned_impression, get_run

    result = await save(db_factory, run_setup, generated_run, account_generations)
    bad_generation = uuid4()
    async with db_factory() as session:
        for operation in (
            get_run(session, 101, result.run.run_id, expected_auth_generation=bad_generation),
            get_current_run(session, 101, expected_auth_generation=bad_generation),
            get_owned_impression(
                session,
                101,
                result.run.run_id,
                result.run.items[0].impression_id,
                expected_auth_generation=bad_generation,
            ),
        ):
            with pytest.raises(HTTPException) as rejected:
                await operation
            assert rejected.value.status_code == 401

    async def missing(session, steam_id, request, *, expected_auth_generation):
        raise HTTPException(409, detail={"code": "sync_required"})

    with pytest.raises(HTTPException) as required:
        await save(
            db_factory,
            missing,
            generated_run,
            account_generations,
            request=RunCreate(request_id=uuid4(), mode="similar"),
        )
    assert required.value.status_code == 409
    assert required.value.detail["code"] == "sync_required"


async def test_generator_public_feature_transaction_commits_before_private_fk(
    db_factory, account_generations, run_setup, generated_run
):
    from sqlalchemy.dialects.postgresql import insert

    feature = replace(FEATURE, name="New immutable public name")

    async def generate(session, steam_id, request, inputs):
        await session.execute(
            insert(CatalogFeature)
            .values(feature_hash=feature.feature_hash, **feature.to_payload())
            .on_conflict_do_nothing()
        )
        return replace(
            generated_run,
            candidate_snapshot=(
                replace(generated_run.candidate_snapshot[0], feature_hash=feature.feature_hash),
            ),
        )

    result = await save(
        db_factory, run_setup, generated_run, account_generations, generate=generate
    )
    assert result.run.items[0].name == "New immutable public name"
    assert await row_count(db_factory, CatalogFeature) == 2
    assert await row_count(db_factory, RecommendationRun) == 1


@pytest.mark.parametrize("failure", ["generator", "empty", "erased"])
async def test_public_cache_transaction_never_charges_failed_private_run(
    db_factory, account_generations, run_setup, generated_run, failure
):
    feature = replace(FEATURE, name="Public feature for failure race")

    async def generate(session, steam_id, request, inputs):
        session.add(CatalogFeature(feature_hash=feature.feature_hash, **feature.to_payload()))
        await session.flush()
        if failure == "generator":
            raise RuntimeError("generator failed")
        if failure == "empty":
            return replace(
                generated_run, items=(), candidate_snapshot=(), lead_app_id=None, owned_app_ids=()
            )
        async with db_factory.begin() as other:
            await other.execute(delete(User).where(User.steam_id == 101))
        return replace(
            generated_run,
            candidate_snapshot=(
                replace(generated_run.candidate_snapshot[0], feature_hash=feature.feature_hash),
            ),
        )

    with pytest.raises(RuntimeError if failure == "generator" else HTTPException):
        await save(db_factory, run_setup, generated_run, account_generations, generate=generate)
    assert await row_count(db_factory, RecommendationRun) == 0
    assert await row_count(db_factory, CatalogFeature) == (2 if failure == "erased" else 1)


@pytest.mark.parametrize("operation", ["orm", "sql", "early_commit"])
async def test_generator_cannot_write_private_rows_or_commit_early(
    db_factory, account_generations, run_setup, generated_run, operation
):
    from sqlalchemy import insert

    async def generate(session, steam_id, request, inputs):
        if operation == "orm":
            session.add(User(steam_id=303))
            await session.flush()
        elif operation == "sql":
            await session.execute(insert(User).values(steam_id=303))
        else:
            await session.commit()
        return generated_run

    with pytest.raises(HTTPException) as blocked:
        await save(db_factory, run_setup, generated_run, account_generations, generate=generate)
    assert blocked.value.status_code == 502
    assert await row_count(db_factory, User) == 2
    assert await row_count(db_factory, RecommendationRun) == 0


async def test_waiting_for_final_user_lock_rechecks_midnight(
    db_factory, account_generations, run_setup, generated_run
):
    calls = 0
    entered, release = asyncio.Event(), asyncio.Event()
    at = AT.replace(hour=23, minute=59, second=59, microsecond=800000)

    async def generate(session, steam_id, request, inputs):
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            await release.wait()
        return generated_run

    task = asyncio.create_task(
        save(db_factory, run_setup, generated_run, account_generations, now=at, generate=generate)
    )
    await asyncio.wait_for(entered.wait(), 3)
    async with db_factory.begin() as locker:
        await locker.execute(select(User).where(User.steam_id == 101).with_for_update())
        release.set()
        await asyncio.sleep(0.4)
    result = await task
    assert calls == 2
    assert result.run.as_of.date() == (AT + timedelta(days=1)).date()


async def test_zero_observation_explicit_either_preserves_unknown_ownership(
    db_factory, account_generations, run_setup, generated_run
):
    from hyperion.recommendation_runs.schemas import RunCreate

    async def loader(session, steam_id, request, *, expected_auth_generation):
        captured = await run_setup(
            session, steam_id, request, expected_auth_generation=expected_auth_generation
        )
        return replace(
            captured,
            ranking=replace(captured.ranking, current_owned_app_ids=None, library_synced_at=None),
        )

    generated_run = replace(
        generated_run,
        items=(replace(generated_run.items[0], pool="unknown", section="unknown"),),
        candidate_snapshot=(replace(generated_run.candidate_snapshot[0], pool="unknown"),),
        owned_app_ids=(),
        unknown_app_ids=(730,),
    )
    result = await save(
        db_factory,
        loader,
        generated_run,
        account_generations,
        RunCreate(request_id=uuid4(), mode="playstyle", scope="either"),
    )
    assert result.run.unknown[0].ownership_label == "Library membership unknown"
    assert result.run.owned == result.run.discovery == []


@pytest.mark.parametrize("boundary", ["midnight", "dismissal"])
async def test_new_cached_request_refreshes_time_after_prepare_lock(
    db_factory, account_generations, run_setup, generated_run, monkeypatch, boundary
):
    from hyperion.recommendation_runs import service
    from hyperion.recommendation_runs.schemas import RunCreate

    elapsed = 0.0
    monkeypatch.setattr(service, "monotonic", lambda: elapsed)
    before = AT.replace(
        hour=23 if boundary == "midnight" else 12, minute=59, second=59, microsecond=500000
    )
    after = before + timedelta(seconds=1)
    entered = asyncio.Event()
    generated_requests = []

    async def loader(session, steam_id, request, *, expected_auth_generation):
        captured = await run_setup(
            session, steam_id, request, expected_auth_generation=expected_auth_generation
        )
        if boundary == "dismissal":
            digest = "active" if request.as_of < after else "expired"
            captured = replace(
                captured, ranking=replace(captured.ranking, active_dismissal_digest=digest)
            )
        return captured

    async def generate(session, steam_id, request, inputs):
        generated_requests.append(request)
        return generated_run

    old_request = RunCreate(request_id=uuid4(), mode="playstyle")
    old = await save(
        db_factory,
        loader,
        generated_run,
        account_generations,
        old_request,
        now=before,
        generate=generate,
    )
    original_account = service._account

    async def observed_account(*args, **kwargs):
        entered.set()
        await original_account(*args, **kwargs)

    monkeypatch.setattr(service, "_account", observed_account)
    task = None
    try:
        async with db_factory.begin() as locker:
            await locker.execute(select(User).where(User.steam_id == 101).with_for_update())
            task = asyncio.create_task(
                save(
                    db_factory,
                    loader,
                    generated_run,
                    account_generations,
                    now=before,
                    generate=generate,
                )
            )
            await asyncio.wait_for(entered.wait(), 2)
            elapsed = 1.0
        new = await asyncio.wait_for(task, 3)
        assert new.created and new.run.run_id != old.run.run_id
        assert generated_requests[-1].as_of == after == new.run.as_of
        async with db_factory() as session:
            live = await service.build_run_response(
                session,
                101,
                new.run,
                after,
                expected_auth_generation=account_generations[101],
                input_loader=loader,
            )
        assert live.freshness.matches_current_inputs and live.quota.used == 0
        # Intentional same-ID historical replay remains unchanged after the boundary.
        replay = await save(
            db_factory,
            loader,
            generated_run,
            account_generations,
            old_request,
            now=after,
            generate=generate,
        )
        assert not replay.created and replay.run == old.run
        assert len(generated_requests) == 2
    finally:
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("boundary", ["midnight", "dismissal"])
async def test_each_claim_poll_refreshes_request_and_preserves_claimed_as_of(
    db_factory, account_generations, run_setup, generated_run, monkeypatch, boundary
):
    from hyperion.recommendation_runs import service

    elapsed = 0.0
    monkeypatch.setattr(service, "monotonic", lambda: elapsed)
    before = AT.replace(
        hour=23 if boundary == "midnight" else 12, minute=59, second=59, microsecond=500000
    )
    after = before + timedelta(seconds=1)
    generating, release, waiting, refreshed_capture = (asyncio.Event() for _ in range(4))
    later_captures, generated_requests = [], []

    async def loader(session, steam_id, request, *, expected_auth_generation):
        captured = await run_setup(
            session, steam_id, request, expected_auth_generation=expected_auth_generation
        )
        if elapsed:
            later_captures.append(request.as_of)
            refreshed_capture.set()
        if boundary == "dismissal":
            captured = replace(
                captured,
                ranking=replace(
                    captured.ranking,
                    active_dismissal_digest="active" if request.as_of < after else "expired",
                ),
            )
        return captured

    async def generate(session, steam_id, request, inputs):
        generated_requests.append(request)
        if len(generated_requests) == 1:
            generating.set()
            await release.wait()
        return generated_run

    original_prepare = service._prepare

    async def observed_prepare(*args, **kwargs):
        prepared = await original_prepare(*args, **kwargs)
        if not isinstance(prepared, service.RunResult) and prepared[-1] is None:
            waiting.set()
        return prepared

    monkeypatch.setattr(service, "_prepare", observed_prepare)
    first = asyncio.create_task(
        save(db_factory, loader, generated_run, account_generations, now=before, generate=generate)
    )
    second = None
    try:
        await asyncio.wait_for(generating.wait(), 2)
        second = asyncio.create_task(
            save(
                db_factory,
                loader,
                generated_run,
                account_generations,
                now=before,
                generate=generate,
            )
        )
        await asyncio.wait_for(waiting.wait(), 2)
        elapsed = 1.0
        await asyncio.wait_for(refreshed_capture.wait(), 2)
        assert later_captures[0] == after
        new = await asyncio.wait_for(second, 3)
        assert new.created and new.run.as_of == after
        assert generated_requests[-1].as_of == after
        async with db_factory() as session:
            live = await service.build_run_response(
                session,
                101,
                new.run,
                after,
                expected_auth_generation=account_generations[101],
                input_loader=loader,
            )
        assert live.freshness.matches_current_inputs and live.quota.used == 0
        release.set()
        recovered = await asyncio.wait_for(first, 3)
        assert recovered.run == new.run and not recovered.created
        assert len(generated_requests) == 2
    finally:
        release.set()
        tasks = [task for task in (first, second) if task is not None]
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def test_finalization_rechecks_uncertain_connected_membership(
    db_factory, account_generations, run_setup, generated_run
):
    uncertain = frozenset()
    calls = 0

    async def load(*args, **kwargs):
        captured = await run_setup(*args, **kwargs)
        return replace(captured, ranking=replace(captured.ranking, uncertain_app_ids=uncertain))

    async def generate(session, steam_id, request, inputs):
        nonlocal uncertain, calls
        calls += 1
        uncertain = frozenset({999})
        return generated_run

    await save(db_factory, load, generated_run, account_generations, generate=generate)
    assert calls == 2
    assert await row_count(db_factory, RecommendationRun) == 1
