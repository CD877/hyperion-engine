"""Isolated drill operations; not copied into app images or exposed over HTTP."""

import asyncio
from datetime import UTC, datetime
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from uuid import UUID, uuid4

from sqlalchemy import text

STATE = Path("/drill-state/receipt.json")


async def main():
    from hyperion.config import get_settings
    from hyperion.db import dispose_engine, get_sessionmaker
    from hyperion.redis_client import close_redis, get_redis
    from hyperion.privacy.journal import get_journal
    from hyperion.auth.models import User
    from hyperion.auth.session import create_session

    factory = get_sessionmaker()
    command = sys.argv[1]
    try:
        # D0 already verified loopback URL/Compose identity on the host.
        # The unchanged connected-SQL guard is applied again on this actual connection.
        from importlib.util import module_from_spec, spec_from_file_location

        spec = spec_from_file_location("drill_guard", "/drill-guard/db_guard.py")
        module = module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        metadata = json.loads(Path("/drill-state/target.json").read_text())
        target = module.TestDatabase(
            "",
            metadata["run_id"],
            metadata["project"],
            metadata["database"],
            metadata["port"],
        )
        async with factory() as db:
            observed = (
                await db.execute(
                    text(
                        "SELECT current_database(), current_setting('hyperion.test_run_id',true), current_setting('hyperion.test_project',true), current_setting('hyperion.test_sentinel',true)"
                    )
                )
            ).one()
            module.confirm_database_identity(target, observed)
        if command == "seed":
            from hyperion.models.catalog_game import CatalogGame
            from hyperion.preferences.service import replace_preferences

            from hyperion.recommendation_runs.application import save_run
            from hyperion.recommendation_runs.schemas import RunCreate
            from hyperion.auth.session import CurrentUser
            from hyperion.recommendation_events.service import record_event
            from hyperion.recommendation_events.schemas import EventCreate

            now = datetime.now(UTC)
            generation = uuid4()
            async with factory.begin() as db:
                db.add(User(steam_id=101, auth_generation=generation))
                db.add(
                    CatalogGame(
                        app_id=730,
                        name="Synthetic Restore Choice",
                        positive=90,
                        negative=10,
                        tags={"Strategy": 5},
                        metadata_status="ready",
                    )
                )
            cookie = await create_session(101, auth_generation=generation)
            async with factory.begin() as db:
                await replace_preferences(
                    db,
                    101,
                    0,
                    {},
                    timezone="Europe/London",
                    expected_auth_generation=generation,
                )
            request = RunCreate(request_id=uuid4(), mode="playstyle", scope="either")
            result, envelope = await save_run(
                factory, CurrentUser(101, cookie["value"], generation), request
            )
            event = EventCreate(
                event_id=uuid4(),
                impression_id=result.run.items[0].impression_id,
                kind="intended_play",
                note="synthetic drill note",
            )
            async with factory.begin() as db:
                await record_event(
                    db,
                    101,
                    result.run.run_id,
                    event,
                    now,
                    expected_auth_generation=generation,
                )
            receipt = {
                "generation": str(generation),
                "run_id": str(result.run.run_id),
                "run": result.run.model_dump(mode="json"),
                "cookie": cookie,
                "event_id": str(event.event_id),
                "source": metadata,
            }
            STATE.write_text(json.dumps(receipt))
            os.chmod(STATE, 0o600)
            print(
                json.dumps(
                    {
                        "seed": "PASS",
                        "run_id": receipt["run_id"],
                        "source": metadata["database"],
                    }
                )
            )
        elif command == "verify":
            receipt = json.loads(STATE.read_text())
            from hyperion.recommendation_runs.service import get_run
            from hyperion.models.recommendation_run import RecommendationRun
            from hyperion.recommendation_runs.repository import read_saved_content

            generation = UUID(receipt["generation"])
            async with factory() as db:
                run = await get_run(
                    db,
                    101,
                    UUID(receipt["run_id"]),
                    expected_auth_generation=generation,
                )
                assert run.model_dump(mode="json") == receipt["run"]
                row = await db.get(RecommendationRun, UUID(receipt["run_id"]))
                content = await read_saved_content(db, row)
                assert content.run == run and content.schema_version == "saved-run-v1"
                assert content.generated.policy_version == run.versions.policy_version
                counts = {}
                for table in (
                    "users",
                    "user_preferences",
                    "recommendation_runs",
                    "recommendation_impressions",
                    "recommendation_events",
                ):
                    counts[table] = await db.scalar(
                        text(f"SELECT count(*) FROM {table}")
                    )
                    assert counts[table] == 1, (table, counts[table])
                assert (
                    await db.scalar(
                        text(
                            "SELECT count(*) FROM recommendation_events e JOIN recommendation_impressions i ON (e.steam_id,e.auth_generation,e.impression_id)=(i.steam_id,i.auth_generation,i.id) JOIN recommendation_runs r ON (e.steam_id,e.auth_generation,e.run_id)=(r.steam_id,r.auth_generation,r.id)"
                        )
                    )
                    == 1
                )
                assert (
                    await db.scalar(
                        text(
                            "SELECT count(*) FROM pg_constraint WHERE contype='f' AND NOT convalidated"
                        )
                    )
                    == 0
                )
                revision = await db.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
            # Target Redis is fresh: issue a real session without changing restored account data.
            cookie = await create_session(101, auth_generation=generation)
            receipt["target_cookie"] = cookie
            STATE.write_text(json.dumps(receipt))
            print(
                json.dumps(
                    {
                        "semantic": "PASS",
                        "counts": counts,
                        "revision": revision,
                        "run_versions": receipt["run"]["versions"],
                        "fk_event_impression_run": "PASS",
                    }
                )
            )
        elif command == "erase":
            from hyperion.privacy.service import erase_user_data

            receipt = json.loads(STATE.read_text())
            await erase_user_data(
                factory,
                get_redis(),
                101,
                expected_auth_generation=UUID(receipt["generation"]),
            )
            assert get_journal().contains(UUID(receipt["generation"]))
            for path in (get_journal().primary, get_journal().copy):
                data = path.read_bytes()
                assert data
            print(
                json.dumps(
                    {
                        "erase": "PASS",
                        "latest_journal_sha256": hashlib.sha256(
                            get_journal().copy.read_bytes()
                        ).hexdigest(),
                        "journal_bytes": get_journal().copy.stat().st_size,
                    }
                )
            )
        elif command == "recreate":
            from hyperion.auth.routes import _upsert_user

            receipt = json.loads(STATE.read_text())
            old = UUID(receipt["generation"])
            async with factory() as db:
                assert await db.get(User, 101) is None
            async with factory.begin() as db:
                generation = await _upsert_user(db, 101)
            assert generation != old
            cookie = await create_session(101, auth_generation=generation)
            receipt["new_generation"] = str(generation)
            receipt["new_cookie"] = cookie
            STATE.write_text(json.dumps(receipt))
            print(
                json.dumps(
                    {
                        "same_steam_new_generation": "PASS",
                        "old_generation_removed": True,
                    }
                )
            )
        elif command == "enqueue":
            from hyperion.sync.service import enqueue_sync

            receipt = json.loads(STATE.read_text())
            generation = UUID(receipt.get("new_generation", receipt["generation"]))
            async with factory.begin() as db:
                accepted = await enqueue_sync(
                    db,
                    101,
                    uuid4(),
                    datetime.now(UTC),
                    expected_auth_generation=generation,
                )
            receipt["job_id"] = str(accepted.job_id)
            STATE.write_text(json.dumps(receipt))
            print(json.dumps({"queued": True, "job_id": str(accepted.job_id)}))
        elif command == "status":
            from hyperion.models.sync_job import SyncJob
            from hyperion.sync.service import operational_summary

            receipt = json.loads(STATE.read_text())
            async with factory() as db:
                job = await db.get(SyncJob, UUID(receipt["job_id"]))
                summary = await operational_summary(db, datetime.now(UTC))
                status = {
                    "status": job.status,
                    "attempt_count": job.attempt_count,
                    "error_code": job.error_code,
                    "lease_until": job.lease_until.isoformat()
                    if job.lease_until
                    else None,
                    "library": job.stage_checkpoints.get("library", {}),
                    "profile": job.stage_checkpoints.get("profile", {}),
                }
            print(json.dumps({"job": status, "summary": summary}))

        elif command == "capture-early":
            data = get_journal().copy.read_bytes()
            (STATE.parent / "early-journal.jsonl").write_bytes(data)
            os.chmod(STATE.parent / "early-journal.jsonl", 0o600)
            print(
                json.dumps(
                    {"captured_early_journal_sha256": hashlib.sha256(data).hexdigest()}
                )
            )
        elif command == "flush-refuse":
            from fastapi import HTTPException
            import hyperion.privacy.journal as journal_module
            from hyperion.privacy.service import erase_user_data

            receipt = json.loads(STATE.read_text())
            original = journal_module.os.fsync

            def fail_flush(fd):
                raise OSError("synthetic fsync failure")

            journal_module.os.fsync = fail_flush
            try:
                try:
                    await erase_user_data(
                        factory,
                        get_redis(),
                        101,
                        expected_auth_generation=UUID(receipt["generation"]),
                    )
                except HTTPException as exc:
                    assert exc.status_code == 503
                else:
                    raise AssertionError("failed flush was acknowledged")
            finally:
                journal_module.os.fsync = original
            async with factory() as db:
                assert await db.get(User, 101) is not None
            try:
                get_journal().check()
            except HTTPException as exc:
                assert exc.status_code == 503
            else:
                raise AssertionError("divergent failed-flush histories admitted")
            print(
                json.dumps(
                    {
                        "failed_fsync_no_acknowledgement": "PASS",
                        "sql_account_preserved": True,
                        "divergent_history_quarantined": True,
                    }
                )
            )
        elif command == "stale-refuse":
            from fastapi import HTTPException
            from hyperion.privacy.journal import Journal

            root = Path("/tmp/stale-copy")
            root.mkdir(mode=0o700)
            path = root / "intents.jsonl"
            path.write_bytes((STATE.parent / "early-journal.jsonl").read_bytes())
            path.chmod(0o600)
            try:
                Journal(get_journal().primary, path).check()
            except HTTPException as exc:
                assert exc.status_code == 503
            else:
                raise AssertionError("stale history admitted")
            print(json.dumps({"stale_copy_quarantined": "PASS"}))
        elif command == "offline":
            from hyperion.catalog.encoder import load_encoder, verify_artifact
            from zoneinfo import ZoneInfo

            assert os.getuid() == 10001 and verify_artifact(
                get_settings().encoder_directory
            )
            vector = load_encoder().encode(
                "Synthetic strategy exploration", normalize_embeddings=True
            )
            assert len(vector) == 384 and all(math.isfinite(float(v)) for v in vector)
            norm = math.sqrt(sum(float(v) ** 2 for v in vector))
            assert abs(norm - 1) < 1e-5
            offsets = [
                datetime(2026, month, 15, tzinfo=UTC)
                .astimezone(ZoneInfo("Europe/London"))
                .utcoffset()
                .total_seconds()
                for month in (1, 7)
            ]
            assert offsets == [0, 3600]
            print(
                json.dumps(
                    {
                        "offline": "PASS",
                        "dimension": 384,
                        "norm": norm,
                        "dst_offsets": offsets,
                        "uid": os.getuid(),
                    }
                )
            )
        else:
            raise ValueError("unknown drill operation")
    finally:
        await close_redis()
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
