import json
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from hyperion.config import get_settings
from hyperion.data_versions import bump_ingestion_revision, lock_account
from hyperion.models.xbox import (
    XboxConnection,
    XboxEvidence,
    XboxReaderCredential,
    XboxStream,
)
from hyperion.xbox.client import Data, Tokens, XboxError

STREAMS = ("titles", "achievements")
READER_ID = 1
# Serialises reader token rotation across workers and routes; never spans network I/O.
READER_LEASE = timedelta(seconds=120)
# A Microsoft sign-in round trip can take minutes; the reservation must outlive it.
CONNECT_WINDOW = timedelta(seconds=600)


def cipher() -> Fernet:
    try:
        return Fernet(get_settings().xbox_token_key.get_secret_value().encode())
    except (ValueError, TypeError):
        raise XboxError("connector_not_configured") from None


def seal(tokens: Tokens) -> bytes:
    return cipher().encrypt(json.dumps(tokens).encode())


def unseal(value: bytes) -> Tokens:
    try:
        return cast(Tokens, json.loads(cipher().decrypt(value)))
    except (InvalidToken, ValueError):
        raise XboxError("reauth_required") from None


def configured() -> bool:
    settings = get_settings()
    return all(
        bool(getattr(settings, name).get_secret_value())
        for name in ("xbox_token_key", "xbox_client_id", "xbox_client_secret")
    )


async def reader(session: AsyncSession) -> XboxReaderCredential | None:
    return await session.get(XboxReaderCredential, READER_ID, populate_existing=True)


async def store_reader(session: AsyncSession, identity: dict[str, str], tokens: Tokens) -> None:
    """Replace Hyperion's single reader credential (operator action, never a user's)."""
    row = await session.get(XboxReaderCredential, READER_ID, with_for_update=True)
    if row is None:
        row = XboxReaderCredential(id=READER_ID, credentials=seal(tokens))
        session.add(row)
    row.account_id = identity["account_id"]
    row.online_id = identity["online_id"][:128]
    row.credentials = seal(tokens)
    row.lease_token = None
    row.lease_until = None
    row.updated_at = datetime.now(UTC)
    await session.flush()


async def remove_reader(session: AsyncSession) -> None:
    row = await session.get(XboxReaderCredential, READER_ID, with_for_update=True)
    if row is not None:
        await session.delete(row)


def reader_status(owner: int, row: XboxReaderCredential | None) -> Data:
    operator = get_settings().xbox_reader_operator_steam_id
    return {
        "available": row is not None,
        "online_id": row.online_id if row is not None else None,
        "operator": operator is not None and operator == owner,
    }


async def reader_tokens(
    factory: async_sessionmaker[AsyncSession], provider: Any, now: datetime
) -> Tokens:
    """Current reader tokens, refreshing and persisting them under the reader lease.

    Fixed codes only: ``reader_not_configured`` (no row), ``reader_reauth_required``
    (refresh token gone or rejected), ``provider_unavailable`` (another rotation in
    flight; callers retry with their normal backoff).
    """
    cipher()  # Fail before any provider round trip when encryption is unavailable.
    async with factory.begin() as session:
        row = await session.get(
            XboxReaderCredential, READER_ID, with_for_update=True, populate_existing=True
        )
        if row is None:
            raise XboxError("reader_not_configured")
        try:
            tokens = unseal(row.credentials)
        except XboxError:
            raise XboxError("reader_reauth_required") from None
        if datetime.fromisoformat(tokens["expires_at"]) > now + timedelta(seconds=120):
            return tokens
        if datetime.fromisoformat(tokens["refresh_expires_at"]) <= now:
            raise XboxError("reader_reauth_required")
        if row.lease_until is not None and row.lease_until > now:
            raise XboxError("provider_unavailable")
        lease = uuid4()
        row.lease_token = lease
        row.lease_until = now + READER_LEASE
    try:
        fresh: Tokens = await provider.refresh(tokens["refresh_token"])
    except XboxError as error:
        async with factory.begin() as session:
            row = await session.get(XboxReaderCredential, READER_ID, with_for_update=True)
            if row is not None and row.lease_token == lease:
                row.lease_token = None
                row.lease_until = None
        if error.code == "reauth_required":
            raise XboxError("reader_reauth_required") from None
        raise
    async with factory.begin() as session:
        row = await session.get(XboxReaderCredential, READER_ID, with_for_update=True)
        if row is None or row.lease_token != lease:
            raise XboxError("provider_unavailable")
        row.credentials = seal(fresh)
        row.lease_token = None
        row.lease_until = None
        row.updated_at = datetime.now(UTC)
    return fresh


