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
from hyperion.models.psn import PsnConnection, PsnEvidence, PsnStream
from hyperion.psn.client import Data, PsnError, Tokens
from hyperion.psn.identities import IdentityAnnotations, load_identity_annotations


def cipher() -> Fernet:
    try:
        return Fernet(get_settings().psn_token_key.get_secret_value().encode())
    except (ValueError, TypeError):
        raise PsnError("connector_not_configured") from None


def seal(tokens: Tokens) -> bytes:
    return cipher().encrypt(json.dumps(tokens).encode())


def unseal(value: bytes) -> Tokens:
    try:
        return cast(Tokens, json.loads(cipher().decrypt(value)))
    except (InvalidToken, ValueError):
        raise PsnError("reauth_required") from None


async def owned(
    session: AsyncSession, owner: int, generation: UUID, *, lock: bool = False
) -> PsnConnection | None:
    await lock_account(session, owner, expected_auth_generation=generation, read=not lock)
    query = select(PsnConnection).where(
        PsnConnection.steam_id == owner, PsnConnection.auth_generation == generation
    )
    if lock:
        query = query.with_for_update()
    return cast(
        PsnConnection | None, await session.scalar(query.execution_options(populate_existing=True))
    )


async def reserve(session: AsyncSession, owner: int, generation: UUID) -> tuple[UUID, UUID]:
    cipher()  # Fail before exchanging any credential when encryption is unavailable.
    connection = await owned(session, owner, generation, lock=True)
    if connection and connection.lease_until and connection.lease_until > datetime.now(UTC):
        raise PsnError("connection_busy")
    if connection is None:
        connection = PsnConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    connection.connect_attempt = uuid4()
    connection.lease_token = None
    connection.lease_until = datetime.now(UTC) + timedelta(seconds=120)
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
        raise PsnError("connection_changed")
    if attempt is not None and (connection is None or connection.connect_attempt != attempt):
        raise PsnError("connection_changed")
    if connection and connection.account_id not in (None, identity["account_id"]):
        raise PsnError("different_psn_account")
    if connection is None:
        connection = PsnConnection(steam_id=owner, auth_generation=generation)
        session.add(connection)
        await session.flush()
    connection.account_id = identity["account_id"]
    connection.online_id = identity["online_id"]
    connection.credentials = seal(tokens)
    connection.connect_attempt = None
    connection.lease_token = None
    connection.lease_until = None
    await queue(session, connection, reset=True)
    return connection.id


