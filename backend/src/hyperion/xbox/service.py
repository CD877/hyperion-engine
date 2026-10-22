import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import and_, func, or_, select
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


async def connections(
    session: AsyncSession, owner: int, generation: UUID, *, lock: bool = False
) -> list[XboxConnection]:
    """Every Xbox identity of the owner's current account incarnation, oldest first."""
    await lock_account(session, owner, expected_auth_generation=generation, read=not lock)
    query = (
        select(XboxConnection)
        .where(XboxConnection.steam_id == owner, XboxConnection.auth_generation == generation)
        .order_by(XboxConnection.created_at, XboxConnection.id)
    )
    if lock:
        query = query.with_for_update()
    return list(await session.scalars(query.execution_options(populate_existing=True)))


async def owned(
    session: AsyncSession,
    owner: int,
    generation: UUID,
    connection_id: UUID,
    *,
    lock: bool = False,
) -> XboxConnection | None:
    """One identity by id, only when the owner holds it; the owner is never client-supplied."""
    await lock_account(session, owner, expected_auth_generation=generation, read=not lock)
    query = select(XboxConnection).where(
        XboxConnection.steam_id == owner,
        XboxConnection.auth_generation == generation,
        XboxConnection.id == connection_id,
    )
    if lock:
        query = query.with_for_update()
    return cast(
        XboxConnection | None,
        await session.scalar(query.execution_options(populate_existing=True)),
    )


def linked(connection: XboxConnection | None) -> bool:
    return connection is not None and (
        connection.credentials is not None or connection.link_mode == "gamertag"
    )


def _busy(connection: XboxConnection, now: datetime) -> bool:
    """A worker page is in flight under this identity's lease; never swap state beneath it."""
    return (
        connection.lease_token is not None
        and connection.lease_until is not None
        and connection.lease_until > now
    )


def _by_account(rows: Sequence[XboxConnection], account_id: str) -> XboxConnection | None:
    return next((c for c in rows if c.account_id == account_id), None)


async def reserve(session: AsyncSession, owner: int, generation: UUID) -> tuple[UUID, UUID]:
    """Reserve a sign-in as a placeholder: which identity it is only Microsoft can say."""
    cipher()  # Fail before starting any provider round trip when encryption is unavailable.
    rows = await connections(session, owner, generation, lock=True)
    connection = next((c for c in rows if c.account_id is None), None)
    if connection is None:
        connection = XboxConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    # A newer attempt supersedes an abandoned sign-in; the old state can no longer complete.
    connection.connect_attempt = uuid4()
    connection.lease_token = None
    connection.lease_until = datetime.now(UTC) + CONNECT_WINDOW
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
    """Complete a sign-in. The XUID Microsoft reports decides which identity this is: an
    already linked one is upgraded in place (a sign-in always beats a gamertag link),
    anything else becomes a new identity. The reservation placeholder is consumed."""
    rows = await connections(session, owner, generation, lock=True)
    placeholder = next((c for c in rows if c.id == expected_id), None) if expected_id else None
    if expected_id is not None and placeholder is None:
        raise XboxError("connection_changed")
    if attempt is not None and (placeholder is None or placeholder.connect_attempt != attempt):
        raise XboxError("connection_changed")
    if placeholder is not None and placeholder.account_id not in (None, identity["account_id"]):
        raise XboxError("connection_changed")
    connection = _by_account(rows, identity["account_id"])
    if connection is None:
        connection = placeholder
    elif _busy(connection, datetime.now(UTC)):
        raise XboxError("connection_busy")
    elif placeholder is not None and placeholder is not connection:
        await session.delete(placeholder)
    if connection is None:
        connection = XboxConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    connection.account_id = identity["account_id"]
    connection.online_id = identity["online_id"]
    connection.link_mode = "signed_in"
    connection.credentials = seal(tokens)
    connection.connect_attempt = None
    connection.lease_token = None
    connection.lease_until = None
    await queue(session, connection, reset=True)
    return connection.id


