"""One bounded public page per durable lease; account locks never span network I/O.

Streams and phases (checkpointed per page and per game, resumable):

* ``games``: ``games`` (``/games/stats?page=n`` until the declared page count or an
  empty page) -> done. Playtime is stored as reported; absent means unknown, never 0.
* ``achievements``: ``games`` (the same walk, so this stream never depends on the other
  having run) -> ``details`` (next stored game with achievement support) ->
  ``achievement`` (that game's public page) -> ... -> done. A changed page shape or an
  unavailable page fails that single game and the stream finishes as ``partial``.

GOG is a website, not an API: the provider paces itself, and a rate limit or outage
re-queues the stream with backoff instead of hammering the profile.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Protocol, TypedDict
from uuid import UUID, uuid4

import httpx
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.data_versions import AccountChanged, bump_ingestion_revision, lock_account
from hyperion.gog.client import Data, GogClient, GogError, normalize, stats_page
from hyperion.models.gog import GogConnection, GogEvidence, GogStream

Factory = async_sessionmaker[AsyncSession]
Rows = list[tuple[str, str, Data]]
DETAILS_BATCH = 50
MAX_PAGES = 200
TERMINAL = (
    "reauth_required",
    "connector_not_configured",
    "private_profile",
    "profile_not_found",
    "malformed_response",
)
# Failures that belong to one game page, not to the profile: skip it, finish partial.
PER_GAME = ("malformed_response", "private_or_unavailable")


class Provider(Protocol):
    """Public-profile reads. A private-profile fallback implements the same surface."""

    async def profile(self, username: str) -> dict[str, str]: ...
    async def games(self, username: str, page: int) -> Data: ...
    async def achievements(self, username: str, game_id: str, user_id: str) -> list[Data]: ...


class Job(TypedDict):
    connection_id: UUID
    owner: int
    generation: UUID
    lease: UUID
    stream_id: UUID
    kind: str
    checkpoint: Data
    account_id: str
    online_id: str
    credentials: bytes | None  # Reserved for the private fallback; None on the public route.


async def claim(factory: Factory, now: datetime) -> Job | None:
    async with factory.begin() as session:
        candidate = (
            await session.execute(
                select(
                    GogConnection.id,
                    GogConnection.steam_id,
                    GogConnection.auth_generation,
                    GogStream.id.label("stream_id"),
                )
                .join(GogStream, GogStream.connection_id == GogConnection.id)
                .where(
                    GogConnection.account_id.is_not(None),
                    GogConnection.online_id.is_not(None),
                    or_(GogConnection.connect_attempt.is_(None), GogConnection.lease_until < now),
                    GogStream.available_at <= now,
                    or_(GogConnection.lease_until.is_(None), GogConnection.lease_until < now),
                )
                .order_by(GogStream.available_at, GogStream.kind)
                .limit(1)
            )
        ).first()
        if candidate is None:
            return None
        await lock_account(
            session, candidate.steam_id, expected_auth_generation=candidate.auth_generation
        )
        connection = await session.scalar(
            select(GogConnection)
            .where(GogConnection.id == candidate.id)
            .with_for_update(skip_locked=True)
        )
        if (
            connection is None
            or connection.account_id is None
            or connection.online_id is None
            or (connection.lease_until and connection.lease_until >= now)
        ):
            return None
        connection.connect_attempt = None
        stream = await session.get(GogStream, candidate.stream_id)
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
            "account_id": connection.account_id,
            "online_id": connection.online_id,
            "credentials": connection.credentials,
        }


async def fenced(session: AsyncSession, job: Job, now: datetime) -> GogConnection:
    await lock_account(session, job["owner"], expected_auth_generation=job["generation"])
    connection = await session.scalar(
        select(GogConnection).where(GogConnection.id == job["connection_id"]).with_for_update()
    )
    if (
        connection is None
        or connection.lease_token != job["lease"]
        or (connection.lease_until is None or connection.lease_until < now)
    ):
        raise GogError("connection_changed")
    return connection


async def stored_games(factory: Factory, job: Job, after: str, limit: int) -> list[GogEvidence]:
    async with factory() as session:
        return list(
            await session.scalars(
                select(GogEvidence)
                .where(
                    GogEvidence.connection_id == job["connection_id"],
                    GogEvidence.kind == "game",
                    GogEvidence.source_key > after,
                )
                .order_by(GogEvidence.source_key)
                .limit(limit)
            )
        )


def _guard_page(rows: Rows, checkpoint: Data) -> set[str]:
    # A shifting/repeated page cannot claim a complete import, even across slices.
    keys = {row[1] for row in rows}
    seen = set(checkpoint.get("seen_keys", []))
    if len(keys) != len(rows) or keys & seen or len(seen | keys) > 20_000:
        raise GogError("malformed_response")
    return seen | keys


def _clear_page(checkpoint: Data) -> None:
    for field in ("seen_keys", "page", "game"):
        checkpoint.pop(field, None)


async def fetch_slice(
    factory: Factory, provider: Provider, job: Job, now: datetime
) -> tuple[Rows, Data, bool]:
    checkpoint = dict(job["checkpoint"])
    phase = checkpoint.get("phase", "games")
    username, user_id = job["online_id"], job["account_id"]
    if phase == "games":
        page = checkpoint.get("page", 1)
        if type(page) is not int or not 1 <= page <= MAX_PAGES:
            raise GogError("malformed_response")
        items, pages = stats_page(await provider.games(username, page))
        rows: Rows = [
            ("game", *normalize("game", item, user_id, observed_at=now)) for item in items
        ]
        seen = _guard_page(rows, checkpoint)
        last = not items or (pages is not None and page >= pages)
        if not last:
            checkpoint.update(phase="games", page=page + 1, seen_keys=sorted(seen))
            return rows, checkpoint, False
        _clear_page(checkpoint)
        if job["kind"] == "games":
            return rows, checkpoint, True
        checkpoint.update(phase="details", after="")
        return rows, checkpoint, False
    if phase == "details":
        games = await stored_games(factory, job, checkpoint.get("after", ""), DETAILS_BATCH)
        if not games:
            return [], checkpoint, True
        # Skip games GOG marks without achievements; they would only cost a page read.
        wanted = next((g for g in games if g.data.get("achievement_support") is not False), None)
        if wanted is None:
            checkpoint.update(phase="details", after=games[-1].source_key)
            return [], checkpoint, False
        checkpoint.update(phase="achievement", game=wanted.source_key)
        phase = "achievement"
    if phase == "achievement":
        game_id = str(checkpoint["game"])
        try:
            entries = await provider.achievements(username, game_id, user_id)
            rows = [
                ("achievement", *normalize("achievement", entry, user_id, game_id, observed_at=now))
                for entry in entries
            ]
            if len({row[1] for row in rows}) != len(rows):
                raise GogError("malformed_response")
        except GogError as error:
            if error.code not in PER_GAME:
                raise
            _clear_page(checkpoint)
            checkpoint.update(phase="details", after=game_id, partial=error.code)
            return [], checkpoint, False
        _clear_page(checkpoint)
        checkpoint.update(phase="details", after=game_id)
        return rows, checkpoint, False
    raise GogError("malformed_response")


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
            statement = insert(GogEvidence).values(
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
                    constraint="uq_gog_evidence",
                    set_={
                        "data": statement.excluded.data,
                        "observed_at": statement.excluded.observed_at,
                    },
                )
            )


async def execute(factory: Factory, provider: Provider, job: Job, now: datetime) -> None:
    error_code = None
    rows: Rows = []
    checkpoint, done = dict(job["checkpoint"]), False
    try:
        async with asyncio.timeout(90):
            rows, checkpoint, done = await fetch_slice(factory, provider, job, now)
    except GogError as error:
        error_code = error.code
    except TimeoutError:
        error_code = "provider_unavailable"
    except (TypeError, ValueError, KeyError, OverflowError):
        # Unexpected optional provider values must not strand a running lease.
        error_code = "malformed_response"
    async with factory.begin() as session:
        connection = await fenced(session, job, datetime.now(UTC))
        stream = await session.get(GogStream, job["stream_id"])
        if stream is None:
            raise GogError("connection_changed")
        if error_code:
            stream.attempts += 1
            stream.error_code = error_code
            terminal = error_code in TERMINAL or stream.attempts >= 5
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
                await execute(factory, GogClient(http), job, now)
        return True
    except AccountChanged:
        return False
    except GogError as error:
        if error.code == "connection_changed":
            return False
        raise
