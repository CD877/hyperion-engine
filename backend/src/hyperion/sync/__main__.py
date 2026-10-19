"""Separate worker lifecycle: python -m hyperion.sync worker [--once]."""

import argparse
import asyncio
import logging
import signal
from contextlib import suppress
from datetime import UTC, datetime
from time import monotonic
from uuid import uuid4

from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.redis_client import close_redis
from hyperion.sync.service import claim_job, operational_summary
from hyperion.sync.worker import run_claimed_job, scheduler_tick

log = logging.getLogger(__name__)


async def run_worker(*, once: bool = False) -> None:
    loop = asyncio.get_running_loop()
    stopping = asyncio.Event()
    registered_signals = []
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stopping.set)
            registered_signals.append(sig)
        except NotImplementedError:
            # Windows Proactor does not implement Unix process signal handlers.
            pass
    factory = get_sessionmaker()
    worker_id = str(uuid4())
    from hyperion.auth.session import prune_stale_sessions
    from hyperion.privacy.retention import prune_expired_data
    from hyperion.privacy.service import reconcile_erasure
    from hyperion.redis_client import get_redis

    try:
        await reconcile_erasure(factory, get_redis())
        last_summary = 0.0
        while not stopping.is_set():
            now = datetime.now(UTC)
            if monotonic() - last_summary >= 30:
                async with factory() as summary_session:
                    log.info("sync.queue", extra=await operational_summary(summary_session, now))
                last_summary = monotonic()
            await reconcile_erasure(factory, get_redis())
            await prune_stale_sessions()
            async with factory.begin() as session:
                await prune_expired_data(session, now)
            async with factory.begin() as session:
                await scheduler_tick(session, now)
            async with factory.begin() as session:
                if stopping.is_set():
                    break
                job = await claim_job(session, worker_id, now)
            if job:
                try:
                    await run_claimed_job(job)
                except Exception as exc:
                    log.error(
                        "worker slice failed",
                        extra={"job_id": str(job.job_id), "error_class": type(exc).__name__},
                    )
            from hyperion.gog.worker import run_one as run_gog
            from hyperion.psn.worker import run_one as run_psn
            from hyperion.xbox.worker import run_one as run_xbox

            if once:
                await run_psn(factory)
                await run_xbox(factory)
                await run_gog(factory)
                return
            for name, run_provider in (("psn", run_psn), ("xbox", run_xbox), ("gog", run_gog)):
                try:
                    await run_provider(factory)
                except Exception as exc:
                    log.error(f"{name}.worker_failed", extra={"error_class": type(exc).__name__})
            if job is None:
                with suppress(TimeoutError):
                    await asyncio.wait_for(stopping.wait(), timeout=2)
    finally:
        for sig in registered_signals:
            loop.remove_signal_handler(sig)
        await close_redis()
        await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m hyperion.sync")
    sub = parser.add_subparsers(dest="command", required=True)
    worker = sub.add_parser("worker")
    worker.add_argument("--once", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_worker(once=args.once))


if __name__ == "__main__":
    main()
