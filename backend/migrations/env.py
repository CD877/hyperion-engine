"""Alembic environment. Async-compatible: reads DATABASE_URL from Settings
(sourced from the encrypted root .env via `just bootstrap`), runs migrations
over an asyncpg engine. Never runs implicitly from the FastAPI app
(SECURITY.md §4 SR7 / ingestion-spec §SR7).
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from hyperion.config import get_settings
from hyperion.db import Base

# Import every module that defines ORM models so Base.metadata contains them.
# New model modules added in future PRs go here too, else autogenerate misses them.
from hyperion.auth import models as _auth_models  # noqa: F401

config = context.config

# Inject the database URL from Settings so we don't duplicate it in alembic.ini.
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
