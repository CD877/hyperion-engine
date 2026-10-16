"""Owner lifecycle. SQL transactions own account locks; journal owns durable intent."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from redis.asyncio import Redis
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.auth.models import User
from hyperion.privacy.journal import JournalUnavailable, check_generation, get_journal
from hyperion.privacy.tables import EXPORT_COLUMNS, LEGACY_OWNERS

CHUNK_CHARS = 16384
EXPORT_SECONDS = 300
EXPORT_LOCK = 4859510042


async def reject_orphan_legacy(session: AsyncSession, steam_id: int | None = None) -> None:
    """A generation-only journal cannot assign an owner to an orphaned legacy row."""
    for table, owner in LEGACY_OWNERS.items():
        scope = f' AND t."{owner}"=:owner' if steam_id is not None else ""
        exists = await session.scalar(
            text(
                f'SELECT EXISTS (SELECT 1 FROM "{table}" t WHERE NOT EXISTS '
                f'(SELECT 1 FROM users u WHERE u.steam_id=t."{owner}"){scope})'
            ),
            {"owner": steam_id},
        )
        if exists:
            raise JournalUnavailable()


async def delete_locked_account(session: AsyncSession, user: User) -> None:
    """Caller holds matching User FOR UPDATE. Never resolve owner from a stale steam ID."""
    for table, owner in LEGACY_OWNERS.items():
        await session.execute(
            text(f'DELETE FROM "{table}" WHERE "{owner}"=:owner'), {"owner": user.steam_id}
        )
    await session.execute(
        delete(User).where(
            User.steam_id == user.steam_id, User.auth_generation == user.auth_generation
        )
    )


async def _revoke(redis: Redis, steam_id: int, generation: UUID) -> None:
    from hyperion.auth.session import destroy_user_sessions

    await destroy_user_sessions(steam_id, expected_auth_generation=generation, redis=redis)


async def erase_user_data(
    session_factory: async_sessionmaker[AsyncSession],
    redis: Redis,
    steam_id: int,
    *,
    expected_auth_generation: UUID,
) -> None:
    async with session_factory.begin() as session:
        user = await session.scalar(select(User).where(User.steam_id == steam_id).with_for_update())
        if user is None or user.auth_generation != expected_auth_generation:
            raise HTTPException(401, detail={"code": "account_changed"})
        # Shield append completion so cancellation cannot release the User lock
        # while an executor thread may still durably revoke that generation.
        task = asyncio.create_task(
            asyncio.to_thread(get_journal().append, expected_auth_generation, datetime.now(UTC))
        )
        cancelled = False
        while True:
            try:
                await asyncio.shield(task)
                break
            except asyncio.CancelledError:
                # Repeated disconnect/timeout cancellation must not cancel the
                # executor future and release User while the append still runs.
                cancelled = True
        if cancelled:
            raise asyncio.CancelledError()
        await delete_locked_account(session, user)
    try:
        await _revoke(redis, steam_id, expected_auth_generation)
    except Exception as exc:
        # DB+journal are authoritative. Worker retries stale-session collection.
        logging.getLogger(__name__).warning(
            "erasure_session_cleanup_pending", extra={"error_class": type(exc).__name__}
        )


async def reconcile_erasure(
    session_factory: async_sessionmaker[AsyncSession],
    redis: Redis,
) -> int:
    journal = get_journal()
    await asyncio.to_thread(journal.check)
    async with session_factory() as session:
        await reject_orphan_legacy(session)
    count = 0
    # Generation iterator has bounded memory and never holds its file lock over SQL.
    generations = journal.generations()
    while (generation := await asyncio.to_thread(next, generations, None)) is not None:
        async with session_factory.begin() as session:
            user = await session.scalar(
                select(User).where(User.auth_generation == generation).with_for_update()
            )
            if user is None:
                continue
            steam_id = user.steam_id
            await delete_locked_account(session, user)
            count += 1
        try:
            await _revoke(redis, steam_id, generation)
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "erasure_session_cleanup_pending", extra={"error_class": type(exc).__name__}
            )
    await asyncio.to_thread(journal.check)
    return count


def _where(table: str) -> str:
    if table == "catalog_features":
        return """feature_hash IN (
            SELECT feature_hash FROM profile_source_features
            WHERE steam_id=:owner AND auth_generation=:generation
            UNION SELECT feature_hash FROM recommendation_candidate_features
            WHERE steam_id=:owner AND auth_generation=:generation)"""
    owner = LEGACY_OWNERS.get(table, "steam_id")
    return f'"{owner}"=:owner' + (
        "" if table in LEGACY_OWNERS or table == "users" else " AND auth_generation=:generation"
    )


def _export_field(table: str, column: str) -> str:
    if column in {"steam_id", "user_steam_id"}:
        return f'CAST("{column}" AS text) AS "{column}"'
    if table == "profile_snapshots" and column == "profile":
        # Preserve retained profile contents, converting only the known identity
        # leaf. PostgreSQL JSONB numeric text is exact even above JS integer range.
        return """CASE WHEN profile ? 'steam_id'
            THEN jsonb_set(profile,'{steam_id}',to_jsonb(profile->>'steam_id'))
            ELSE profile END AS profile"""
    return f'"{column}"'


async def _stream(
    session: AsyncSession, steam_id: int, generation: UUID, now: datetime
) -> AsyncIterator[bytes]:
    from hyperion.private_api_contract import PrivacyExportHeader

    yield (
        PrivacyExportHeader(steam_id=str(steam_id), exported_at=now).model_dump_json().encode()[:-1]
    )
    params: dict[str, object] = {"owner": steam_id, "generation": generation}
    for table, columns in EXPORT_COLUMNS.items():
        yield (',"' + table + '":[').encode()
        fields = ", ".join(_export_field(table, column) for column in columns)
        if table == "recommendation_feedback":
            fields += ", 'legacy_client_report' AS provenance"
        # Keyset state is one primary key; no growing deduplication set.
        from hyperion.privacy.tables import EXPORT_KEYS

        keys = EXPORT_KEYS[table]
        order = ", ".join(f'"{key}"' for key in keys)
        last: tuple[object, ...] | None = None
        first = True
        while True:
            predicate = _where(table)
            if last is not None:
                predicate += (
                    " AND ("
                    + order
                    + ") > ("
                    + ",".join(f":key{i}" for i in range(len(keys)))
                    + ")"
                )
                params.update({f"key{i}": value for i, value in enumerate(last)})
            keyrow = (
                await session.execute(
                    text(
                        f'SELECT {order} FROM "{table}" WHERE {predicate} ORDER BY {order} LIMIT 1'
                    ),
                    params,
                )
            ).first()
            if keyrow is None:
                break
            last = tuple(keyrow)
            exact = " AND ".join(f'"{key}"=:record{i}' for i, key in enumerate(keys))
            params.update({f"record{i}": value for i, value in enumerate(last)})
            query = (
                "SELECT convert_to(row_to_json(r)::text, 'UTF8') AS payload FROM "
                f'(SELECT {fields} FROM "{table}" WHERE {exact}) r'
            )
            if not first:
                yield b","
            first = False
            chunks = await session.stream(
                text(
                    f"WITH encoded AS MATERIALIZED ({query}) "
                    f"SELECT substring(payload from offset_value for {CHUNK_CHARS}) "
                    "FROM encoded CROSS JOIN LATERAL "
                    f"generate_series(1,length(payload),{CHUNK_CHARS}) offset_value"
                ),
                params,
                execution_options={"yield_per": 4},
            )
            try:
                async for chunk in chunks.scalars():
                    yield bytes(chunk)
            finally:
                await chunks.close()
        yield b"]"
    yield b"}"


@asynccontextmanager
async def export_user_data(
    session_factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    *,
    expected_auth_generation: UUID,
) -> AsyncIterator[AsyncIterator[bytes]]:
    async with asyncio.timeout(EXPORT_SECONDS), session_factory() as session:
        await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        try:
            await session.execute(text("SET LOCAL statement_timeout='30s'"))
            await session.execute(text("SET LOCAL idle_in_transaction_session_timeout='60s'"))
            if not await session.scalar(
                text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": EXPORT_LOCK}
            ):
                raise HTTPException(
                    503, detail={"code": "export_busy"}, headers={"Retry-After": "2"}
                )
            user = await session.scalar(
                select(User.auth_generation)
                .where(User.steam_id == steam_id)
                .with_for_update(read=True)
            )
            if user != expected_auth_generation:
                raise HTTPException(401, detail={"code": "account_changed"})
            await check_generation(expected_auth_generation)
            yield _stream(session, steam_id, expected_auth_generation, datetime.now(UTC))
        finally:
            await session.rollback()
