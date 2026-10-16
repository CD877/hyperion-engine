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
from sqlalchemy import Text, cast, delete, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.auth.models import User
from hyperion.privacy.journal import JournalUnavailable, check_generation, get_journal
from hyperion.privacy.tables import EXPORT_COLUMNS, LEGACY_OWNERS

CHUNK_CHARS = 16384
EXPORT_SECONDS = 300
EXPORT_LOCK = 4859510042
EXPORT_ACQUISITION_ATTEMPTS = 3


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


async def _stream_candidates(
    session: AsyncSession,
    steam_id: int,
    generation: UUID,
) -> AsyncIterator[bytes]:
    """Expand checked references, one bounded run at a time, in the export snapshot."""
    from pydantic import TypeAdapter

    from hyperion.catalog.feature_contracts import canonical_json
    from hyperion.models.recommendation_run import RecommendationRun
    from hyperion.recommendation_runs.repository import (
        MAX_SNAPSHOT_BYTES,
        ContractError,
        read_saved_content,
    )
    from hyperion.recommender.contracts import CandidateTrace

    last: UUID | None = None
    first = True
    adapter = TypeAdapter(CandidateTrace)
    while True:
        query = (
            select(RecommendationRun.id, func.octet_length(cast(RecommendationRun.content, Text)))
            .where(
                RecommendationRun.steam_id == steam_id,
                RecommendationRun.auth_generation == generation,
            )
            .order_by(RecommendationRun.id)
            .limit(1)
        )
        if last is not None:
            query = query.where(RecommendationRun.id > last)
        metadata = (await session.execute(query)).first()
        if metadata is None:
            return
        # PostgreSQL adds whitespace; twice the canonical cap is a conservative
        # pre-hydration ceiling, not a relaxed stored-content bound. The exact
        # canonical 4 MiB limit is still enforced by read_saved_content below.
        if metadata[1] > 2 * MAX_SNAPSHOT_BYTES:
            raise ContractError("snapshot size")
        row = await session.get(RecommendationRun, metadata[0])
        if row is None:
            raise ContractError("missing candidate run")
        content = await read_saved_content(session, row)
        for position, trace in enumerate(content.generated.candidate_snapshot, 1):
            payload = canonical_json(
                dict(
                    steam_id=str(steam_id),
                    auth_generation=str(generation),
                    run_id=str(row.id),
                    app_id=trace.app_id,
                    feature_hash=trace.feature_hash,
                    position=position,
                    trace=adapter.dump_python(trace, mode="json", warnings="error"),
                )
            ).encode()
            if not first:
                yield b","
            first = False
            for offset in range(0, len(payload), CHUNK_CHARS):
                yield payload[offset : offset + CHUNK_CHARS]
        last = row.id
        session.expunge(row)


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
        if table == "recommendation_candidate_features":
            async for chunk in _stream_candidates(session, steam_id, generation):
                yield chunk
            yield b"]"
            continue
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
    streaming = False
    try:
        async with asyncio.timeout(EXPORT_SECONDS) as deadline:
            for attempt in range(EXPORT_ACQUISITION_ATTEMPTS):
                # A failed acquisition must release admission and discard its snapshot.
                # Never retry the yielded stream, even before its first database read.
                async with session_factory() as session:
                    try:
                        await session.connection(
                            execution_options={"isolation_level": "REPEATABLE READ"}
                        )
                        await session.execute(text("SET LOCAL statement_timeout='30s'"))
                        await session.execute(
                            text("SET LOCAL idle_in_transaction_session_timeout='60s'")
                        )
                        await session.execute(text("SET LOCAL lock_timeout='2s'"))
                        if not await session.scalar(
                            text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": EXPORT_LOCK}
                        ):
                            raise HTTPException(
                                503, detail={"code": "export_busy"}, headers={"Retry-After": "2"}
                            )
                        try:
                            user = await session.scalar(
                                select(User.auth_generation)
                                .where(User.steam_id == steam_id)
                                .with_for_update(read=True)
                            )
                        except DBAPIError as exc:
                            # Admission SELECT establishes the RR snapshot. An activity
                            # commit before FOR SHARE can invalidate that snapshot (40001).
                            # A long-held account lock times out (55P03). Only these
                            # acquisition failures are retryable; all other errors escape.
                            if getattr(exc.orig, "sqlstate", None) not in {"40001", "55P03"}:
                                raise
                            if attempt + 1 == EXPORT_ACQUISITION_ATTEMPTS:
                                raise HTTPException(
                                    503,
                                    detail={"code": "export_busy"},
                                    headers={"Retry-After": "2"},
                                ) from exc
                            continue
                        if user != expected_auth_generation:
                            raise HTTPException(401, detail={"code": "account_changed"})
                        await check_generation(expected_auth_generation)
                        await session.execute(text("SET LOCAL lock_timeout='0'"))
                        streaming = True
                        yield _stream(
                            session, steam_id, expected_auth_generation, datetime.now(UTC)
                        )
                        return
                    finally:
                        await session.rollback()
    except TimeoutError:
        if streaming or not deadline.expired():
            raise
        raise HTTPException(
            503, detail={"code": "export_busy"}, headers={"Retry-After": "2"}
        ) from None
