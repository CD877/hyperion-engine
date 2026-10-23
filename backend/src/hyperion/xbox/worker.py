"""One bounded provider page per durable lease; account locks never span network I/O.

Streams and phases (checkpointed, resumable):

* ``titles``: ``titles`` (Xbox One and later history, continuation-paged) ->
  ``legacy_titles`` (the Xbox 360 history, a separate contract-version-1 walk; a refused
  surface is recorded as ``legacy_history=unavailable`` and skipped) -> ``stats``
  (MinutesPlayed in batches over stored titles; an absent stat is stored as unknown, never
  zero; Xbox 360 titles have no service config ID and are never asked) -> done.
* ``achievements``: the same two history walks, so this stream never depends on the other
  having run -> ``details`` (next stored title) -> ``achievement`` (per-title, continuation-
  paged; v1 endpoint for Xbox 360 titles) -> ... -> done.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Protocol, TypedDict
from uuid import UUID, uuid4

import httpx
from sqlalchemy import case, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.data_versions import AccountChanged, bump_ingestion_revision, lock_account
from hyperion.models.xbox import XboxConnection, XboxEvidence, XboxStream
from hyperion.xbox.client import (
    Data,
    Tokens,
    XboxClient,
    XboxError,
    earned_entries,
    merge_earned,
    minutes_played,
    normalize,
    page_token,
)
from hyperion.xbox.service import reader_tokens, seal, unseal

Factory = async_sessionmaker[AsyncSession]
Rows = list[tuple[str, str, Data]]
STATS_BATCH = 50
TERMINAL = (
    "reauth_required",
    "connector_not_configured",
    "private_or_unavailable",
    "malformed_response",
    "xbox_profile_required",
    "xbox_adult_account_required",
    "xbox_profile_unavailable",
    "reader_not_configured",
    "reader_reauth_required",
)


class Provider(Protocol):
    async def refresh(self, refresh_token: str) -> Tokens: ...
    async def titles(
        self, token: str, xuid: str, continuation: str | None, *, legacy: bool = False
    ) -> Data: ...
    async def achievements(
        self, token: str, xuid: str, title_id: str, *, legacy: bool, continuation: str | None
    ) -> Data: ...
    async def earned_achievements(
        self, token: str, xuid: str, title_id: str, continuation: str | None
    ) -> Data: ...
    async def stats(self, token: str, xuid: str, scids: list[str]) -> Data: ...


class Job(TypedDict):
    connection_id: UUID
    owner: int
    generation: UUID
    lease: UUID
    stream_id: UUID
    kind: str
    checkpoint: Data
    credentials: bytes | None
    account_id: str
    link_mode: str


async def claim(factory: Factory, now: datetime) -> Job | None:
    async with factory.begin() as session:
        candidate = (
            await session.execute(
                select(
                    XboxConnection.id,
                    XboxConnection.steam_id,
                    XboxConnection.auth_generation,
                    XboxStream.id.label("stream_id"),
                )
                .join(XboxStream, XboxStream.connection_id == XboxConnection.id)
                .where(
                    or_(
                        XboxConnection.credentials.is_not(None),
                        XboxConnection.link_mode == "gamertag",
                    ),
                    XboxConnection.account_id.is_not(None),
                    or_(XboxConnection.connect_attempt.is_(None), XboxConnection.lease_until < now),
                    XboxStream.available_at <= now,
                    or_(XboxConnection.lease_until.is_(None), XboxConnection.lease_until < now),
                )
                .order_by(XboxStream.available_at, XboxStream.kind)
                .limit(1)
            )
        ).first()
        if candidate is None:
            return None
        await lock_account(
            session, candidate.steam_id, expected_auth_generation=candidate.auth_generation
        )
        connection = await session.scalar(
            select(XboxConnection)
            .where(XboxConnection.id == candidate.id)
            .with_for_update(skip_locked=True)
        )
        if (
            connection is None
            or (connection.credentials is None and connection.link_mode != "gamertag")
            or connection.account_id is None
            or (connection.lease_until and connection.lease_until >= now)
        ):
            return None
        connection.connect_attempt = None
        stream = await session.get(XboxStream, candidate.stream_id)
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
            "account_id": connection.account_id,
            "link_mode": connection.link_mode,
        }


async def fenced(session: AsyncSession, job: Job, now: datetime) -> XboxConnection:
    await lock_account(session, job["owner"], expected_auth_generation=job["generation"])
    connection = await session.scalar(
        select(XboxConnection).where(XboxConnection.id == job["connection_id"]).with_for_update()
    )
    if (
        connection is None
        or connection.lease_token != job["lease"]
        or (connection.lease_until is None or connection.lease_until < now)
    ):
        raise XboxError("connection_changed")
    return connection


async def stored_titles(factory: Factory, job: Job, after: str, limit: int) -> list[XboxEvidence]:
    async with factory() as session:
        return list(
            await session.scalars(
                select(XboxEvidence)
                .where(
                    XboxEvidence.connection_id == job["connection_id"],
                    XboxEvidence.kind == "title",
                    XboxEvidence.source_key > after,
                )
                .order_by(XboxEvidence.source_key)
                .limit(limit)
            )
        )


def _guard_page(rows: Rows, checkpoint: Data) -> set[str]:
    # A shifting/repeated page cannot claim a complete import, even across slices.
    keys = {row[1] for row in rows}
    seen = set(checkpoint.get("seen_keys", []))
    if len(keys) != len(rows) or keys & seen or len(seen | keys) > 20_000:
        raise XboxError("malformed_response")
    return seen | keys


def _clear_page(checkpoint: Data) -> None:
    for field in ("seen_keys", "continuation", "title", "legacy", "earned"):
        checkpoint.pop(field, None)


# Bound on one Xbox 360 title's earned list held in the checkpoint between pages.
MAX_EARNED = 2_000


def _after_titles(job: Job) -> str:
    return "stats" if job["kind"] == "titles" else "details"


async def fetch_slice(
    factory: Factory, provider: Provider, job: Job, token: str, now: datetime
) -> tuple[Rows, Data, bool]:
    checkpoint = dict(job["checkpoint"])
    phase = checkpoint.get("phase", "titles")
    continuation = checkpoint.get("continuation") or None
    xuid = job["account_id"]
    if phase in ("titles", "legacy_titles"):
        legacy = phase == "legacy_titles"
        try:
            body = await provider.titles(token, xuid, continuation, legacy=legacy)
        except XboxError as error:
            # The modern walk has already succeeded for this account, so a refused legacy
            # surface means no Xbox 360 history is offered, not a private profile.
            if legacy and error.code == "private_or_unavailable":
                _clear_page(checkpoint)
                checkpoint.update(phase=_after_titles(job), after="", legacy_history="unavailable")
                return [], checkpoint, False
            raise
        items = body.get("titles")
        if not isinstance(items, list):
            raise XboxError("malformed_response")
        next_token = page_token(body, continuation or "")
        rows: Rows = [("title", *normalize("title", item, observed_at=now)) for item in items]
        seen = _guard_page(rows, checkpoint)
        if next_token is not None:
            checkpoint.update(phase=phase, continuation=next_token, seen_keys=sorted(seen))
            return rows, checkpoint, False
        _clear_page(checkpoint)
        if legacy:
            checkpoint.update(phase=_after_titles(job), after="")
        else:
            # Xbox 360 titles are listed only by the contract-version-1 history: walk it next.
            checkpoint.update(phase="legacy_titles")
        return rows, checkpoint, False
    if phase == "stats":
        titles = await stored_titles(factory, job, checkpoint.get("after", ""), STATS_BATCH)
        if not titles:
            return [], checkpoint, True
        requested = {
            title.data["service_config_id"]: title.source_key
            for title in titles
            if isinstance(title.data.get("service_config_id"), str)
        }
        rows = []
        if requested:
            found = minutes_played(await provider.stats(token, xuid, list(requested)))
            for scid, title_id in requested.items():
                rows.append(
                    (
                        "stat",
                        title_id,
                        {
                            "title_id": title_id,
                            "service_config_id": scid,
                            "name": "MinutesPlayed",
                            "minutes_played": found.get(scid),  # Absent is unknown, never 0.
                        },
                    )
                )
        checkpoint.update(phase="stats", after=titles[-1].source_key)
        return rows, checkpoint, False
    if phase == "details":
        titles = await stored_titles(factory, job, checkpoint.get("after", ""), 1)
        if not titles:
            return [], checkpoint, True
        legacy = titles[0].data.get("platform") == "Xbox360"
        checkpoint.update(title=titles[0].source_key, legacy=legacy, continuation=None)
        if legacy and titles[0].data.get("earned_achievements") != 0:
            # Xbox 360 definitions never carry earned state: read this player's earned list
            # in full first, so no definition row is written without it.
            checkpoint.update(phase="earned", earned={})
            phase = "earned"
        else:
            if legacy:
                checkpoint.update(earned={})  # The history summary says nothing is earned.
            checkpoint.update(phase="achievement")
            phase = "achievement"
        continuation = None
    if phase == "earned":
        title_id = str(checkpoint["title"])
        try:
            body = await provider.earned_achievements(token, xuid, title_id, continuation)
        except XboxError as error:
            if error.code == "private_or_unavailable":
                # Never write the title as unearned when its earned list was refused.
                _clear_page(checkpoint)
                checkpoint.update(phase="details", after=title_id, partial="private_or_unavailable")
                return [], checkpoint, False
            raise
        page_earned = earned_entries(body.get("achievements"))
        next_token = page_token(body, continuation or "")
        earned = dict(checkpoint.get("earned") or {})
        if page_earned.keys() & earned.keys() or len(earned) + len(page_earned) > MAX_EARNED:
            raise XboxError("malformed_response")
        earned.update(page_earned)
        if next_token is not None:
            checkpoint.update(continuation=next_token, earned=earned)
            return [], checkpoint, False
        checkpoint.update(phase="achievement", continuation=None, earned=earned)
        return [], checkpoint, False
    if phase == "achievement":
        title_id = str(checkpoint["title"])
        if checkpoint.get("legacy") and not isinstance(checkpoint.get("earned"), dict):
            # A walk interrupted before earned state existed (an older checkpoint): restart
            # this title so it cannot be written half merged.
            checkpoint.pop("seen_keys", None)
            checkpoint.update(phase="earned", continuation=None, earned={})
            return [], checkpoint, False
        try:
            body = await provider.achievements(
                token,
                xuid,
                title_id,
                legacy=bool(checkpoint.get("legacy")),
                continuation=continuation,
            )
        except XboxError as error:
            if error.code == "private_or_unavailable":
                _clear_page(checkpoint)
                checkpoint.update(phase="details", after=title_id, partial="private_or_unavailable")
                return [], checkpoint, False
            raise
        items = body.get("achievements")
        if not isinstance(items, list):
            raise XboxError("malformed_response")
        next_token = page_token(body, continuation or "")
        if checkpoint.get("legacy"):
            earned_map = checkpoint["earned"]
            items = [merge_earned(item, earned_map) for item in items]
        rows = [
            ("achievement", *normalize("achievement", item, title_id, observed_at=now))
            for item in items
        ]
        seen = _guard_page(rows, checkpoint)
        if next_token is not None:
            checkpoint.update(continuation=next_token, seen_keys=sorted(seen))
            return rows, checkpoint, False
        _clear_page(checkpoint)
        checkpoint.update(phase="details", after=title_id)
        return rows, checkpoint, False
    raise XboxError("malformed_response")


async def store_rows(session: AsyncSession, job: Job, rows: Rows, now: datetime) -> None:
    if rows:
        await bump_ingestion_revision(
            session, job["owner"], expected_auth_generation=job["generation"]
        )
    for kind, key, data in rows:
        observations = [(kind, key)]
        if kind == "stat":
            observations.append(("timepoint", key + ":" + now.date().isoformat()))
        for record_kind, record_key in observations:
            statement = insert(XboxEvidence).values(
                id=uuid4(),
                steam_id=job["owner"],
                auth_generation=job["generation"],
                connection_id=job["connection_id"],
                kind=record_kind,
                source_key=record_key,
                data=data,
                observed_at=now,
            )
            set_: dict[str, object] = {
                "data": statement.excluded.data,
                "observed_at": statement.excluded.observed_at,
            }
            if record_kind == "achievement":
                # An earned achievement is permanent. Microsoft's contract-1
                # titleachievements endpoint has returned every Xbox 360 achievement of a
                # title as locked (2002 placeholder time) minutes after returning them
                # unlocked, while the title history kept reporting them earned (live,
                # 2026-10-23). A later locked read therefore never revokes an unlock
                # already observed: the earlier row, data and observed_at, stands.
                revoking = (XboxEvidence.data["unlocked"].astext == "true") & (
                    statement.excluded.data["unlocked"].astext == "false"
                )
                set_ = {
                    "data": case((revoking, XboxEvidence.data), else_=statement.excluded.data),
                    "observed_at": case(
                        (revoking, XboxEvidence.observed_at), else_=statement.excluded.observed_at
                    ),
                }
            await session.execute(
                statement.on_conflict_do_update(constraint="uq_xbox_evidence", set_=set_)
            )


async def execute(factory: Factory, provider: Provider, job: Job, now: datetime) -> None:
    error_code = None
    rows: Rows = []
    checkpoint, done = dict(job["checkpoint"]), False
    try:
        async with asyncio.timeout(90):
            if job["link_mode"] == "gamertag":
                # Public lookups run with Hyperion's reader credential, never the owner's.
                tokens = await reader_tokens(factory, provider, now)
            else:
                if job["credentials"] is None:
                    raise XboxError("reauth_required")
                tokens = unseal(job["credentials"])
                if datetime.fromisoformat(tokens["expires_at"]) <= now + timedelta(seconds=120):
                    if datetime.fromisoformat(tokens["refresh_expires_at"]) <= now:
                        raise XboxError("reauth_required")
                    tokens = await provider.refresh(tokens["refresh_token"])
                    async with factory.begin() as session:
                        connection = await fenced(session, job, datetime.now(UTC))
                        connection.credentials = seal(tokens)
            rows, checkpoint, done = await fetch_slice(
                factory, provider, job, tokens["access_token"], now
            )
    except XboxError as error:
        error_code = error.code
    except TimeoutError:
        error_code = "provider_unavailable"
    except (TypeError, ValueError, KeyError, OverflowError):
        # Unexpected optional provider values must not strand a running lease.
        error_code = "malformed_response"
    async with factory.begin() as session:
        connection = await fenced(session, job, datetime.now(UTC))
        stream = await session.get(XboxStream, job["stream_id"])
        if stream is None:
            raise XboxError("connection_changed")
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
                await execute(factory, XboxClient(http), job, now)
        return True
    except AccountChanged:
        return False
    except XboxError as error:
        if error.code == "connection_changed":
            return False
        raise
