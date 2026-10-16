"""Actual durable erasure against captured sessions, jobs, runs and legacy writers."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text

from hyperion.auth import session as auth_session
from hyperion.auth.models import User
from hyperion.data_versions import lock_account
from hyperion.models.owned_game import OwnedGame
from hyperion.models.sync_job import SyncJob
from hyperion.privacy.service import erase_user_data, reconcile_erasure
from hyperion.sync.service import locked_job


async def test_redis_failure_relogin_old_jobs_drafts_and_cleanup_cannot_touch_b(
    db_factory, account_sessions, fake_redis, monkeypatch
):
    from hyperion.auth.routes import _upsert_user
    from hyperion.routes.decision import FeedbackRequest, submit_feedback

    generation = account_sessions[101]
    cookie = await auth_session.create_session(101, auth_generation=generation)
    old_user = auth_session.CurrentUser(101, cookie["value"], generation)
    job_id, token = uuid4(), uuid4()
    now = datetime.now(UTC)
    async with db_factory.begin() as db:
        db.add(
            SyncJob(
                id=job_id,
                steam_id=101,
                auth_generation=generation,
                status="running",
                snapshot_at=now,
                lease_token=token,
                lease_until=now + timedelta(minutes=2),
            )
        )

    async def fail_delete(*args, **kwargs):
        raise ConnectionError("injected Redis failure")

    with monkeypatch.context() as patch:
        patch.setattr(fake_redis, "delete", fail_delete)
        await erase_user_data(db_factory, fake_redis, 101, expected_auth_generation=generation)
    async with db_factory.begin() as db:
        replacement = await _upsert_user(db, 101)
    b = await auth_session.create_session(101, auth_generation=replacement)
    assert replacement != generation
    assert await auth_session.refresh_session(cookie["value"]) is None
    assert await auth_session.refresh_session(b["value"]) is not None
    async with db_factory.begin() as db:
        assert await locked_job(db, job_id, token, now) is None
    async with db_factory() as db:
        with pytest.raises(HTTPException) as rejected:
            await submit_feedback(
                FeedbackRequest(
                    app_id=730,
                    mode="playstyle",
                    rank=1,
                    score=0.5,
                    verdict="PLAY_NEXT",
                    shown_reason="captured A",
                    user_action="played",
                ),
                old_user,
                db,
            )
    assert rejected.value.status_code == 401
    async with db_factory() as db:
        assert await db.scalar(text("SELECT count(*) FROM recommendation_feedback")) == 0
    await auth_session.destroy_user_sessions(
        101, expected_auth_generation=generation, redis=fake_redis
    )
    await reconcile_erasure(db_factory, fake_redis)
    assert await auth_session.refresh_session(b["value"]) is not None


async def test_erasure_waits_for_prior_commit_then_removes_import(
    db_factory, account_generations, fake_redis
):
    async with db_factory.begin() as writer:
        await lock_account(writer, 101, account_generations[101])
        writer.add(OwnedGame(steam_id=101, app_id=730))
        await writer.flush()
        task = asyncio.create_task(
            erase_user_data(
                db_factory, fake_redis, 101, expected_auth_generation=account_generations[101]
            )
        )
        await asyncio.sleep(0.05)
        assert not task.done()
    await asyncio.wait_for(task, 5)
    async with db_factory() as db:
        assert await db.scalar(select(OwnedGame).where(OwnedGame.steam_id == 101)) is None


async def test_paused_rank_cannot_finalize_after_durable_erase_and_relogin(
    db_factory, account_sessions, fake_redis, event_run_inputs, event_generated_run
):
    from hyperion.recommendation_runs.schemas import RunCreate
    from hyperion.recommendation_runs.service import create_or_reuse_run

    entered, release = asyncio.Event(), asyncio.Event()

    async def generate(*args):
        entered.set()
        await release.wait()
        return event_generated_run

    task = asyncio.create_task(
        create_or_reuse_run(
            db_factory,
            101,
            RunCreate(request_id=uuid4(), mode="playstyle"),
            generate,
            datetime.now(UTC),
            expected_auth_generation=account_sessions[101],
            input_loader=event_run_inputs,
        )
    )
    try:
        await asyncio.wait_for(entered.wait(), 5)
        await erase_user_data(
            db_factory, fake_redis, 101, expected_auth_generation=account_sessions[101]
        )
        async with db_factory.begin() as db:
            db.add(User(steam_id=101))
        release.set()
        with pytest.raises(HTTPException) as exc:
            await task
        assert exc.value.status_code == 401
        async with db_factory() as db:
            assert (
                await db.scalar(text("SELECT count(*) FROM recommendation_runs WHERE steam_id=101"))
                == 0
            )
    finally:
        release.set()
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def test_restored_erased_generation_is_removed_before_bootstrap(
    db_factory, account_generations, fake_redis
):
    generation = account_generations[101]
    await erase_user_data(db_factory, fake_redis, 101, expected_auth_generation=generation)
    # Synthetic restored rows from a pre-erasure image, never a live backup overwrite.
    async with db_factory.begin() as db:
        db.add(User(steam_id=101, auth_generation=generation))
        await db.flush()
        db.add(OwnedGame(steam_id=101, app_id=730, playtime_forever=99))
    assert await reconcile_erasure(db_factory, fake_redis) == 1
    assert await reconcile_erasure(db_factory, fake_redis) == 0
    async with db_factory() as db:
        assert await db.get(User, 101) is None
        assert await db.get(OwnedGame, (101, 730)) is None
        assert await db.get(User, 202) is not None


async def test_paused_provider_fetch_cannot_recreate_erased_rows(
    db_factory, account_generations, fake_redis
):
    from hyperion.ingestion.parsers import OwnedGameRow, PlayerSummaryRow
    from hyperion.sync.service import claim_job, enqueue_sync
    from hyperion.sync.worker import run_claimed_job

    entered, release = asyncio.Event(), asyncio.Event()
    now = datetime.now(UTC)

    class Provider:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get_owned_games(self, owner):
            return [OwnedGameRow(owner, 730, 100, 100, 0, 0, 0, None, "Synthetic")]

        async def get_player_summary(self, owner):
            return PlayerSummaryRow(owner, "Synthetic", "", "", None)

    async def pause(stage):
        assert stage == "library"
        entered.set()
        await release.wait()

    async with db_factory.begin() as db:
        await enqueue_sync(db, 101, uuid4(), now, expected_auth_generation=account_generations[101])
    async with db_factory.begin() as db:
        claim = await claim_job(db, "privacy-race", now)
    task = asyncio.create_task(
        run_claimed_job(
            claim, lambda: Provider(), now, session_factory=db_factory, after_fetch=pause
        )
    )
    try:
        await asyncio.wait_for(entered.wait(), 5)
        await erase_user_data(
            db_factory, fake_redis, 101, expected_auth_generation=account_generations[101]
        )
        async with db_factory.begin() as db:
            db.add(User(steam_id=101))
        release.set()
        await asyncio.wait_for(task, 5)
        async with db_factory() as db:
            assert await db.scalar(text("SELECT count(*) FROM owned_games WHERE steam_id=101")) == 0
            assert (
                await db.scalar(
                    text("SELECT count(*) FROM activity_observations WHERE steam_id=101")
                )
                == 0
            )
    finally:
        release.set()
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def test_session_issuance_rejects_missing_captured_account(account_sessions, fake_redis):
    from uuid import uuid4

    from fastapi import HTTPException

    from hyperion.auth.session import create_session

    with pytest.raises(HTTPException) as exc:
        await create_session(999, auth_generation=uuid4())
    assert exc.value.status_code == 401
    assert await fake_redis.dbsize() == 0


async def test_real_generated_redis_index_cleanup_preserves_replacement(
    db_factory, account_sessions, monkeypatch
):
    # account_sessions/db_factory has already admitted the D0 generated database.
    # The same generated environment supplies Redis; no default/live connection.
    import os

    from redis.asyncio import Redis

    from hyperion import redis_client
    from hyperion.auth import session
    from hyperion.auth.routes import _upsert_user
    from hyperion.config import get_settings
    from hyperion.privacy.service import erase_user_data

    assert os.environ["HYPERION_TEST_PROJECT"].startswith("hyperion-test-")
    assert get_settings().redis_url == os.environ["TEST_REDIS_URL"]
    redis = Redis.from_url(os.environ["TEST_REDIS_URL"])
    monkeypatch.setattr(redis_client, "get_redis", lambda: redis)
    created = []
    generations = [account_sessions[101]]
    try:
        a = await session.create_session(101, auth_generation=generations[0])
        created.append(a["value"])
        assert await redis.sismember(f"user_sessions:101:{generations[0]}", a["value"])
        await erase_user_data(db_factory, redis, 101, expected_auth_generation=generations[0])
        async with db_factory.begin() as db:
            generations.append(await _upsert_user(db, 101))
        b = await session.create_session(101, auth_generation=generations[1])
        created.append(b["value"])
        await session.destroy_user_sessions(
            101, expected_auth_generation=generations[0], redis=redis
        )
        assert await session.refresh_session(a["value"]) is None
        assert await session.refresh_session(b["value"]) is not None
        assert await redis.sismember(f"user_sessions:101:{generations[1]}", b["value"])
    finally:
        await redis.delete(
            *(f"session:{value}" for value in created),
            *(f"user_sessions:101:{generation}" for generation in generations),
        )
        await redis.aclose()


async def test_repeated_cancel_keeps_account_lock_until_journal_thread_finishes(
    db_factory, account_generations, fake_redis, monkeypatch
):
    import threading

    from hyperion.privacy.journal import get_journal

    journal = get_journal()
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    original = journal.append

    def delayed(*args):
        entered.set()
        try:
            assert release.wait(5)
            original(*args)
        finally:
            finished.set()

    monkeypatch.setattr(journal, "append", delayed)
    generation = account_generations[101]
    task = asyncio.create_task(
        erase_user_data(db_factory, fake_redis, 101, expected_auth_generation=generation)
    )
    assert await asyncio.to_thread(entered.wait, 5)
    try:
        task.cancel()
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.sleep(0.1)
        from sqlalchemy.exc import DBAPIError

        async with db_factory.begin() as contender:
            with pytest.raises(DBAPIError) as locked:
                await contender.scalar(
                    select(User).where(User.steam_id == 101).with_for_update(nowait=True)
                )
            assert locked.value.orig.sqlstate == "55P03"
    finally:
        release.set()
        assert await asyncio.to_thread(finished.wait, 5)
        with pytest.raises(asyncio.CancelledError):
            await task
    assert journal.contains(generation)
    async with db_factory() as db:
        assert await db.get(User, 101) is not None
    assert await reconcile_erasure(db_factory, fake_redis) == 1
