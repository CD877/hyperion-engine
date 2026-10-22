"""Synthetic outbound provider, real worker stages and guarded E2E fault controls.

Never packaged with hyperion. No generated profile/run/identity is fabricated here.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException, Request
from sqlalchemy import func, select

IDS = {"A": 76561198000001001, "B": 76561198000001002}
APP_IDS = tuple(range(10001, 10122))
HOSTILE_TITLE = '<img src=x onerror="window.__q1_xss=1"> 星河 & Synthetic'


class FixtureProvider:
    """The upstream provider is synthetic; parsing, importing and publication are real."""

    def __init__(self, state):
        self.state = state

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def get_owned_games(self, steam_id):
        from hyperion.ingestion.errors import ProviderBlocked
        from hyperion.ingestion.parsers import parse_owned_games

        if self.state.scenario in {"blocked", "no_catalog"}:
            raise ProviderBlocked("private_or_unavailable")
        games = (
            []
            if self.state.scenario == "empty"
            else [
                {
                    "appid": app_id,
                    "name": self.state.title(app_id),
                    "playtime_forever": 1200 if 10002 <= app_id <= 10010 else 0,
                }
                for app_id in APP_IDS
            ]
        )
        return parse_owned_games({"response": {"game_count": len(games), "games": games}}, steam_id)

    async def get_recently_played(self, steam_id):
        from hyperion.ingestion.errors import ProviderBlocked
        from hyperion.ingestion.parsers import parse_recently_played

        if self.state.scenario in {"blocked", "partial", "no_catalog"}:
            raise ProviderBlocked("private_or_unavailable")
        return parse_recently_played({"response": {"total_count": 0, "games": []}})

    async def get_player_summary(self, steam_id):
        from hyperion.ingestion.parsers import parse_player_summary

        return parse_player_summary(
            {
                "response": {
                    "players": [
                        {
                            "steamid": str(steam_id),
                            "personaname": "Synthetic fixture account",
                            "avatarfull": "",
                            "profileurl": "",
                            "lastlogoff": 0,
                        }
                    ]
                }
            },
            steam_id,
        )

    async def get_player_achievements(self, steam_id, app_id):
        await self.state.achievements.wait()
        self.state.achievement_calls += 1
        return []  # Synthetic upstream has no achievement observations; never invent unlocks.

    async def get_achievement_percentages(self, app_id):
        return []

    async def get_catalog_tags(self, app_id):
        return self.state.tags(app_id)


class WorkflowState:
    def __init__(self):
        self.scenario = "standard"
        self.enabled = False
        self.offset = timedelta()
        self.achievements = asyncio.Event()
        self.achievements.set()
        self.achievement_calls = 0
        self.worker_error = None
        self.profile_failure = None
        self.worker = None
        self.active = None
        self.faults = set()
        self.patches = []
        self.export_race = False
        self.profile_write = asyncio.Event()
        self.export_snapshot = asyncio.Event()
        self.profile_release = asyncio.Event()
        self.profile_release.set()

    @staticmethod
    def title(app_id):
        return HOSTILE_TITLE if app_id == 10001 else f"Synthetic game {app_id}"

    @staticmethod
    def tags(app_id):
        vocabulary = (
            {"2D Fighter": 100, "Singleplayer": 50},
            {"JRPG": 100, "Singleplayer": 50},
            {"RTS": 100, "Co-op": 50},
        )
        return vocabulary[app_id % len(vocabulary)]

    def now(self):
        return datetime.now(UTC) + self.offset

    async def start(self):
        from unittest.mock import patch

        # Enter the existing ingestion public package before its worker consumer.
        # Direct worker-first import is circular on the accepted source (reported separately).
        import hyperion.ingestion  # noqa: F401
        from hyperion.privacy import service as privacy
        from hyperion.recommendation_runs import application
        from hyperion.routes import profile, recommendation_events, recommendation_runs, sync
        from hyperion.sync import worker

        state = self

        class FixtureDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                stamp = state.now()
                return stamp.astimezone(tz) if tz else stamp.replace(tzinfo=None)

        for module in (application, profile, recommendation_events, sync):
            if hasattr(module, "datetime"):
                self.patches.append(patch.object(module, "datetime", FixtureDateTime))
        build_profile = worker.get_profile_snapshot

        async def traced_profile(*args, **kwargs):
            try:
                return await build_profile(*args, **kwargs)
            except Exception as exc:
                import traceback

                self.profile_failure = {
                    "type": type(exc).__name__,
                    "frames": [
                        f"{Path(frame.filename).name}:{frame.lineno}"
                        for frame in traceback.extract_tb(exc.__traceback__)
                    ],
                }
                raise

        generate = application.generate_ranked_run
        read_current = recommendation_runs.get_current_run
        revoke = privacy._revoke
        activity = profile.record_app_activity
        from sqlalchemy.ext.asyncio import AsyncSession

        scalar = AsyncSession.scalar

        async def held_activity(*args, **kwargs):
            await activity(*args, **kwargs)
            if self.export_race:
                self.profile_write.set()
                await asyncio.wait_for(self.profile_release.wait(), timeout=30)

        async def observed_scalar(session, statement, *args, **kwargs):
            result = await scalar(session, statement, *args, **kwargs)
            if self.export_race and str(statement).startswith("SELECT pg_try_advisory_xact_lock"):
                self.export_snapshot.set()
            return result

        async def controlled_generate(*args, **kwargs):
            if "generation" in self.faults:
                self.faults.remove("generation")
                raise HTTPException(503, detail={"code": "synthetic_generation_unavailable"})
            return await generate(*args, **kwargs)

        async def controlled_current(*args, **kwargs):
            if "current" in self.faults:
                self.faults.remove("current")
                raise HTTPException(503, detail={"code": "synthetic_current_unavailable"})
            return await read_current(*args, **kwargs)

        async def controlled_revoke(*args, **kwargs):
            if "revoke" in self.faults:
                self.faults.remove("revoke")
                raise RuntimeError("Synthetic Redis cleanup failure")
            return await revoke(*args, **kwargs)

        self.patches.extend(
            (
                patch.object(worker, "get_profile_snapshot", traced_profile),
                patch.object(profile, "record_app_activity", held_activity),
                patch.object(AsyncSession, "scalar", observed_scalar),
                patch.object(application, "generate_ranked_run", controlled_generate),
                patch.object(recommendation_runs, "get_current_run", controlled_current),
                patch.object(privacy, "_revoke", controlled_revoke),
            )
        )
        for item in self.patches:
            item.start()
        self.worker = asyncio.create_task(self._pump())
        self.worker.add_done_callback(self._worker_finished)

    def _worker_finished(self, task):
        if not task.cancelled() and (error := task.exception()) is not None:
            self.worker_error = type(error).__name__
            self.enabled = False

    async def stop_work(self):
        self.enabled = False
        if self.active is not None:
            self.active.cancel()
            with suppress(asyncio.CancelledError):
                await self.active
            self.active = None

    async def close(self):
        self.profile_release.set()
        await self.stop_work()
        if self.worker is not None:
            self.worker.cancel()
            with suppress(asyncio.CancelledError):
                await self.worker
        for item in reversed(self.patches):
            item.stop()

    async def _pump(self):
        from hyperion.db import get_sessionmaker
        from hyperion.sync.service import claim_job
        from hyperion.sync.worker import run_claimed_job

        factory = get_sessionmaker()
        while True:
            if self.enabled and self.active is None:
                try:
                    async with factory.begin() as db:
                        job = await claim_job(db, "synthetic-fixture-worker", self.now())
                    if job is not None:
                        self.active = asyncio.create_task(
                            run_claimed_job(
                                job,
                                lambda: FixtureProvider(self),
                                self.now(),
                                session_factory=factory,
                            )
                        )
                        try:
                            await self.active
                        except asyncio.CancelledError:
                            if self.enabled:
                                raise
                        finally:
                            self.active = None
                except Exception as exc:
                    self.worker_error = type(exc).__name__
                    self.enabled = False
            await asyncio.sleep(0.05)

    @staticmethod
    async def _truncate_with_retry(truncate, engine, target, attempts=5):
        """Requests still in flight from the previous browser test can deadlock with the
        all-table TRUNCATE. Postgres aborts the TRUNCATE as the victim, so retry it."""
        from sqlalchemy.exc import DBAPIError

        for attempt in range(attempts):
            try:
                await truncate(engine, target)
                return
            except DBAPIError as error:
                deadlock = getattr(error.orig, "sqlstate", None) == "40P01" or (
                    "DeadlockDetected" in repr(error.orig)
                )
                if not deadlock or attempt == attempts - 1:
                    raise
                await asyncio.sleep(0.2 * (attempt + 1))

    async def reset(self, target, body):
        import os
        from urllib.parse import urlparse

        from hyperion.catalog.schemas import SteamSpyApp
        from hyperion.catalog.store import upsert_catalog_batch
        from hyperion.db import get_engine, get_sessionmaker
        from hyperion.redis_client import get_redis
        from tests.db_fixtures import truncate_test_tables
        from tests.db_guard import verify_compose_target
        from tests.e2e_provider_app import verify_redis_target

        if body.get("scenario", "standard") not in {
            "standard",
            "partial",
            "blocked",
            "empty",
            "no_catalog",
        }:
            raise HTTPException(400, "Unknown synthetic scenario")
        self.profile_release.set()
        self.export_race = False
        await self.stop_work()
        verify_compose_target(target)
        verify_redis_target(target, urlparse(os.environ["REDIS_URL"]).port)
        await self._truncate_with_retry(truncate_test_tables, get_engine(), target)
        await (
            get_redis().flushdb()
        )  # Exactly the repeatedly verified dedicated D0 Redis, never shared.
        self.offset = timedelta()
        self.scenario = body.get("scenario", "standard")
        self.faults.clear()
        self.worker_error = None
        self.profile_failure = None
        self.achievement_calls = 0
        self.achievements.set()
        if body.get("hold_achievements"):
            self.achievements.clear()
        if self.scenario != "no_catalog":
            async with get_sessionmaker().begin() as db:
                await upsert_catalog_batch(
                    db,
                    [
                        SteamSpyApp(
                            app_id,
                            self.title(app_id),
                            9000 if app_id == 10001 else 500,
                            10,
                            100000,
                            200,
                            self.tags(app_id),
                        )
                        for app_id in range(10001, 10151)
                    ],
                )
        self.enabled = True

    async def evidence(self):
        from hyperion.auth.models import User
        from hyperion.db import get_sessionmaker
        from hyperion.models.owned_game import OwnedGame
        from hyperion.models.profile_snapshot import ProfileSnapshotRow
        from hyperion.models.recommendation_event import RecommendationEvent
        from hyperion.models.recommendation_run import RecommendationRun
        from hyperion.models.sync_job import SyncJob

        result = {}
        async with get_sessionmaker()() as db:
            for label, steam_id in IDS.items():
                generation = await db.scalar(
                    select(User.auth_generation).where(User.steam_id == steam_id)
                )
                support = []
                if generation is not None:
                    from hyperion.profile import service as profiles

                    current = await profiles.get_current_profile_snapshot(
                        db, steam_id, self.now(), expected_auth_generation=generation
                    )
                    if current.snapshot is not None:
                        projection = await profiles.get_profile_affinity(
                            db, steam_id, current.snapshot, expected_auth_generation=generation
                        )
                        support = list(projection.supporting_app_ids)
                events = dict(
                    (
                        await db.execute(
                            select(RecommendationEvent.kind, func.count())
                            .where(RecommendationEvent.steam_id == steam_id)
                            .group_by(RecommendationEvent.kind)
                        )
                    ).all()
                )
                runs = (
                    await db.execute(
                        select(RecommendationRun.id, RecommendationRun.force_refresh)
                        .where(RecommendationRun.steam_id == steam_id)
                        .order_by(RecommendationRun.created_at)
                    )
                ).all()
                jobs = list(await db.scalars(select(SyncJob).where(SyncJob.steam_id == steam_id)))
                result[label] = {
                    "generation": str(generation) if generation else None,
                    "supporting_app_ids": support,
                    "events": events,
                    "runs": [{"id": str(row[0]), "forced": row[1]} for row in runs],
                    "owned_count": await db.scalar(
                        select(func.count())
                        .select_from(OwnedGame)
                        .where(OwnedGame.steam_id == steam_id)
                    ),
                    "profile_count": await db.scalar(
                        select(func.count())
                        .select_from(ProfileSnapshotRow)
                        .where(ProfileSnapshotRow.steam_id == steam_id)
                    ),
                    "jobs": [
                        {"status": job.status, "stages": job.stage_checkpoints} for job in jobs
                    ],
                }
        return {
            "workflow": result,
            "clock": self.now().isoformat(),
            "achievement_calls": self.achievement_calls,
            "worker_error": self.worker_error,
            "profile_failure": self.profile_failure,
        }

    def install_routes(self, app, control, target):
        @app.post("/__test/workflow/{action}")
        async def workflow_control(action: str, request: Request):
            control(request)
            body = await request.json()
            if action == "reset":
                await self.reset(target, body)
            elif action == "export_race":
                phase = body.get("phase")
                if phase == "arm":
                    self.export_race = True
                    self.profile_write.clear()
                    self.export_snapshot.clear()
                    self.profile_release.clear()
                elif phase == "release":
                    self.profile_release.set()
                elif phase != "status":
                    raise HTTPException(400, "Unknown export race phase")
                return {
                    "worker_error": self.worker_error,
                    "profile_held": self.profile_write.is_set(),
                    "export_snapshotted": self.export_snapshot.is_set(),
                }
            elif action == "pause":
                await self.stop_work()
            elif action == "provider_scenario":
                if self.active is not None or body.get("scenario") not in {
                    "standard",
                    "partial",
                    "blocked",
                }:
                    raise HTTPException(400, "Idle worker and bounded provider scenario required")
                self.scenario = body["scenario"]
                self.enabled = True
            elif action == "release_achievements":
                self.achievements.set()
            elif action == "clock":
                seconds = body.get("seconds")
                if (
                    isinstance(seconds, bool)
                    or not isinstance(seconds, int)
                    or not 0 <= seconds <= 172800
                ):
                    raise HTTPException(400, "Bounded synthetic clock advance required")
                self.offset += timedelta(seconds=seconds)
            elif action == "fault":
                name = body.get("name")
                if name not in {"generation", "current", "csrf", "revoke"}:
                    raise HTTPException(400, "Unknown bounded fault")
                self.faults.add(name)
            elif action == "expire":
                from hyperion.redis_client import get_redis

                redis = get_redis()
                async for key in redis.scan_iter(match="session:*"):
                    raw = await redis.get(key)
                    if raw and json.loads(raw).get("steam_id") == IDS.get(body.get("account")):
                        await redis.expire(key, 1)
            else:
                raise HTTPException(404)
            return {"ok": True, "worker_error": self.worker_error}


class CsrfFaultMiddleware:
    """One corrupted inbound CSRF header; actual production validation rejects it."""

    def __init__(self, app, workflow):
        self.app, self.workflow = app, workflow

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope["method"] == "POST"
            and scope["path"] == "/recommend/runs"
            and "csrf" in self.workflow.faults
        ):
            self.workflow.faults.remove("csrf")
            scope = dict(
                scope,
                headers=[
                    (key, b"synthetic-invalid" if key.lower() == b"x-csrf-token" else value)
                    for key, value in scope["headers"]
                ],
            )
        await self.app(scope, receive, send)
