"""Lossless candidate reference storage, mixed historical rows and export."""

import json
from uuid import uuid4

import pytest
from pydantic import TypeAdapter
from sqlalchemy import select

from hyperion.catalog.feature_contracts import canonical_json
from hyperion.models.recommendation_run import RecommendationCandidateFeature, RecommendationRun
from hyperion.recommendation_runs import repository as repo
from hyperion.recommender.contracts import CandidateTrace


async def test_reference_storage_preserves_canonical_trace_and_complete_export(
    db_factory, account_generations, saved_run
):
    from hyperion.privacy.service import export_user_data

    async with db_factory() as db:
        row = await db.scalar(select(RecommendationRun))
        candidate = await db.scalar(select(RecommendationCandidateFeature))
        original = row.content["generated"]["candidate_snapshot"][0]
        assert candidate.trace.get("schema_version") == "candidate-trace-ref-v1"
        assert "evidence_refs" not in candidate.trace
        assert (
            repo.resolve_candidate_trace(row, candidate)
            == repo.read_content(row).generated.candidate_snapshot[0]
        )
        assert len(canonical_json(candidate.trace)) < len(canonical_json(original))
    async with export_user_data(
        db_factory, 101, expected_auth_generation=account_generations[101]
    ) as stream:
        payload = json.loads(b"".join([part async for part in stream]))
    assert payload["recommendation_candidate_features"][0]["trace"] == original
    assert len(payload["catalog_features"]) == 1
    assert (
        payload["recommendation_runs"][0]["content"]["generated"]["candidate_snapshot"][0]
        == original
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("run_id", str(uuid4())),
        ("position", 2),
        ("app_id", 999),
        ("feature_hash", "0" * 64),
        ("trace_sha256", "0" * 64),
        ("schema_version", "candidate-trace-ref-v99"),
        ("extra", "unexpected"),
    ],
)
async def test_corrupt_reference_rejected(db_factory, saved_run, field, value):
    async with db_factory() as db:
        row = await db.scalar(select(RecommendationRun))
        candidate = await db.scalar(select(RecommendationCandidateFeature))
        assert hasattr(repo, "resolve_candidate_trace"), "checked trace reader missing"
        db.expunge(candidate)
        candidate.trace = {**candidate.trace, field: value}
        with pytest.raises(ValueError):
            repo.resolve_candidate_trace(row, candidate)


async def test_old_full_trace_strictly_matches_owner_position_and_canonical_content(
    db_factory, saved_run
):
    async with db_factory() as db:
        row = await db.scalar(select(RecommendationRun))
        candidate = await db.scalar(select(RecommendationCandidateFeature))
        assert hasattr(repo, "resolve_candidate_trace"), "checked trace reader missing"
        expected = repo.read_content(row).generated.candidate_snapshot[0]
        db.expunge(candidate)
        candidate.trace = TypeAdapter(CandidateTrace).dump_python(expected, mode="json")
        assert repo.resolve_candidate_trace(row, candidate) == expected
        candidate.trace = {**candidate.trace, "base_score": 0.123}
        with pytest.raises(ValueError):
            repo.resolve_candidate_trace(row, candidate)
        candidate.trace = TypeAdapter(CandidateTrace).dump_python(expected, mode="json")
        candidate.steam_id = 202
        with pytest.raises(ValueError):
            repo.resolve_candidate_trace(row, candidate)


