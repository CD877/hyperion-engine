"""One bounded provider page per durable lease; account locks never span network I/O."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol, TypedDict
from uuid import UUID, uuid4

import httpx
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.data_versions import AccountChanged, bump_ingestion_revision, lock_account
from hyperion.models.psn import PsnConnection, PsnEvidence, PsnStream
from hyperion.psn.client import Data, PsnClient, PsnError, Tokens, normalize, page_offset
from hyperion.psn.identities import mint_source_identities
from hyperion.psn.service import seal, unseal

Factory = async_sessionmaker[AsyncSession]
Rows = list[tuple[str, str, Data]]
log = logging.getLogger(__name__)


class Provider(Protocol):
    async def get(self, token: str, path: str, **params: Any) -> Data: ...
    async def refresh(self, refresh_token: str) -> Tokens: ...


class Job(TypedDict):
    connection_id: UUID
    owner: int
    generation: UUID
    lease: UUID
    stream_id: UUID
    kind: str
    checkpoint: Data
    credentials: bytes


async def claim(factory: Factory, now: datetime) -> Job | None:
    async with factory.begin() as session:
        candidate = (
            await session.execute(
                select(
                    PsnConnection.id,
                    PsnConnection.steam_id,
                    PsnConnection.auth_generation,
                    PsnStream.id.label("stream_id"),
                )
                .join(PsnStream, PsnStream.connection_id == PsnConnection.id)
                .where(
                    PsnConnection.credentials.is_not(None),
                    or_(PsnConnection.connect_attempt.is_(None), PsnConnection.lease_until < now),
                    PsnStream.available_at <= now,
                    or_(PsnConnection.lease_until.is_(None), PsnConnection.lease_until < now),
                )
                .order_by(PsnStream.available_at, PsnStream.kind)
                .limit(1)
            )
        ).first()
        if candidate is None:
            return None
        await lock_account(
            session, candidate.steam_id, expected_auth_generation=candidate.auth_generation
        )
        connection = await session.scalar(
            select(PsnConnection)
            .where(PsnConnection.id == candidate.id)
            .with_for_update(skip_locked=True)
        )
        if (
            connection is None
            or connection.credentials is None
            or (connection.lease_until and connection.lease_until >= now)
        ):
            return None
        connection.connect_attempt = None
        stream = await session.get(PsnStream, candidate.stream_id)
        if stream is None or stream.available_at > now:
            return None
        if stream.status in ("succeeded", "partial", "blocked", "failed"):
            stream.checkpoint = {}
            stream.attempts = 0
            stream.error_code = None
        connection.lease_token = uuid4()
        connection.lease_until = now + timedelta(seconds=120)
        stream.status = "running"
        return {
            "connection_id": connection.id,
            "owner": connection.steam_id,
            "generation": connection.auth_generation,
            "lease": connection.lease_token,
            "stream_id": stream.id,
            "kind": stream.kind,
            "checkpoint": dict(stream.checkpoint),
            "credentials": connection.credentials,
        }


async def fenced(session: AsyncSession, job: Job, now: datetime) -> PsnConnection:
    await lock_account(session, job["owner"], expected_auth_generation=job["generation"])
    connection = await session.scalar(
        select(PsnConnection).where(PsnConnection.id == job["connection_id"]).with_for_update()
    )
    if (
        connection is None
        or connection.lease_token != job["lease"]
        or (connection.lease_until is None or connection.lease_until < now)
    ):
        raise PsnError("connection_changed")
    return connection


async def fetch_slice(
    factory: Factory, provider: Provider, job: Job, token: str
) -> tuple[Rows, Data, bool]:
    checkpoint = dict(job["checkpoint"])
    phase = checkpoint.get("phase", "games" if job["kind"] == "games" else "titles")
    offset = checkpoint.get("offset", 0)
    namespace = ""
    if phase == "details":
        async with factory() as session:
            title = await session.scalar(
                select(PsnEvidence)
                .where(
                    PsnEvidence.connection_id == job["connection_id"],
                    PsnEvidence.kind == "title",
                    PsnEvidence.source_key > checkpoint.get("after", ""),
                )
                .order_by(PsnEvidence.source_key)
                .limit(1)
            )
        if title is None:
            return [], checkpoint, True
        checkpoint.update(phase="definition", title=title.source_key, offset=0)
        phase, offset = "definition", 0
    if phase == "games":
        path, list_key, kind = "/gamelist/v2/users/me/titles", "titles", "game"
        params: dict[str, str] = {}
    elif phase == "titles":
        path, list_key, kind = "/trophy/v1/users/me/trophyTitles", "trophyTitles", "title"
        params = {}
    elif phase in ("definition", "earning"):
        namespace = checkpoint["title"]
        service, title_id = namespace.split(":", 1)
        prefix = "/users/me" if phase == "earning" else ""
        path = f"/trophy/v1{prefix}/npCommunicationIds/{title_id}/trophyGroups/all/trophies"
        list_key, kind, params = "trophies", phase, {"npServiceName": service}
    else:
        raise PsnError("malformed_response")
    try:
        body = await provider.get(token, path, limit=100, offset=offset, **params)
    except PsnError as error:
        if phase in ("definition", "earning") and error.code == "private_or_unavailable":
            checkpoint.update(
                phase="details", after=namespace, offset=0, partial="private_or_unavailable"
            )
            return [], checkpoint, False
        raise
    items = body.get(list_key)
    if not isinstance(items, list):
        raise PsnError("malformed_response")
    next_offset = page_offset(body, offset, len(items))
    rows = [(kind, *normalize(kind, item, namespace)) for item in items]
    # A shifting/repeated page cannot claim a complete import, even across slices.
    keys = {row[1] for row in rows}
    seen = set(checkpoint.get("seen_keys", []))
    if len(keys) != len(rows) or keys & seen or len(seen | keys) > 20_000:
        raise PsnError("malformed_response")
    if next_offset is not None:
        checkpoint.update(phase=phase, offset=next_offset, seen_keys=sorted(seen | keys))
        return rows, checkpoint, False
    checkpoint.pop("seen_keys", None)
    if phase == "games":
        return rows, checkpoint, True
    if phase == "titles":
        checkpoint.update(phase="details", offset=0, after="")
    elif phase == "definition":
        checkpoint.update(phase="earning", offset=0)
    else:
        checkpoint.update(phase="details", after=namespace, offset=0)
    return rows, checkpoint, False


async def store_rows(session: AsyncSession, job: Job, rows: Rows, now: datetime) -> None:
    if rows:
        await bump_ingestion_revision(
            session, job["owner"], expected_auth_generation=job["generation"]
        )
    for kind, key, data in rows:
        observations = [(kind, key)]
        if kind == "game":
            observations.append(("timepoint", key + ":" + now.date().isoformat()))
        for record_kind, record_key in observations:
            statement = insert(PsnEvidence).values(
                id=uuid4(),
                steam_id=job["owner"],
                auth_generation=job["generation"],
                connection_id=job["connection_id"],
                kind=record_kind,
                source_key=record_key,
                data=data,
                observed_at=now,
            )
            await session.execute(
                statement.on_conflict_do_update(
                    constraint="uq_psn_evidence",
                    set_={
                        "data": statement.excluded.data,
                        "observed_at": statement.excluded.observed_at,
                    },
                )
            )
    if any(kind in ("game", "title") for kind, _, _ in rows):
        # Same fenced transaction behind a savepoint: provider evidence always commits,
        # and a failed derivation is retried by the next import or explicit backfill.
        try:
            async with session.begin_nested():
                await mint_source_identities(
                    session, job["owner"], job["generation"], job["connection_id"]
                )
        except Exception as error:
            log.error("psn.source_identity_failed", extra={"error_class": type(error).__name__})


async def execute(factory: Factory, provider: Provider, job: Job, now: datetime) -> None:
    error_code = None
    rows: Rows = []
    checkpoint, done = dict(job["checkpoint"]), False
    try:
        async with asyncio.timeout(90):
            tokens = unseal(job["credentials"])
            if datetime.fromisoformat(tokens["expires_at"]) <= now + timedelta(seconds=120):
                if datetime.fromisoformat(tokens["refresh_expires_at"]) <= now:
                    raise PsnError("reauth_required")
                tokens = await provider.refresh(tokens["refresh_token"])
                async with factory.begin() as session:
                    connection = await fenced(session, job, datetime.now(UTC))
                    connection.credentials = seal(tokens)
            rows, checkpoint, done = await fetch_slice(
                factory, provider, job, tokens["access_token"]
            )
    except PsnError as error:
        error_code = error.code
    except TimeoutError:
        error_code = "provider_unavailable"
    except (TypeError, ValueError, KeyError, OverflowError):
        # Unexpected optional provider values must not strand a running lease.
        error_code = "malformed_response"
    async with factory.begin() as session:
        connection = await fenced(session, job, datetime.now(UTC))
        stream = await session.get(PsnStream, job["stream_id"])
        if stream is None:
            raise PsnError("connection_changed")
        if error_code:
            stream.attempts += 1
            stream.error_code = error_code
            terminal = (
                error_code
                in (
                    "reauth_required",
                    "connector_not_configured",
                    "private_or_unavailable",
                    "malformed_response",
                )
                or stream.attempts >= 5
            )
            stream.status = "blocked" if terminal else "queued"
            stream.available_at = now + timedelta(
                seconds=86400 if terminal else min(3600, 60 * 2**stream.attempts)
            )
        else:
            await store_rows(session, job, rows, now)
            stream.checkpoint = checkpoint
            stream.attempts = 0
            stream.error_code = checkpoint.get("partial")
            stream.status = ("partial" if stream.error_code else "succeeded") if done else "queued"
            stream.available_at = now + timedelta(seconds=86400 if done else 1)
            if done and not stream.error_code:
                stream.last_success_at = now
        connection.lease_until = None
        connection.lease_token = None


async def run_one(
    factory: Factory, provider: Provider | None = None, *, now: datetime | None = None
) -> bool:
    now = now or datetime.now(UTC)
    try:
        job = await claim(factory, now)
        if job is None:
            return False
        if provider is not None:
            await execute(factory, provider, job, now)
        else:
            async with httpx.AsyncClient() as http:
                await execute(factory, PsnClient(http), job, now)
        return True
    except AccountChanged:
        return False
    except PsnError as error:
        if error.code == "connection_changed":
            return False
        raise
