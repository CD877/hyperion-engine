"""Generation-fenced two-phase saved runs with durable renewable claims.

input_loader is a trusted server dependency: read a consistent already-built
snapshot and current versions/dismissals, without providers or expensive builds.
Production routes use recommendation_runs.inputs; injected loaders remain internal test seams.
There is deliberately no synthetic default generator or body-selected identity.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Protocol, cast
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import event, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import ORMExecuteState, Session
from sqlalchemy.sql.dml import Insert

from hyperion.auth.models import User
from hyperion.catalog.identities import identities_for_app_ids
from hyperion.catalog.identity_contracts import CatalogIdentityOut
from hyperion.config import get_settings
from hyperion.entitlements.quota import count_successful_forced_runs
from hyperion.models.catalog_feature import CatalogFeature
from hyperion.models.recommendation_run import (
    GenerationClaim as ClaimRow,
)
from hyperion.models.recommendation_run import (
    RecommendationImpression,
    RecommendationRequest,
    RecommendationRun,
)
from hyperion.private_api_contract import GenerationBusy, QuickCheckOut, QuotaExceeded
from hyperion.recommendation_runs import repository as repo
from hyperion.recommendation_runs.schemas import (
    QuotaOut,
    RunCreate,
    RunEnvelope,
    RunFreshnessOut,
    RunOut,
)
from hyperion.recommender.contracts import (
    GeneratedRun,
    GenerationClaim,
    GenerationKey,
    RankingInputs,
    RunRequest,
)

log = logging.getLogger(__name__)
LEASE_SECONDS = 120
HEARTBEAT_SECONDS = 20
WAIT_SECONDS = 2.0
POLL_SECONDS = 0.05


@dataclass(frozen=True)
class CapturedInputs:
    ranking: RankingInputs
    policy_version: str


class InputLoader(Protocol):
    async def __call__(
        self,
        session: AsyncSession,
        steam_id: int,
        request: RunRequest,
        *,
        expected_auth_generation: UUID,
    ) -> CapturedInputs: ...


class ProfilePreparationRequired(Exception):
    """A current profile is missing; leave the short transaction before building."""


class InputPreparer(Protocol):
    async def __call__(
        self,
        factory: async_sessionmaker[AsyncSession],
        steam_id: int,
        now: datetime,
        *,
        expected_auth_generation: UUID,
    ) -> None: ...


class IdentityLoader(Protocol):
    async def __call__(
        self,
        session: AsyncSession,
        steam_id: int,
        request: RunRequest,
        *,
        expected_auth_generation: UUID,
    ) -> GenerationKey: ...


class QuickCheckLoader(Protocol):
    async def __call__(
        self,
        session: AsyncSession,
        steam_id: int,
        picked: frozenset[int],
        now: datetime,
        *,
        expected_auth_generation: UUID,
    ) -> list[QuickCheckOut]: ...


Generator = Callable[[AsyncSession, int, RunRequest, RankingInputs], Awaitable[GeneratedRun]]


@dataclass(frozen=True)
class RunResult:
    created: bool
    run: RunOut


def _error(status: int, code: str) -> HTTPException:
    return HTTPException(status, detail={"code": code})


def _busy() -> HTTPException:
    return HTTPException(
        503, detail=GenerationBusy(retry_after_seconds=2).model_dump(), headers={"Retry-After": "2"}
    )


async def _account(
    session: AsyncSession, steam_id: int, generation: UUID, *, write: bool = False
) -> None:
    found = await session.scalar(
        select(User.auth_generation)
        .where(User.steam_id == steam_id, User.auth_generation == generation)
        .with_for_update(read=not write)
    )
    if found is None:
        raise _error(401, "account_changed")
    from hyperion.privacy.journal import check_generation

    await check_generation(generation)


def _request(request: RunCreate, now: datetime) -> RunRequest:
    return RunRequest(
        request.request_id, request.mode, request.context, now, request.force_refresh, request.scope
    )


def _key(captured: CapturedInputs, request: RunRequest, *, forced: bool = False) -> GenerationKey:
    inputs = captured.ranking
    return GenerationKey(
        inputs.auth_generation,
        inputs.profile_snapshot.profile_version,
        inputs.catalog_version,
        inputs.profile_snapshot.builder_version,
        captured.policy_version,
        inputs.prefs_revision,
        inputs.state_revision,
        inputs.active_dismissal_digest,
        request.as_of.date().isoformat(),
        request.mode,
        request.scope,
        request.context,
        request.request_id if forced and request.force_refresh else None,
    )


async def _capture(
    loader: InputLoader | None,
    session: AsyncSession,
    steam_id: int,
    request: RunRequest,
    generation: UUID,
) -> CapturedInputs:
    if loader is None:
        raise _error(503, "run_inputs_unavailable")
    captured = await loader(session, steam_id, request, expected_auth_generation=generation)
    if captured.ranking.auth_generation != generation:
        raise _error(401, "account_changed")
    if captured.ranking.profile_snapshot.profile.steam_id != steam_id:
        raise repo.ContractError("profile owner")
    if not captured.policy_version:
        raise repo.ContractError("policy missing")
    return captured


async def _read_stored_content(session: AsyncSession, row: RecommendationRun) -> repo.StoredContent:
    try:
        return await repo.read_saved_content(session, row)
    except (ValueError, TypeError):
        log.error("saved_run_contract_error")
        raise _error(502, "run_contract_error") from None


async def _read(session: AsyncSession, row: RecommendationRun) -> RunOut:
    return (await _read_stored_content(session, row)).run


async def _replay(
    session: AsyncSession, steam_id: int, generation: UUID, request: RunCreate
) -> RecommendationRun | None:
    alias = await repo.find_request(session, steam_id, generation, request.request_id)
    if alias is None:
        return None
    if alias.payload_hash != repo.payload_hash(request):
        raise _error(409, "request_conflict")
    row = await repo.find_run(session, steam_id, generation, alias.run_id)
    if row is None:
        raise repo.ContractError("request without run")
    log.info(
        "run.request_replay",
        extra={
            "operation_id": str(request.request_id),
            "run_id": str(row.id),
            "request_replay": True,
        },
    )
    return row


async def _success(
    session: AsyncSession,
    steam_id: int,
    generation: UUID,
    request: RunCreate,
    row: RecommendationRun,
    now: datetime,
    *,
    created: bool = False,
) -> RunResult:
    run = await _read(session, row)
    await repo.touch_request(session, steam_id, generation, request, row, now)
    from hyperion.data_versions import record_app_activity

    await record_app_activity(session, steam_id, now, expected_auth_generation=generation)
    return RunResult(created, run)


async def _prepare(
    factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    request: RunCreate,
    generation: UUID,
    loader: InputLoader | None,
    clock: Callable[[], datetime],
) -> tuple[RunRequest, CapturedInputs, GenerationClaim | None] | RunResult:
    async with factory.begin() as session:
        await _account(session, steam_id, generation, write=True)
        now = clock()
        replay = await _replay(session, steam_id, generation, request)
        if replay is not None:
            return await _success(session, steam_id, generation, request, replay, now)
        # A new request uses post-lock time on every poll. Historical same-ID
        # replay above intentionally retains the original immutable run.
        internal = _request(request, now)
        captured = await _capture(loader, session, steam_id, internal, generation)
        key = _key(captured, internal)
        if not request.force_refresh:
            cached = await repo.find_cached(session, steam_id, generation, key.normalized_key)
            if cached is not None:
                return await _success(session, steam_id, generation, request, cached, now)
        claim_key = _key(captured, internal, forced=True).normalized_key
        row = await session.scalar(
            select(ClaimRow).where(
                ClaimRow.steam_id == steam_id,
                ClaimRow.auth_generation == generation,
                ClaimRow.normalized_key == claim_key,
            )
        )
        if row is not None and row.status == "succeeded":
            completed = await repo.find_run(session, steam_id, generation, cast(UUID, row.run_id))
            if completed is None:
                raise repo.ContractError("claim without run")
            return await _success(session, steam_id, generation, request, completed, now)
        if row is not None and row.status == "running" and row.lease_until > now:
            return internal, captured, None
        token, until = uuid4(), now + timedelta(seconds=LEASE_SECONDS)
        if row is None:
            row = ClaimRow(
                id=uuid4(),
                steam_id=steam_id,
                auth_generation=generation,
                normalized_key=claim_key,
                lease_token=token,
                lease_until=until,
                attempt_count=1,
                status="running",
            )
            session.add(row)
        else:
            row.lease_token = token
            row.lease_until = until
            row.attempt_count += 1
            row.status = "running"
        await session.flush()
        return (
            internal,
            captured,
            GenerationClaim(row.id, generation, claim_key, token, until, row.attempt_count),
        )


async def _release(factory: async_sessionmaker[AsyncSession], claim: GenerationClaim) -> None:
    async with factory.begin() as session:
        await session.execute(
            update(ClaimRow)
            .where(
                ClaimRow.id == claim.claim_id,
                ClaimRow.auth_generation == claim.auth_generation,
                ClaimRow.lease_token == claim.lease_token,
                ClaimRow.status == "running",
            )
            .values(status="failed")
        )


async def _heartbeat(
    factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    claim: GenerationClaim,
    clock: Callable[[], datetime],
) -> None:
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        async with factory.begin() as session:
            await _account(session, steam_id, claim.auth_generation, write=True)
            now = clock()
            renewed = await session.scalar(
                update(ClaimRow)
                .where(
                    ClaimRow.id == claim.claim_id,
                    ClaimRow.lease_token == claim.lease_token,
                    ClaimRow.status == "running",
                    ClaimRow.lease_until > now,
                )
                .values(lease_until=now + timedelta(seconds=LEASE_SECONDS))
                .returning(ClaimRow.id)
            )
            if renewed is None:
                raise _busy()


def _guard_public_transaction(session: AsyncSession) -> None:
    """Trusted generator seam: inserts of shared features, never private writes.

    Cover ORM flush and execute(DML) paths; raw SQL/early commits are not part of
    this callable contract. This is an internal invariant, not a SQL sandbox.
    """

    def before_flush(sync: Session, context: object, instances: object) -> None:
        if (
            sync.dirty
            or sync.deleted
            or any(not isinstance(row, CatalogFeature) for row in sync.new)
        ):
            raise repo.ContractError("generator private write")

    def before_execute(state: ORMExecuteState) -> None:
        if state.is_select:
            return
        stmt = state.statement
        if not isinstance(stmt, Insert) or stmt.table.name != "catalog_features":
            raise repo.ContractError("generator non-public SQL")

    def before_commit(sync: Session) -> None:
        if not sync.info.get("validated_public_features"):
            raise repo.ContractError("generator owns no commit boundary")

    event.listen(session.sync_session, "before_flush", before_flush)
    event.listen(session.sync_session, "do_orm_execute", before_execute)
    event.listen(session.sync_session, "before_commit", before_commit)


async def _generate(
    factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    internal: RunRequest,
    captured: CapturedInputs,
    generate: Generator,
    claim: GenerationClaim,
    clock: Callable[[], datetime],
) -> repo.PreparedRun:
    async def work() -> repo.PreparedRun:
        # No user lock spans generation. Successful validated shared public
        # feature inserts commit here; private writes wait for finalization.
        async with factory() as session:
            _guard_public_transaction(session)
            generated = await generate(session, steam_id, internal, captured.ranking)
            generated = repo.validate_generated(generated, internal)
            if not generated.items:
                from hyperion.private_api_contract import NoEligibleCandidates

                owned = captured.ranking.current_owned_app_ids
                reason_code = "no_eligible_in_scope"
                reason = "Review your scope or preferences and try again."
                suggested_scope = None
                if (
                    internal.scope != "either"
                    and owned is None
                    and (internal.scope == "discovery" or not captured.ranking.library_app_ids)
                ):
                    reason_code = "membership_unknown"
                    reason = (
                        "Library membership is unknown. Sync or explicitly explore with Either."
                    )
                    suggested_scope = "either"
                elif (
                    internal.scope == "library"
                    and owned == frozenset()
                    and not captured.ranking.library_app_ids
                ):
                    reason_code = "empty_library"
                    reason = "The imported library is empty. Choose Either to explore."
                    suggested_scope = "either"
                elif "no_usable_evidence" in generated.notes:
                    reason_code = "no_usable_evidence"
                    reason = "No usable candidates are available for this scope and evidence."
                raise HTTPException(
                    409,
                    detail=NoEligibleCandidates.model_validate(
                        dict(
                            scope=internal.scope,
                            reason_code=reason_code,
                            reason=reason,
                            suggested_scope=suggested_scope,
                        )
                    ).model_dump(mode="json"),
                )
            prepared = await repo.prepare(
                session,
                steam_id,
                internal,
                captured.ranking,
                generated,
                _key(captured, internal),
                clock(),
            )
            session.info["validated_public_features"] = True
            await session.commit()
            return prepared

    worker = asyncio.create_task(work())
    heartbeat = asyncio.create_task(_heartbeat(factory, steam_id, claim, clock))
    try:
        done, _ = await asyncio.wait((worker, heartbeat), return_when=asyncio.FIRST_COMPLETED)
        if heartbeat in done:
            await heartbeat
        return await worker
    finally:
        for task in (worker, heartbeat):
            if not task.done():
                task.cancel()
        await asyncio.gather(worker, heartbeat, return_exceptions=True)


async def _quota(session: AsyncSession, steam_id: int, now: datetime) -> QuotaOut:
    used = await count_successful_forced_runs(session, steam_id, now.astimezone(UTC).date())
    settings = get_settings()
    limit = settings.free_tier_refresh_limit_per_day
    tomorrow = datetime.combine(
        now.astimezone(UTC).date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC
    )
    return QuotaOut(
        limit=limit,
        used=used,
        remaining=max(0, limit - used),
        resets_at=tomorrow,
        unlimited=settings.testing_unlimited_refreshes,
    )


async def _finalize(
    factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    request: RunCreate,
    internal: RunRequest,
    captured: CapturedInputs,
    generated: repo.PreparedRun,
    claim: GenerationClaim,
    loader: InputLoader | None,
    clock: Callable[[], datetime],
) -> RunResult | None:
    generation = claim.auth_generation
    async with factory.begin() as session:
        await _account(session, steam_id, generation, write=True)
        now = clock()
        row = await session.scalar(
            select(ClaimRow).where(
                ClaimRow.id == claim.claim_id,
                ClaimRow.auth_generation == generation,
                ClaimRow.lease_token == claim.lease_token,
                ClaimRow.status == "running",
                ClaimRow.lease_until > now,
            )
        )
        if row is None:
            raise _busy()
        replay = await _replay(session, steam_id, generation, request)
        if replay is not None:
            row.status, row.run_id = "succeeded", replay.id
            return await _success(session, steam_id, generation, request, replay, now)
        current_request = replace(internal, as_of=now)
        current = await _capture(loader, session, steam_id, current_request, generation)
        key = _key(captured, internal)
        if (
            _key(current, current_request).normalized_key != key.normalized_key
            or current.ranking.profile_snapshot.source_contributions
            != captured.ranking.profile_snapshot.source_contributions
            or current.ranking.profile_snapshot.profile.external_sources
            != captured.ranking.profile_snapshot.profile.external_sources
            or current.ranking.uncertain_app_ids != captured.ranking.uncertain_app_ids
            or (
                request.force_refresh
                and current.ranking.previous_suggested_app_ids
                != captured.ranking.previous_suggested_app_ids
            )
        ):
            row.status = "failed"
            return None
        if not request.force_refresh:
            cached = await repo.find_cached(session, steam_id, generation, key.normalized_key)
            if cached is not None:
                row.status, row.run_id = "succeeded", cached.id
                return await _success(session, steam_id, generation, request, cached, now)
        if request.force_refresh:
            quota = await _quota(session, steam_id, now)
            if not quota.unlimited and quota.remaining == 0:
                retry = max(1, int((quota.resets_at - now).total_seconds()))
                raise HTTPException(
                    429,
                    detail=QuotaExceeded(quota=quota, retry_after_seconds=retry).model_dump(
                        mode="json"
                    ),
                    headers={"Retry-After": str(retry)},
                )
        saved = await repo.persist(session, generated)
        row.status, row.run_id = "succeeded", saved.id
        return await _success(session, steam_id, generation, request, saved, now, created=True)


async def _create_or_reuse_run(
    session_factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    request: RunCreate,
    generate: Generator,
    now: datetime,
    *,
    expected_auth_generation: UUID,
    input_loader: InputLoader | None = None,
    input_preparer: InputPreparer | None = None,
) -> RunResult:
    _request(request, now)  # Reject non-UTC server timestamps before starting work.
    started = monotonic()

    def clock() -> datetime:
        return now + timedelta(seconds=monotonic() - started)

    conflicts = preparations = 0
    while conflicts < 2:
        wait_until = monotonic() + WAIT_SECONDS
        claim = None
        try:
            while True:
                prepared = await _prepare(
                    session_factory,
                    steam_id,
                    request,
                    expected_auth_generation,
                    input_loader,
                    clock,
                )
                if isinstance(prepared, RunResult):
                    return prepared
                internal, captured, claim = prepared
                if claim is not None:
                    break
                if monotonic() >= wait_until:
                    raise _busy()
                await asyncio.sleep(POLL_SECONDS)
            generated = await _generate(
                session_factory, steam_id, internal, captured, generate, claim, clock
            )
            result = await _finalize(
                session_factory,
                steam_id,
                request,
                internal,
                captured,
                generated,
                claim,
                input_loader,
                clock,
            )
            if result is not None:
                return result
            conflicts += 1
        except BaseException as error:
            if claim is not None:
                # Cancellation is still an unsuccessful run; token CAS cannot
                # release a replacement worker's lease. A DB outage leaves expiry recovery.
                with suppress(Exception):
                    await asyncio.shield(_release(session_factory, claim))
            if isinstance(error, ProfilePreparationRequired) and input_preparer is not None:
                if preparations >= 2:
                    raise _error(409, "inputs_changed") from None
                preparations += 1
                from hyperion.profile.service import InputsChanged

                try:
                    await input_preparer(
                        session_factory,
                        steam_id,
                        clock(),
                        expected_auth_generation=expected_auth_generation,
                    )
                except InputsChanged:
                    if preparations >= 2:
                        raise _error(409, "inputs_changed") from None
                continue
            if isinstance(error, (ValueError, TypeError)):
                log.error("saved_run_contract_error")
                raise _error(502, "run_contract_error") from None
            raise
    raise _error(409, "inputs_changed")


async def create_or_reuse_run(
    session_factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    request: RunCreate,
    generate: Generator,
    now: datetime,
    *,
    expected_auth_generation: UUID,
    input_loader: InputLoader | None = None,
    input_preparer: InputPreparer | None = None,
) -> RunResult:
    """Emit only committed outcome metadata around the existing canonical operation."""
    from hyperion.observability.logging import operation_fields

    started = monotonic()
    try:
        result = await _create_or_reuse_run(
            session_factory,
            steam_id,
            request,
            generate,
            now,
            expected_auth_generation=expected_auth_generation,
            input_loader=input_loader,
            input_preparer=input_preparer,
        )
    except BaseException as exc:
        log.warning(
            "run.complete",
            extra=operation_fields(
                steam_id=steam_id,
                operation_id=str(request.request_id),
                duration_ms=int((monotonic() - started) * 1000),
                terminal_status="failed",
                error_category=type(exc).__name__[:64],
                quota_spent=0,
                failure_without_spend=1,
            ),
        )
        raise
    log.info(
        "run.complete",
        extra=operation_fields(
            steam_id=steam_id,
            operation_id=str(request.request_id),
            run_id=str(result.run.run_id),
            version_key=result.run.versions.profile_version,
            duration_ms=int((monotonic() - started) * 1000),
            terminal_status="succeeded",
            cache_hit=not result.created,
            quota_spent=int(result.created and request.force_refresh),
            failure_without_spend=0,
        ),
    )
    return result


async def get_run(
    session: AsyncSession, steam_id: int, run_id: UUID, *, expected_auth_generation: UUID
) -> RunOut | None:
    await _account(session, steam_id, expected_auth_generation)
    row = await repo.find_run(session, steam_id, expected_auth_generation, run_id)
    return await _read(session, row) if row is not None else None


async def get_current_run(
    session: AsyncSession, steam_id: int, *, expected_auth_generation: UUID
) -> RunOut | None:
    await _account(session, steam_id, expected_auth_generation)
    run_id = await session.scalar(
        select(RecommendationRequest.run_id)
        .where(
            RecommendationRequest.steam_id == steam_id,
            RecommendationRequest.auth_generation == expected_auth_generation,
        )
        .order_by(RecommendationRequest.last_requested_at.desc())
        .limit(1)
    )
    return (
        await get_run(session, steam_id, run_id, expected_auth_generation=expected_auth_generation)
        if run_id is not None
        else None
    )


async def get_owned_impression(
    session: AsyncSession,
    steam_id: int,
    run_id: UUID,
    impression_id: UUID,
    *,
    expected_auth_generation: UUID,
) -> RecommendationImpression | None:
    await _account(session, steam_id, expected_auth_generation)
    return cast(
        RecommendationImpression | None,
        await session.scalar(
            select(RecommendationImpression).where(
                RecommendationImpression.steam_id == steam_id,
                RecommendationImpression.auth_generation == expected_auth_generation,
                RecommendationImpression.run_id == run_id,
                RecommendationImpression.id == impression_id,
            )
        ),
    )


def _cited_source_features(run: RunOut) -> dict[int, str]:
    """Collect evidence-cited (app_id, feature_hash) pairs from issued typed facts.

    Only pairs the generator already verified (source_features links) qualify;
    free-text reasons are never parsed. Bounded by the issued snapshot caps.
    """
    pairs: dict[int, str] = {}
    for item in run.items:
        facts = item.explanation.get("facts")
        if not isinstance(facts, list):
            continue
        for fact in facts:
            if not isinstance(fact, dict):
                continue
            detail = fact.get("detail")
            if not isinstance(detail, dict):
                continue
            links = detail.get("source_features")
            if not isinstance(links, list):
                continue
            for link in links:
                if not isinstance(link, dict):
                    continue
                app_id, feature_hash = link.get("app_id"), link.get("feature_hash")
                if isinstance(app_id, int) and isinstance(feature_hash, str) and app_id != 0:
                    pairs[app_id] = feature_hash
                if len(pairs) >= 200:
                    return pairs
    return pairs


async def _cited_titles(session: AsyncSession, run: RunOut) -> dict[str, str]:
    """Resolve display titles for cited sources from immutable catalog features.

    A pair resolves only when the stored feature row still matches the linked
    app_id exactly; anything else is silently absent and the UI falls back to
    the issued reason text. This is a live envelope lookup, never run content.
    """
    pairs = _cited_source_features(run)
    if not pairs:
        return {}
    rows = await session.execute(
        select(CatalogFeature.app_id, CatalogFeature.feature_hash, CatalogFeature.name).where(
            CatalogFeature.feature_hash.in_(set(pairs.values()))
        )
    )
    titles: dict[str, str] = {}
    for app_id, feature_hash, name in rows:
        if pairs.get(app_id) == feature_hash and name:
            titles[str(app_id)] = name
    return titles


async def _catalog_identities(session: AsyncSession, run: RunOut) -> dict[str, CatalogIdentityOut]:
    """Live identities of the issued items; never part of the immutable run.

    A bounded read by legacy app_id. An item without an assigned identity is
    absent, and an invalid stored identity hides the metadata, never the run.
    """
    try:
        found = await identities_for_app_ids(session, {item.app_id for item in run.items})
    except ValueError:
        log.error("catalog_identity_contract_error")
        return {}
    return {str(app): identity for app, identity in sorted(found.items())}


async def build_run_response(
    session: AsyncSession,
    steam_id: int,
    run: RunOut,
    now: datetime,
    *,
    expected_auth_generation: UUID,
    input_loader: InputLoader | None = None,
    identity_loader: IdentityLoader | None = None,
    quick_check_loader: QuickCheckLoader | None = None,
) -> RunEnvelope:
    await _account(session, steam_id, expected_auth_generation)
    row = await repo.find_run(session, steam_id, expected_auth_generation, run.run_id)
    if row is None:
        raise _error(404, "no_saved_run")
    stored = await _read_stored_content(session, row)
    persisted = stored.run
    try:
        request = RunRequest(
            uuid4(), persisted.mode, persisted.context, now, False, persisted.scope
        )
        if identity_loader is not None:
            current = await identity_loader(
                session, steam_id, request, expected_auth_generation=expected_auth_generation
            )
            if current.auth_generation != expected_auth_generation:
                raise _error(401, "account_changed")
        else:
            captured = await _capture(
                input_loader, session, steam_id, request, expected_auth_generation
            )
            current = _key(captured, request)
        before = stored.generation_key
        checks = (
            (before.auth_generation != current.auth_generation, "account_changed"),
            (
                (before.profile_version, before.builder_version)
                != (current.profile_version, current.builder_version),
                "profile_changed",
            ),
            (before.catalog_version != current.catalog_version, "catalog_changed"),
            (before.policy_version != current.policy_version, "policy_changed"),
            (before.preferences_revision != current.preferences_revision, "preferences_changed"),
            (before.state_revision != current.state_revision, "game_state_changed"),
            (before.as_of_day != current.as_of_day, "as_of_day_changed"),
            (
                before.active_dismissal_digest != current.active_dismissal_digest,
                "dismissal_changed",
            ),
        )
        freshness = RunFreshnessOut.model_validate(
            dict(
                matches_current_inputs=not any(changed for changed, _ in checks),
                stale_reasons=[code for changed, code in checks if changed],
            )
        )
    except (ValueError, TypeError):
        log.error("saved_run_contract_error")
        raise _error(502, "run_contract_error") from None
    return RunEnvelope(
        run=persisted,
        quota=await _quota(session, steam_id, now),
        freshness=freshness,
        cited_titles=await _cited_titles(session, persisted),
        catalog_identities=await _catalog_identities(session, persisted),
        quick_check=(
            await quick_check_loader(
                session,
                steam_id,
                frozenset(item.app_id for item in persisted.items),
                now,
                expected_auth_generation=expected_auth_generation,
            )
            if quick_check_loader is not None
            else []
        ),
    )