async def test_mixed_old_and_new_rows_export_full_evidence_and_keep_public_fk(
    db_factory, account_generations, saved_run_factory, monkeypatch
):
    from sqlalchemy import delete
    from sqlalchemy.exc import IntegrityError

    from hyperion.models.catalog_feature import CatalogFeature
    from hyperion.privacy.service import export_user_data
    from hyperion.recommendation_runs.schemas import RunCreate

    def old_payload(run_id, position, trace):
        return TypeAdapter(CandidateTrace).dump_python(trace, mode="json")

    with monkeypatch.context() as patch:
        patch.setattr(repo, "trace_reference", old_payload)
        old = await saved_run_factory(
            request=RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True)
        )
    new = await saved_run_factory(
        request=RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True)
    )
    async with db_factory() as db:
        rows = list(await db.scalars(select(RecommendationCandidateFeature)))
        assert sorted("schema_version" in row.trace for row in rows) == [False, True]
    with pytest.raises(IntegrityError):
        async with db_factory.begin() as db:
            await db.execute(delete(CatalogFeature))
    import tracemalloc

    tracemalloc.start()
    async with export_user_data(
        db_factory, 101, expected_auth_generation=account_generations[101]
    ) as stream:
        chunks = [chunk async for chunk in stream]
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    payload = json.loads(b"".join(chunks))
    assert peak < 16 * 1024 * 1024
    assert max(map(len, chunks)) <= 16384
    assert len(payload["catalog_features"]) == 1
    canonical = {
        row["id"]: row["content"]["generated"]["candidate_snapshot"]
        for row in payload["recommendation_runs"]
    }
    assert set(canonical) == {str(old.run_id), str(new.run_id)}
    for candidate in payload["recommendation_candidate_features"]:
        assert candidate["trace"] == canonical[candidate["run_id"]][candidate["position"] - 1]
        assert candidate["steam_id"] == "101"


async def test_export_checks_size_before_hydrating_candidate_run(
    db_factory, account_generations, monkeypatch
):
    from datetime import UTC, datetime

    from sqlalchemy import text

    from hyperion.models.profile_snapshot import ProfileSnapshotRow
    from hyperion.privacy.service import _stream_candidates

    generation = account_generations[101]
    profile_id, run_id = uuid4(), uuid4()
    async with db_factory.begin() as db:
        db.add(
            ProfileSnapshotRow(
                id=profile_id,
                steam_id=101,
                auth_generation=generation,
                profile_version="oversize",
                builder_version="test",
                ingestion_revision=0,
                catalog_version="1",
                as_of=datetime.now(UTC),
                profile={},
                provenance={},
            )
        )
        await db.flush()
        # A corrupt retained row, made large in SQL so the test never allocates its body.
        await db.execute(
            text("""INSERT INTO recommendation_runs
          (id,steam_id,auth_generation,profile_snapshot_id,mode,scope,context,as_of,created_at,
           cache_key,versions,policy_version,sampling_seed,force_refresh,content)
          VALUES(:id,101,:generation,:profile,'playstyle','library','{}',now(),now(),
           'oversize','{}','test','seed',false,jsonb_build_object('oversize',repeat('z',9000000)))"""),
            {"id": run_id, "generation": generation, "profile": profile_id},
        )
    from sqlalchemy import event

    loaded = []

    def observed(row, context):
        loaded.append(row.id)

    event.listen(RecommendationRun, "load", observed)
    try:
        async with db_factory() as db:
            with pytest.raises(ValueError):
                async for _ in _stream_candidates(db, 101, generation):
                    pass
        assert loaded == [], "oversized private JSON hydrated before size refusal"
    finally:
        event.remove(RecommendationRun, "load", observed)


async def test_export_checks_candidate_json_size_before_hydration(
    db_factory, account_generations, saved_run_factory
):
    from sqlalchemy import event, text

    from hyperion.privacy.service import _stream_candidates

    run = await saved_run_factory()
    async with db_factory.begin() as db:
        await db.execute(
            text("""WITH old AS (DELETE FROM recommendation_candidate_features
                 WHERE run_id=:run RETURNING
                 steam_id,auth_generation,run_id,app_id,feature_hash,position)
                 INSERT INTO recommendation_candidate_features
                 (steam_id,auth_generation,run_id,app_id,feature_hash,position,trace)
                 SELECT steam_id,auth_generation,run_id,app_id,feature_hash,position,
                 jsonb_build_object('oversize',repeat('z',9000000)) FROM old"""),
            {"run": run.run_id},
        )
    loaded = []

    def observed(row, context):
        loaded.append(row.app_id)

    event.listen(RecommendationCandidateFeature, "load", observed)
    try:
        async with db_factory() as db:
            with pytest.raises(ValueError):
                async for _ in _stream_candidates(db, 101, account_generations[101]):
                    pass
        assert loaded == [], "oversized candidate JSON hydrated before size refusal"
    finally:
        event.remove(RecommendationCandidateFeature, "load", observed)
