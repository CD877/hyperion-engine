"""Separate worker lifecycle: python -m hyperion.sync worker [--once]."""

import argparse
import asyncio
import logging
from datetime import UTC, datetime
from uuid import uuid4

from hyperion.db import dispose_engine, get_sessionmaker
from hyperion.redis_client import close_redis
from hyperion.sync.service import claim_job
from hyperion.sync.worker import run_claimed_job, scheduler_tick

log = logging.getLogger(__name__)


async def run_worker(*, once: bool = False) -> None:
    factory = get_sessionmaker()
    worker_id = str(uuid4())
    try:
        while True:
            now = datetime.now(UTC)
            async with factory.begin() as session:
                await scheduler_tick(session, now)
            async with factory.begin() as session:
                job = await claim_job(session, worker_id, now)
            if job:
                try:
                    await run_claimed_job(job)
                except Exception as exc:
                    log.error(
                        "worker slice failed",
                        extra={"job_id": str(job.job_id), "error_class": type(exc).__name__},
                    )
            if once:
                return
            if job is None:
                await asyncio.sleep(2)
    finally:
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