async def connect_gamertag(
    session: AsyncSession, owner: int, generation: UUID, identity: dict[str, str]
) -> UUID:
    """Link a public gamertag beside any other identity; no credential of the owner's is held."""
    rows = await connections(session, owner, generation, lock=True)
    connection = _by_account(rows, identity["account_id"])
    if connection is not None and connection.credentials is not None:
        return connection.id  # Already signed in for this account: keep the richer link.
    if connection is not None and _busy(connection, datetime.now(UTC)):
        raise XboxError("connection_busy")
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


async def queue_all(session: AsyncSession, owner: int, generation: UUID) -> None:
    rows = [c for c in await connections(session, owner, generation, lock=True) if linked(c)]
    if not rows:
        raise XboxError("reauth_required")
    for connection in rows:
        await queue(session, connection)


async def queue_one(
    session: AsyncSession, owner: int, generation: UUID, connection_id: UUID
) -> None:
    connection = await owned(session, owner, generation, connection_id, lock=True)
    if connection is None or not linked(connection):
        raise XboxError("connection_not_found")
    await queue(session, connection)


async def release_attempt(
    session: AsyncSession, owner: int, generation: UUID, connection_id: UUID, attempt: UUID
) -> None:
    """Drop a failed sign-in reservation so the worker and a retry are not held up."""
    connection = await owned(session, owner, generation, connection_id, lock=True)
    if connection is not None and connection.connect_attempt == attempt:
        connection.connect_attempt = None
        connection.lease_until = None


async def disconnect(
    session: AsyncSession, owner: int, generation: UUID, connection_id: UUID | None = None
) -> None:
    """Remove one identity, or every identity and pending reservation when no id is given."""
    if connection_id is None:
        rows = await connections(session, owner, generation, lock=True)
    else:
        connection = await owned(session, owner, generation, connection_id, lock=True)
        if connection is None:
            raise XboxError("connection_not_found")
        rows = [connection]
    for connection in rows:
        await session.delete(connection)
    if rows:
        await bump_ingestion_revision(session, owner, expected_auth_generation=generation)


def _stream_view(stream: XboxStream, online_id: str | None) -> Data:
    return {
        "kind": stream.kind,
        "status": stream.status,
        "error_code": stream.error_code,
        "last_success_at": stream.last_success_at,
        "next_attempt_at": stream.available_at,
        "connection_id": str(stream.connection_id),
        "online_id": online_id,
    }


