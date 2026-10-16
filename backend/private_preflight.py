"""Fail closed before launching API/worker. Migrations are a separate explicit command."""

import asyncio
import os
import sys
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv(Path("/opt/hyperion/backend/.env"), override=False)


async def check():
    from hyperion.catalog.encoder import verified_encoder_version
    from hyperion.db import dispose_engine, get_sessionmaker
    from hyperion.privacy.journal import get_journal

    if verified_encoder_version() is None:
        raise RuntimeError("verified_local_encoder_unavailable")
    await asyncio.to_thread(get_journal().check)
    expected = set(ScriptDirectory.from_config(Config("alembic.ini")).get_heads())
    try:
        async with get_sessionmaker()() as session:
            exists = await session.scalar(text("SELECT to_regclass('public.alembic_version')"))
            current = (
                set((await session.scalars(text("SELECT version_num FROM alembic_version"))).all())
                if exists
                else set()
            )
            if current != expected:
                raise RuntimeError(
                    "migration_required: run scripts/private-migrate.sh "
                    "with the same PRIVATE_ENV_FILE"
                )
    finally:
        await dispose_engine()


def main():
    try:
        asyncio.run(check())
    except Exception as exc:
        message = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print("private_preflight: " + message, file=sys.stderr)
        sys.exit(1)
    if sys.argv[1:] == ["--check"]:
        print("private_preflight: PASS")
        return
    if not sys.argv[1:]:
        sys.exit("private_preflight: missing command")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