async def owned(
    session: AsyncSession, owner: int, generation: UUID, *, lock: bool = False
) -> XboxConnection | None:
    await lock_account(session, owner, expected_auth_generation=generation, read=not lock)
    query = select(XboxConnection).where(
        XboxConnection.steam_id == owner, XboxConnection.auth_generation == generation
    )
    if lock:
        query = query.with_for_update()
    return cast(
        XboxConnection | None,
        await session.scalar(query.execution_options(populate_existing=True)),
    )


async def reserve(session: AsyncSession, owner: int, generation: UUID) -> tuple[UUID, UUID]:
    cipher()  # Fail before starting any provider round trip when encryption is unavailable.
    connection = await owned(session, owner, generation, lock=True)
    now = datetime.now(UTC)
    if (
        connection
        and connection.lease_token is not None
        and connection.lease_until
        and connection.lease_until > now
    ):
        raise XboxError("connection_busy")
    if connection is None:
        connection = XboxConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    # A newer attempt supersedes an abandoned sign-in; the old state can no longer complete.
    connection.connect_attempt = uuid4()
    connection.lease_token = None
    connection.lease_until = now + CONNECT_WINDOW
    return connection.id, connection.connect_attempt


async def connect_verified(
    session: AsyncSession,
    owner: int,
    generation: UUID,
    identity: dict[str, str],
    tokens: Tokens,
    expected_id: UUID | None,
    attempt: UUID | None = None,
) -> UUID:
    connection = await owned(session, owner, generation, lock=True)
    if expected_id is not None and (connection is None or connection.id != expected_id):
        raise XboxError("connection_changed")
    if attempt is not None and (connection is None or connection.connect_attempt != attempt):
        raise XboxError("connection_changed")
    if connection and connection.account_id not in (None, identity["account_id"]):
        raise XboxError("different_xbox_account")
    if connection is None:
        connection = XboxConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    connection.account_id = identity["account_id"]
    connection.online_id = identity["online_id"]
    connection.link_mode = "signed_in"  # A sign-in always upgrades a gamertag link.
    connection.credentials = seal(tokens)
    connection.connect_attempt = None
    connection.lease_token = None
    connection.lease_until = None
    await queue(session, connection, reset=True)
    return connection.id


async def connect_gamertag(
    session: AsyncSession, owner: int, generation: UUID, identity: dict[str, str]
) -> UUID:
    """Link a public gamertag: no credential of the owner's is held; the reader does the work."""
    connection = await owned(session, owner, generation, lock=True)
    if connection and connection.account_id not in (None, identity["account_id"]):
        raise XboxError("different_xbox_account")
    if connection is not None and connection.credentials is not None:
        return connection.id  # Already signed in for this account: keep the richer link.
    if connection is None:
        connection = XboxConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    connection.account_id = identity["account_id"]
    connection.online_id = identity["online_id"]
    connection.link_mode = "gamertag"
    connection.credentials = None
    connection.connect_attempt = None
    connection.lease_token = None
    connection.lease_until = None
    await queue(session, connection, reset=True)
    return connection.id


def linked(connection: XboxConnection | None) -> bool:
    return connection is not None and (
        connection.credentials is not None or connection.link_mode == "gamertag"
    )


async def queue(session: AsyncSession, connection: XboxConnection, *, reset: bool = False) -> None:
    streams = {
        s.kind: s
        for s in (
            await session.scalars(
                select(XboxStream).where(XboxStream.connection_id == connection.id)
            )
        ).all()
    }
    for kind in STREAMS:
        stream = streams.get(kind)
        if stream is None:
            stream = XboxStream(
                connection_id=connection.id,
                steam_id=connection.steam_id,
                auth_generation=connection.auth_generation,
                kind=kind,
            )
            session.add(stream)
        elif not reset and stream.status in ("running", "queued"):
            continue
        stream.status = "queued"
        stream.checkpoint = {}
        stream.attempts = 0
        stream.error_code = None
        stream.available_at = datetime.now(UTC)


async def release_attempt(
    session: AsyncSession, owner: int, generation: UUID, connection_id: UUID, attempt: UUID
) -> None:
    """Drop a failed sign-in reservation so the worker and a retry are not held up."""
    connection = await owned(session, owner, generation, lock=True)
    if connection and connection.id == connection_id and connection.connect_attempt == attempt:
        connection.connect_attempt = None
        connection.lease_until = None


