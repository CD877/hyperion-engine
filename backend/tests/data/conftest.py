from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fakeredis.aioredis import FakeRedis
from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import select

from hyperion import redis_client
from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.data_version import UserDataVersion
from hyperion.models.profile_snapshot import ProfileSnapshotRow
from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.contracts import ProfileSnapshot
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.contracts import (
    CandidateTrace,
    GeneratedItem,
    GeneratedRun,
    RankingInputs,
)


@pytest.fixture
async def fake_redis(monkeypatch) -> AsyncIterator[FakeRedis]:
    fake = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda: fake)
    yield fake
    await fake.aclose()


AT = datetime(2026, 10, 15, 12, tzinfo=UTC)
FEATURE = CatalogFeatureData(730, "Synthetic Choice", (("Strategy", 5),), (), 100, 0.9, None)


@pytest.fixture
async def event_run_inputs(db_factory, account_generations):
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
def event_generated_run():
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


async def save_event_run(
    factory, loader, generated, generations, request=None, now=AT, generate=None, steam_id=101
):
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run

    async def fixture_generate(session, steam_id, internal_request, inputs):
        return replace(generated, sampling_seed=str(internal_request.request_id))

    return await create_or_reuse_run(
        factory,
        steam_id,
        request or RunCreate(request_id=uuid4(), mode="playstyle"),
        generate or fixture_generate,
        now,
        expected_auth_generation=generations[steam_id],
        input_loader=loader,
    )


@pytest.fixture
async def saved_run_factory(db_factory, account_generations, event_run_inputs, event_generated_run):
    async def create(*, steam_id=101, now=AT, request=None):
        result = await save_event_run(
            db_factory,
            event_run_inputs,
            event_generated_run,
            account_generations,
            request=request,
            now=now,
            steam_id=steam_id,
        )
        return result.run

    return create


@pytest.fixture
async def saved_run(saved_run_factory):
    return await saved_run_factory()
