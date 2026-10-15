import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from hyperion.models.sync_job import SyncJob
from hyperion.private_api_contract import StageOut
from hyperion.sync.service import claim_job, complete_stage, enqueue_sync, get_sync_status

NOW = datetime(2026, 10, 15, tzinfo=UTC)


async def test_concurrent_requests_coalesce_and_replay(db_factory, account_generations):
    async def enqueue(user, request):
        async with db_factory.begin() as s:
            return await enqueue_sync(
                s, user, request, NOW, expected_auth_generation=account_generations[user]
            )

    request = uuid4()
    first, second = await asyncio.gather(enqueue(101, request), enqueue(101, uuid4()))
    assert first.job_id == second.job_id
    assert (await enqueue(101, request)).job_id == first.job_id
    assert (await enqueue(202, uuid4())).job_id != first.job_id


async def test_expired_token_and_generation_are_fenced(db_factory, account_generations):
    generation = account_generations[101]
    async with db_factory.begin() as s:
        await enqueue_sync(s, 101, uuid4(), NOW, expected_auth_generation=generation)
    async with db_factory.begin() as s:
        first = await claim_job(s, "a", NOW)
    async with db_factory.begin() as s:
        replacement = await claim_job(s, "b", NOW + timedelta(seconds=121))
    assert replacement.job_id == first.job_id
    assert replacement.lease_token != first.lease_token
    async with db_factory.begin() as s:
        assert not await complete_stage(
            s,
            first.job_id,
            first.lease_token,
            "library",
            StageOut(status="succeeded", last_success_at=NOW),
            now=NOW + timedelta(seconds=122),
        )
    async with db_factory() as s:
        job = await s.get(SyncJob, first.job_id)
        assert "library" not in job.stage_checkpoints


async def test_status_missing_and_polling_do_not_record_activity(db_factory, account_generations):
    from hyperion.auth.models import User

    async with db_factory.begin() as s:
        before = (await s.get(User, 101)).last_active_at
        status = await get_sync_status(
            s, 101, NOW, expected_auth_generation=account_generations[101]
        )
        assert status.status == "never_synced"
        assert status.stages["library"].last_success_at is None
        assert (await s.get(User, 101)).last_active_at == before


async def test_new_library_work_precedes_background_achievement_continuation(
    db_factory, account_generations
):
    async with db_factory.begin() as s:
        first = await enqueue_sync(
            s, 101, uuid4(), NOW, expected_auth_generation=account_generations[101]
        )
        row = await s.get(SyncJob, first.job_id)
        row.stage_checkpoints = {"library": {"status": "succeeded"}}
        second = await enqueue_sync(
            s,
            202,
            uuid4(),
            NOW + timedelta(seconds=1),
            expected_auth_generation=account_generations[202],
        )
    async with db_factory.begin() as s:
        claimed = await claim_job(s, "worker", NOW + timedelta(seconds=1))
    assert claimed.job_id == second.job_id