async def disconnect(session: AsyncSession, owner: int, generation: UUID) -> None:
    connection = await owned(session, owner, generation, lock=True)
    if connection:
        await session.delete(connection)
        await bump_ingestion_revision(session, owner, expected_auth_generation=generation)


async def status(session: AsyncSession, owner: int, generation: UUID) -> Data:
    connection = await owned(session, owner, generation)
    reader_row = await reader(session)
    if not linked(connection):
        return {
            "connected": False,
            "configured": configured(),
            "online_id": None,
            "link_mode": None,
            "reader": reader_status(owner, reader_row),
            "counts": {},
            "streams": [],
            "titles": [],
            "recent_achievements": [],
        }
    assert connection is not None
    streams = (
        await session.scalars(
            select(XboxStream)
            .where(XboxStream.connection_id == connection.id)
            .order_by(XboxStream.kind)
        )
    ).all()
    counts: dict[str, int | None] = {
        kind: count
        for kind, count in (
            await session.execute(
                select(XboxEvidence.kind, func.count())
                .where(XboxEvidence.connection_id == connection.id)
                .group_by(XboxEvidence.kind)
            )
        ).all()
    }
    achieved = (
        select(func.count())
        .select_from(XboxEvidence)
        .where(
            XboxEvidence.connection_id == connection.id,
            XboxEvidence.kind == "achievement",
            XboxEvidence.data["unlocked"].astext == "true",
        )
    )
    counts["unlocked"] = await session.scalar(achieved)
    counts["quarantined_unlocks"] = await session.scalar(
        achieved.where(XboxEvidence.data["time_unlocked_quarantine"].astext.is_not(None))
    )
    titles = (
        await session.scalars(
            select(XboxEvidence)
            .where(XboxEvidence.connection_id == connection.id, XboxEvidence.kind == "title")
            .order_by(
                XboxEvidence.data["last_unlock"].astext.desc().nullslast(),
                XboxEvidence.source_key,
            )
            .limit(50)
        )
    ).all()
    minutes: dict[str, int | None] = {}
    if titles:
        for stat in await session.scalars(
            select(XboxEvidence).where(
                XboxEvidence.connection_id == connection.id,
                XboxEvidence.kind == "stat",
                XboxEvidence.source_key.in_(tuple(t.source_key for t in titles)),
            )
        ):
            minutes[stat.source_key] = stat.data.get("minutes_played")
    title = aliased(XboxEvidence)
    achievements = (
        await session.execute(
            select(XboxEvidence, title)
            .outerjoin(
                title,
                (title.connection_id == XboxEvidence.connection_id)
                & (title.kind == "title")
                & (title.source_key == XboxEvidence.data["title_id"].astext),
            )
            .where(
                XboxEvidence.connection_id == connection.id,
                XboxEvidence.kind == "achievement",
                XboxEvidence.data["unlocked"].astext == "true",
            )
            .order_by(
                XboxEvidence.data["time_unlocked"].astext.desc().nullslast(),
                XboxEvidence.source_key,
            )
            .limit(10)
        )
    ).all()
    return {
        "connected": True,
        "configured": configured(),
        "online_id": connection.online_id,
        "link_mode": connection.link_mode,
        "reader": reader_status(owner, reader_row),
        "counts": counts,
        "streams": [
            {
                "kind": s.kind,
                "status": s.status,
                "error_code": s.error_code,
                "last_success_at": s.last_success_at,
                "next_attempt_at": s.available_at,
            }
            for s in streams
        ],
        "titles": [
            {
                **t.data,
                "source_key": t.source_key,
                "observed_at": t.observed_at,
                "minutes_played": minutes.get(t.source_key),
            }
            for t in titles
        ],
        "recent_achievements": [
            {
                **a.data,
                "source_key": a.source_key,
                "title_name": t.data.get("name") if t is not None else None,
            }
            for a, t in achievements
        ],
    }


async def evidence_page(
    session: AsyncSession, owner: int, generation: UUID, kind: str, after: str = ""
) -> Data:
    connection = await owned(session, owner, generation)
    if connection is None:
        return {"items": [], "next": None}
    rows = (
        await session.scalars(
            select(XboxEvidence)
            .where(
                XboxEvidence.connection_id == connection.id,
                XboxEvidence.kind == kind,
                XboxEvidence.source_key > after,
            )
            .order_by(XboxEvidence.source_key)
            .limit(101)
        )
    ).all()
    return {
        "items": [
            {"source_key": r.source_key, "observed_at": r.observed_at, "data": r.data}
            for r in rows[:100]
        ],
        "next": rows[99].source_key if len(rows) > 100 else None,
    }
