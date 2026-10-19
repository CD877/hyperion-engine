import json
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from hyperion.config import get_settings
from hyperion.data_versions import bump_ingestion_revision, lock_account
from hyperion.gog.client import Data, GogError
from hyperion.models.gog import GogConnection, GogEvidence, GogStream

STREAMS = ("games", "achievements")
# Connecting is two paced public page reads; the reservation only has to outlive them.
CONNECT_WINDOW = timedelta(seconds=120)


def cipher() -> Fernet:
    """Private-profile fallback seam only; the public route never seals anything."""
    try:
        return Fernet(get_settings().gog_token_key.get_secret_value().encode())
    except (ValueError, TypeError):
        raise GogError("connector_not_configured") from None


def seal(credentials: Data) -> bytes:
    return cipher().encrypt(json.dumps(credentials).encode())


def unseal(value: bytes) -> Data:
    try:
        return cast(Data, json.loads(cipher().decrypt(value)))
    except (InvalidToken, ValueError):
        raise GogError("reauth_required") from None


def configured() -> bool:
    return True  # The public route needs no app registration and no key.


def fallback_configured() -> bool:
    return bool(get_settings().gog_token_key.get_secret_value())


async def owned(
    session: AsyncSession, owner: int, generation: UUID, *, lock: bool = False
) -> GogConnection | None:
    await lock_account(session, owner, expected_auth_generation=generation, read=not lock)
    query = select(GogConnection).where(
        GogConnection.steam_id == owner, GogConnection.auth_generation == generation
    )
    if lock:
        query = query.with_for_update()
    return cast(
        GogConnection | None,
        await session.scalar(query.execution_options(populate_existing=True)),
    )


async def reserve(session: AsyncSession, owner: int, generation: UUID) -> tuple[UUID, UUID]:
    connection = await owned(session, owner, generation, lock=True)
    now = datetime.now(UTC)
    if (
        connection
        and connection.lease_token is not None
        and connection.lease_until
        and connection.lease_until > now
    ):
        raise GogError("connection_busy")
    if connection is None:
        connection = GogConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    # A newer attempt supersedes an abandoned connect; the old one can no longer complete.
    connection.connect_attempt = uuid4()
    connection.lease_token = None
    connection.lease_until = now + CONNECT_WINDOW
    return connection.id, connection.connect_attempt


async def connect_verified(
    session: AsyncSession,
    owner: int,
    generation: UUID,
    identity: dict[str, str],
    expected_id: UUID | None,
    attempt: UUID | None = None,
    credentials: bytes | None = None,
) -> UUID:
    connection = await owned(session, owner, generation, lock=True)
    if expected_id is not None and (connection is None or connection.id != expected_id):
        raise GogError("connection_changed")
    if attempt is not None and (connection is None or connection.connect_attempt != attempt):
        raise GogError("connection_changed")
    if connection and connection.account_id not in (None, identity["account_id"]):
        raise GogError("different_gog_account")
    if connection is None:
        connection = GogConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    connection.account_id = identity["account_id"]
    connection.online_id = identity["online_id"]
    connection.credentials = credentials  # None for the public route.
    connection.connect_attempt = None
    connection.lease_token = None
    connection.lease_until = None
    await queue(session, connection, reset=True)
    return connection.id


async def queue(session: AsyncSession, connection: GogConnection, *, reset: bool = False) -> None:
    streams = {
        s.kind: s
        for s in (
            await session.scalars(select(GogStream).where(GogStream.connection_id == connection.id))
        ).all()
    }
    for kind in STREAMS:
        stream = streams.get(kind)
        if stream is None:
            stream = GogStream(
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
    """Drop a failed connect reservation so the worker and a retry are not held up."""
    connection = await owned(session, owner, generation, lock=True)
    if connection and connection.id == connection_id and connection.connect_attempt == attempt:
        connection.connect_attempt = None
        connection.lease_until = None


async def disconnect(session: AsyncSession, owner: int, generation: UUID) -> None:
    connection = await owned(session, owner, generation, lock=True)
    if connection:
        await session.delete(connection)
        await bump_ingestion_revision(session, owner, expected_auth_generation=generation)


def linked(connection: GogConnection | None) -> bool:
    return connection is not None and connection.account_id is not None


async def status(session: AsyncSession, owner: int, generation: UUID) -> Data:
    connection = await owned(session, owner, generation)
    if not linked(connection):
        return {
            "connected": False,
            "configured": configured(),
            "online_id": None,
            "counts": {},
            "streams": [],
            "games": [],
            "recent_achievements": [],
        }
    assert connection is not None
    streams = (
        await session.scalars(
            select(GogStream)
            .where(GogStream.connection_id == connection.id)
            .order_by(GogStream.kind)
        )
    ).all()
    counts: dict[str, int | None] = {
        kind: count
        for kind, count in (
            await session.execute(
                select(GogEvidence.kind, func.count())
                .where(GogEvidence.connection_id == connection.id)
                .group_by(GogEvidence.kind)
            )
        ).all()
    }
    unlocked = (
        select(func.count())
        .select_from(GogEvidence)
        .where(
            GogEvidence.connection_id == connection.id,
            GogEvidence.kind == "achievement",
            GogEvidence.data["unlocked"].astext == "true",
        )
    )
    counts["unlocked"] = await session.scalar(unlocked)
    counts["quarantined_unlocks"] = await session.scalar(
        unlocked.where(GogEvidence.data["unlock_time_quarantine"].astext.is_not(None))
    )
    games = (
        await session.scalars(
            select(GogEvidence)
            .where(GogEvidence.connection_id == connection.id, GogEvidence.kind == "game")
            .order_by(
                GogEvidence.data["last_session"].astext.desc().nullslast(),
                GogEvidence.source_key,
            )
            .limit(50)
        )
    ).all()
    game = aliased(GogEvidence)
    achievements = (
        await session.execute(
            select(GogEvidence, game)
            .outerjoin(
                game,
                (game.connection_id == GogEvidence.connection_id)
                & (game.kind == "game")
                & (game.source_key == GogEvidence.data["game_id"].astext),
            )
            .where(
                GogEvidence.connection_id == connection.id,
                GogEvidence.kind == "achievement",
                GogEvidence.data["unlocked"].astext == "true",
            )
            .order_by(
                GogEvidence.data["unlock_time"].astext.desc().nullslast(),
                GogEvidence.source_key,
            )
            .limit(10)
        )
    ).all()
    return {
        "connected": True,
        "configured": configured(),
        "online_id": connection.online_id,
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
        "games": [
            {**g.data, "source_key": g.source_key, "observed_at": g.observed_at} for g in games
        ],
        "recent_achievements": [
            {
                **a.data,
                "source_key": a.source_key,
                "game_title": g.data.get("title") if g is not None else None,
            }
            for a, g in achievements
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
            select(GogEvidence)
            .where(
                GogEvidence.connection_id == connection.id,
                GogEvidence.kind == kind,
                GogEvidence.source_key > after,
            )
            .order_by(GogEvidence.source_key)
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