async def queue(session: AsyncSession, connection: PsnConnection, *, reset: bool = False) -> None:
    streams = {
        s.kind: s
        for s in (
            await session.scalars(select(PsnStream).where(PsnStream.connection_id == connection.id))
        ).all()
    }
    for kind in ("games", "trophies"):
        stream = streams.get(kind)
        if stream is None:
            stream = PsnStream(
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


async def disconnect(session: AsyncSession, owner: int, generation: UUID) -> None:
    connection = await owned(session, owner, generation, lock=True)
    if connection:
        await session.delete(connection)
        await bump_ingestion_revision(session, owner, expected_auth_generation=generation)


async def status(session: AsyncSession, owner: int, generation: UUID) -> Data:
    connection = await owned(session, owner, generation)
    configured = bool(get_settings().psn_token_key.get_secret_value())
    if connection is None or connection.credentials is None:
        return {
            "connected": False,
            "configured": configured,
            "streams": [],
            "counts": {},
            "games": [],
            "online_id": None,
        }
    streams = (
        await session.scalars(
            select(PsnStream)
            .where(PsnStream.connection_id == connection.id)
            .order_by(PsnStream.kind)
        )
    ).all()
    counts: dict[str, int | None] = {
        kind: count
        for kind, count in (
            await session.execute(
                select(PsnEvidence.kind, func.count())
                .where(PsnEvidence.connection_id == connection.id)
                .group_by(PsnEvidence.kind)
            )
        ).all()
    }
    counts["earned"] = await session.scalar(
        select(func.count())
        .select_from(PsnEvidence)
        .where(
            PsnEvidence.connection_id == connection.id,
            PsnEvidence.kind == "earning",
            PsnEvidence.data["earned"].astext == "true",
        )
    )
    identity = await load_identity_annotations(session, owner, generation, connection.id)
    history = identity.projection.history
    matches = {key: game.app_id for game in history.games for key in game.source_keys}
    counts.update(
        game_history=history.game_records,
        matched_games=len(history.games),
        matched_game_records=history.matched_records,
        excluded_game_records=history.excluded_records,
        profile_game_records=history.game_records,
        profile_games=len(history.games) + len(history.native_games),
        native_games=len(history.native_games),
        media_records=history.media_records,
        trophy_only_games=history.trophy_only_games,
    )
    games = (
        await session.scalars(
            select(PsnEvidence)
            .where(
                PsnEvidence.connection_id == connection.id,
                PsnEvidence.kind == "game",
                PsnEvidence.source_key.in_(tuple(history.source_keys)),
            )
            .order_by(
                PsnEvidence.data["lastPlayedDateTime"].astext.desc().nullslast(),
                PsnEvidence.source_key,
            )
            .limit(50)
        )
    ).all()
    unmatched = (
        await session.scalars(
            select(PsnEvidence)
            .where(
                PsnEvidence.connection_id == connection.id,
                PsnEvidence.kind == "game",
                PsnEvidence.source_key.in_(tuple(history.source_keys)),
                PsnEvidence.source_key.not_in(tuple(matches)),
            )
            .order_by(PsnEvidence.source_key)
            .limit(100)
        )
    ).all()
    definition = aliased(PsnEvidence)
    trophies = (
        await session.execute(
            select(PsnEvidence, definition)
            .outerjoin(
                definition,
                (definition.connection_id == PsnEvidence.connection_id)
                & (definition.source_key == PsnEvidence.source_key)
                & (definition.kind == "definition"),
            )
            .where(
                PsnEvidence.connection_id == connection.id,
                PsnEvidence.kind == "earning",
                PsnEvidence.data["earned"].astext == "true",
            )
            .order_by(
                PsnEvidence.data["earnedDateTime"].astext.desc().nullslast(), PsnEvidence.source_key
            )
            .limit(10)
        )
    ).all()
    return {
        "connected": True,
        "configured": configured,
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
        # Account-scoped identity annotations sit beside, never inside, raw provider data.
        "recent_trophies": [
            {
                **(d.data if d else {}),
                **e.data,
                "source_key": e.source_key,
                **identity.get("title", str(e.data.get("title_key", ""))),
            }
            for e, d in trophies
        ],
        "games": [
            {
                **g.data,
                "source_key": g.source_key,
                "observed_at": g.observed_at,
                "catalog_app_id": matches.get(g.source_key),
                "profile_included": g.source_key in history.source_keys,
                **identity.get("game", g.source_key),
            }
            for g in games
        ],
        "unmatched_games": [
            {
                "name": game.name,
                "source_key": game.source_keys[0],
                "category": "psn_trophy_game",
                "playtime_seconds": None,
                "lastPlayedDateTime": None,
                "catalog_app_id": None,
                "profile_included": True,
                "history_source": "trophies",
                **identity.get("title", game.source_keys[0].removeprefix("trophy-title:")),
            }
            for game in history.native_games
            if all(key.startswith("trophy-title:") for key in game.source_keys)
        ]
        + [
            {
                **g.data,
                "source_key": g.source_key,
                "catalog_app_id": None,
                "profile_included": True,
                **identity.get("game", g.source_key),
            }
            for g in unmatched
        ],
    }


def _evidence_identity(
    identity: IdentityAnnotations, kind: str, key: str, data: Data
) -> dict[str, object]:
    if kind == "game":
        return identity.get("game", key)
    if kind == "timepoint":
        return identity.get("game", key.rsplit(":", 1)[0])
    if kind == "title":
        return identity.get("title", key)
    # Trophy definitions and earnings carry their trophy-set namespace.
    return identity.get("title", str(data.get("title_key", "")))


async def evidence_page(
    session: AsyncSession, owner: int, generation: UUID, kind: str, after: str = ""
) -> Data:
    connection = await owned(session, owner, generation)
    if connection is None:
        return {"items": [], "next": None}
    identity = await load_identity_annotations(session, owner, generation, connection.id)
    rows = (
        await session.scalars(
            select(PsnEvidence)
            .where(
                PsnEvidence.connection_id == connection.id,
                PsnEvidence.kind == kind,
                PsnEvidence.source_key > after,
            )
            .order_by(PsnEvidence.source_key)
            .limit(101)
        )
    ).all()
    return {
        "items": [
            {
                "source_key": r.source_key,
                "observed_at": r.observed_at,
                "data": r.data,
                **_evidence_identity(identity, kind, r.source_key, r.data),
            }
            for r in rows[:100]
        ],
        "next": rows[99].source_key if len(rows) > 100 else None,
    }
