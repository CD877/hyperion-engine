"""Test-only hard-exit worker probe; guard exact disposable target before any work."""

import asyncio
import os
import sys
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker
from tests.data.test_sync_worker import Provider, build
from tests.db_fixtures import open_test_engine

from hyperion.sync.schemas import ClaimedJob
from hyperion.sync.worker import run_claimed_job


async def main():
    job = ClaimedJob(
        UUID(sys.argv[1]),
        101,
        UUID(sys.argv[2]),
        UUID(sys.argv[3]),
        datetime.fromisoformat(sys.argv[4]),
    )

    async def exit_after_fetch(stage):
        if stage == "library":
            os._exit(93)

    async with open_test_engine(os.environ) as engine:
        await run_claimed_job(
            job,
            lambda: Provider(),
            job.snapshot_at,
            session_factory=async_sessionmaker(engine, expire_on_commit=False),
            profile_builder=build,
            builder_version="synthetic-v1",
            after_fetch=exit_after_fetch,
        )


if __name__ == "__main__":
    asyncio.run(main())