async def status(session: AsyncSession, owner: int, generation: UUID) -> Data:
    rows = [c for c in await connections(session, owner, generation) if linked(c)]
    reader_row = await reader(session)
    if not rows:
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
            "connections": [],
        }
    ids = [c.id for c in rows]
    tags = {c.id: c.online_id for c in rows}
    streams = (
        await session.scalars(
            select(XboxStream)
            .where(XboxStream.connection_id.in_(ids))
            .order_by(XboxStream.connection_id, XboxStream.kind)
        )
    ).all()
    per_counts: dict[UUID, dict[str, int]] = {c.id: {} for c in rows}
    for connection_id, kind, count in (
        await session.execute(
            select(XboxEvidence.connection_id, XboxEvidence.kind, func.count())
            .where(XboxEvidence.connection_id.in_(ids))
            .group_by(XboxEvidence.connection_id, XboxEvidence.kind)
        )
    ).all():
        per_counts[connection_id][kind] = count
    achieved = (
        select(XboxEvidence.connection_id, func.count())
        .where(
            XboxEvidence.connection_id.in_(ids),
            XboxEvidence.kind == "achievement",
            XboxEvidence.data["unlocked"].astext == "true",
        )
        .group_by(XboxEvidence.connection_id)
    )
    for block in per_counts.values():
        block["unlocked"] = 0
        block["quarantined_unlocks"] = 0
    for connection_id, count in (await session.execute(achieved)).all():
        per_counts[connection_id]["unlocked"] = count
    for connection_id, count in (
        await session.execute(
            achieved.where(XboxEvidence.data["time_unlocked_quarantine"].astext.is_not(None))
        )
    ).all():
        per_counts[connection_id]["quarantined_unlocks"] = count
    counts: dict[str, int] = {}
    for block in per_counts.values():
        for kind, count in block.items():
            counts[kind] = counts.get(kind, 0) + count
    titles = (
        await session.scalars(
            select(XboxEvidence)
            .where(XboxEvidence.connection_id.in_(ids), XboxEvidence.kind == "title")
            .order_by(
                XboxEvidence.data["last_unlock"].astext.desc().nullslast(),
                XboxEvidence.source_key,
                XboxEvidence.connection_id,
            )
            .limit(50)
        )
    ).all()
    minutes: dict[tuple[UUID, str], int | None] = {}
    if titles:
        for stat in await session.scalars(
            select(XboxEvidence).where(
                XboxEvidence.connection_id.in_(ids),
                XboxEvidence.kind == "stat",
                XboxEvidence.source_key.in_(tuple({t.source_key for t in titles})),
            )
        ):
            minutes[(stat.connection_id, stat.source_key)] = stat.data.get("minutes_played")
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
                XboxEvidence.connection_id.in_(ids),
                XboxEvidence.kind == "achievement",
                XboxEvidence.data["unlocked"].astext == "true",
            )
            .order_by(
                XboxEvidence.data["time_unlocked"].astext.desc().nullslast(),
                XboxEvidence.source_key,
                XboxEvidence.connection_id,
            )
            .limit(10)
        )
    ).all()
    # The signed-in identity fronts the card; a gamertag-only link fronts itself.
    primary = next((c for c in rows if c.link_mode == "signed_in"), rows[0])
    return {
        "connected": True,
        "configured": configured(),
        "online_id": primary.online_id,
        "link_mode": primary.link_mode,
        "reader": reader_status(owner, reader_row),
        "counts": counts,
        "streams": [_stream_view(s, tags.get(s.connection_id)) for s in streams],
        "titles": [
            {
                **t.data,
                "source_key": t.source_key,
                "observed_at": t.observed_at,
                "minutes_played": minutes.get((t.connection_id, t.source_key)),
                "connection_id": str(t.connection_id),
                "online_id": tags.get(t.connection_id),
            }
            for t in titles
        ],
        "recent_achievements": [
            {
                **a.data,
                "source_key": a.source_key,
                "title_name": t.data.get("name") if t is not None else None,
                "online_id": tags.get(a.connection_id),
            }
            for a, t in achievements
        ],
        "connections": [
            {
                "id": str(c.id),
                "online_id": c.online_id,
                "link_mode": c.link_mode,
                "created_at": c.created_at,
                "counts": per_counts[c.id],
                "streams": [
                    _stream_view(s, c.online_id) for s in streams if s.connection_id == c.id
                ],
            }
            for c in rows
        ],
    }


async def evidence_page(
    session: AsyncSession, owner: int, generation: UUID, kind: str, after: str = ""
) -> Data:
    """Records of every identity, identity by identity, each in source-key order.

    The cursor is ``<connection id>/<source key>``; the same key under two identities is
    two records.
    """
    rows = [c for c in await connections(session, owner, generation) if linked(c)]
    if not rows:
        return {"items": [], "next": None}
    query = select(XboxEvidence).where(
        XboxEvidence.connection_id.in_([c.id for c in rows]), XboxEvidence.kind == kind
    )
    if after:
        head, _, key = after.partition("/")
        try:
            cursor = UUID(head)
        except ValueError:
            return {"items": [], "next": None}
        query = query.where(
            or_(
                XboxEvidence.connection_id > cursor,
                and_(XboxEvidence.connection_id == cursor, XboxEvidence.source_key > key),
            )
        )
    page = (
        await session.scalars(
            query.order_by(XboxEvidence.connection_id, XboxEvidence.source_key).limit(101)
        )
    ).all()
    return {
        "items": [
            {
                "connection_id": str(r.connection_id),
                "source_key": r.source_key,
                "observed_at": r.observed_at,
                "data": r.data,
            }
            for r in page[:100]
        ],
        "next": f"{page[99].connection_id}/{page[99].source_key}" if len(page) > 100 else None,
    }
