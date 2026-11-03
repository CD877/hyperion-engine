"""Bounded immutable snapshots and ownership-safe SQL persistence.

Public feature blobs already belong to the catalog producer. Runs reference
those immutable rows; they never copy catalog vectors or modify public features.
The service owns the transaction and the account lock through commit.
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, cast
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import Text, func, select
from sqlalchemy import cast as sql_cast
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.feature_contracts import StoreLink, canonical_json, platform_matches
from hyperion.catalog.store import load_public_features
from hyperion.models.recommendation_run import (
    RecommendationCandidateFeature,
    RecommendationImpression,
    RecommendationRequest,
    RecommendationRun,
)
from hyperion.private_api_contract import (
    ItemOut,
    RunCreate,
    RunOut,
    VersionsOut,
    issued_ownership_label,
)
from hyperion.recommender.contracts import (
    CandidateTrace,
    GeneratedItem,
    GeneratedRun,
    GenerationKey,
    RankingInputs,
    RunContext,
    RunRequest,
)

MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
_GENERATED = TypeAdapter(GeneratedRun)
_ITEM = TypeAdapter(GeneratedItem)
_CONTEXT = TypeAdapter(RunContext)


class ContractError(ValueError):
    """Sanitized at the service boundary; never include generator/private data in logs."""


class StoredContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["saved-run-v1"] = "saved-run-v1"
    run: RunOut
    generated: GeneratedRun
    generation_key: GenerationKey
    library_synced_at: datetime | None
    achievement_synced_at: datetime | None
    confirmed_timezone: str | None
    anchor_summaries: list[dict[str, object]]


def payload_hash(request: RunCreate) -> str:
    body = request.model_dump(mode="json", exclude={"request_id"})
    if request.context.platform == "all":
        body["context"].pop("platform", None)
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


def validate_generated(generated: GeneratedRun, request: RunRequest) -> GeneratedRun:
    # Round-trip validates frozen dataclasses too (validate_python(instance) does not).
    payload = _GENERATED.dump_python(generated, mode="json", warnings="error")
    encoded = canonical_json(payload)
    if len(encoded.encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise ContractError("snapshot size")
    result = _GENERATED.validate_json(encoded)
    if len(result.notes) > 20 or any(len(note) > 500 for note in result.notes):
        raise ContractError("notes bound")
    traces = {trace.app_id: trace for trace in result.candidate_snapshot}
    if len(traces) != len(result.candidate_snapshot):
        raise ContractError("duplicate candidate")
    for position, item in enumerate(result.items, 1):
        if item.rank != position or item.app_id not in traces or not traces[item.app_id].eligible:
            raise ContractError("presentation provenance")
        if item.pool != traces[item.app_id].pool:
            raise ContractError("trace ownership")
        if request.scope == "library" and item.pool != "owned":
            raise ContractError("library scope")
        if request.scope == "discovery" and item.pool != "unowned":
            raise ContractError("discovery scope")
        if len(item.shown_reason) > 500 or len(item.reasons) > 20:
            raise ContractError("reason bound")
        if any(len(reason) > 500 for reason in item.reasons):
            raise ContractError("reason bound")
    assessments = (
        *result.context_assessments,
        *(assessment for item in result.items for assessment in item.context_assessments),
    )
    if any(len(assessment.reason) > 500 for assessment in assessments):
        raise ContractError("assessment bound")
    return result


def read_content(row: RecommendationRun) -> StoredContent:
    encoded = canonical_json(row.content)
    if len(encoded.encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise ContractError("snapshot size")
    content = StoredContent.model_validate_json(encoded)
    run = content.run
    validate_generated(
        content.generated,
        RunRequest(UUID(int=0), run.mode, run.context, run.as_of, row.force_refresh, run.scope),
    )
    if len(content.anchor_summaries) > 10:
        raise ContractError("anchor bound")
    if (
        run.run_id != row.id
        or content.generation_key.auth_generation != row.auth_generation
        or content.generated.policy_version != row.policy_version
        or content.generated.sampling_seed != row.sampling_seed
    ):
        raise ContractError("snapshot provenance")
    if (
        run.notes != list(content.generated.notes)
        or run.context_assessments != content.generated.context_assessments
    ):
        raise ContractError("issued evidence")
    if (
        run.created_at != row.created_at
        or run.as_of != row.as_of
        or run.mode != row.mode
        or run.scope != row.scope
        or run.versions.model_dump(mode="json") != row.versions
        or content.generation_key.normalized_key != row.cache_key
    ):
        raise ContractError("run metadata")
    if len(run.items) != len(content.generated.items):
        raise ContractError("item count")
    for public, private in zip(run.items, content.generated.items, strict=True):
        if (public.app_id, public.rank, public.shown_reason, public.pool) != (
            private.app_id,
            private.rank,
            private.shown_reason,
            private.pool,
        ):
            raise ContractError("impression content")
        private_json = _ITEM.dump_python(private, mode="json")
        if (
            public.reasons != list(private.reasons)
            or public.explanation != private_json["explanation"]
            or public.verdict != private.verdict
            or public.section != private.section
            or public.context_assessments != private.context_assessments
            or public.ownership_label != issued_ownership_label(private.pool, private.explanation)
        ):
            raise ContractError("issued impression evidence")
    if len({item.impression_id for item in run.items}) != len(run.items):
        raise ContractError("duplicate impression")
    by_id = {item.app_id: item for item in run.items}
    expected_groups = (
        (run.alternatives, content.generated.alternative_app_ids),
        (run.owned, content.generated.owned_app_ids),
        (run.discovery, content.generated.discovery_app_ids),
        (run.unknown, content.generated.unknown_app_ids),
    )
    if any(group != [by_id[app] for app in refs] for group, refs in expected_groups):
        raise ContractError("display references")
    if run.lead != (
        by_id[content.generated.lead_app_id] if content.generated.lead_app_id is not None else None
    ):
        raise ContractError("lead reference")
    return content


class CandidateTraceReference(BaseModel):
    """Private storage format; the complete trace remains in StoredContent."""

    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal["candidate-trace-ref-v1"] = "candidate-trace-ref-v1"
    run_id: str
    app_id: int
    position: int = Field(ge=1, le=300)
    feature_hash: str
    trace_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


_TRACE = TypeAdapter(CandidateTrace)


def trace_reference(run_id: UUID, position: int, trace: CandidateTrace) -> dict[str, object]:
    payload = _TRACE.dump_python(trace, mode="json", warnings="error")
    return CandidateTraceReference(
        run_id=str(run_id),
        app_id=trace.app_id,
        position=position,
        feature_hash=trace.feature_hash,
        trace_sha256=hashlib.sha256(canonical_json(payload).encode()).hexdigest(),
    ).model_dump(mode="json")


def resolve_candidate_trace(
    run: RecommendationRun,
    candidate: RecommendationCandidateFeature,
    *,
    content: StoredContent | None = None,
) -> CandidateTrace:
    """Check both old full traces and new references against the canonical issued run."""
    stored = content if content is not None else read_content(run)
    if (
        candidate.run_id != run.id
        or candidate.steam_id != run.steam_id
        or candidate.auth_generation != run.auth_generation
        or not 1 <= candidate.position <= len(stored.generated.candidate_snapshot)
    ):
        raise ContractError("candidate owner/position")
    trace = stored.generated.candidate_snapshot[candidate.position - 1]
    if candidate.app_id != trace.app_id or candidate.feature_hash != trace.feature_hash:
        raise ContractError("candidate feature")
    if "schema_version" in candidate.trace:
        reference = CandidateTraceReference.model_validate(candidate.trace)
        if reference.model_dump(mode="json") != trace_reference(run.id, candidate.position, trace):
            raise ContractError("candidate reference")
    elif canonical_json(candidate.trace) != canonical_json(_TRACE.dump_python(trace, mode="json")):
        # Exact equality also refuses unknown fields/coercion in legacy rows.
        raise ContractError("legacy candidate trace")
    return trace


async def read_saved_content(session: AsyncSession, row: RecommendationRun) -> StoredContent:
    content = read_content(row)
    # Refuse corrupted oversized old/new trace JSON before the driver hydrates it.
    # PG text adds whitespace; exact canonical run validation retains the 4 MiB cap.
    count, size = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(
                    func.sum(
                        func.octet_length(sql_cast(RecommendationCandidateFeature.trace, Text))
                    ),
                    0,
                ),
            ).where(RecommendationCandidateFeature.run_id == row.id)
        )
    ).one()
    if count != len(content.generated.candidate_snapshot) or size > 2 * MAX_SNAPSHOT_BYTES:
        raise ContractError("candidate count/size")
    candidates = list(
        await session.scalars(
            select(RecommendationCandidateFeature)
            .where(RecommendationCandidateFeature.run_id == row.id)
            .order_by(RecommendationCandidateFeature.position)
        )
    )
    if len(candidates) != len(content.generated.candidate_snapshot):
        raise ContractError("candidate count")
    for position, candidate in enumerate(candidates, 1):
        if candidate.position != position:
            raise ContractError("candidate order")
        resolve_candidate_trace(row, candidate, content=content)
    return content


async def find_request(
    session: AsyncSession, steam_id: int, generation: UUID, request_id: UUID
) -> RecommendationRequest | None:
    return cast(
        RecommendationRequest | None,
        await session.scalar(
            select(RecommendationRequest).where(
                RecommendationRequest.steam_id == steam_id,
                RecommendationRequest.auth_generation == generation,
                RecommendationRequest.request_id == request_id,
            )
        ),
    )


async def find_run(
    session: AsyncSession, steam_id: int, generation: UUID, run_id: UUID
) -> RecommendationRun | None:
    return cast(
        RecommendationRun | None,
        await session.scalar(
            select(RecommendationRun).where(
                RecommendationRun.steam_id == steam_id,
                RecommendationRun.auth_generation == generation,
                RecommendationRun.id == run_id,
            )
        ),
    )


async def find_cached(
    session: AsyncSession, steam_id: int, generation: UUID, key: str
) -> RecommendationRun | None:
    return cast(
        RecommendationRun | None,
        await session.scalar(
            select(RecommendationRun)
            .where(
                RecommendationRun.steam_id == steam_id,
                RecommendationRun.auth_generation == generation,
                RecommendationRun.cache_key == key,
            )
            .order_by(RecommendationRun.created_at.desc(), RecommendationRun.id.desc())
            .limit(1)
        ),
    )


async def touch_request(
    session: AsyncSession,
    steam_id: int,
    generation: UUID,
    request: RunCreate,
    row: RecommendationRun,
    now: datetime,
) -> None:
    # Caller holds User FOR UPDATE. Keep successful POST ordering even for
    # equal supplied timestamps; GET never invokes this mutation.
    latest = await session.scalar(
        select(func.max(RecommendationRequest.last_requested_at)).where(
            RecommendationRequest.steam_id == steam_id,
            RecommendationRequest.auth_generation == generation,
        )
    )
    stamp = max(now, latest + timedelta(microseconds=1)) if latest is not None else now
    alias = await find_request(session, steam_id, generation, request.request_id)
    if alias is None:
        session.add(
            RecommendationRequest(
                steam_id=steam_id,
                auth_generation=generation,
                request_id=request.request_id,
                run_id=row.id,
                payload_hash=payload_hash(request),
                last_requested_at=stamp,
            )
        )
    else:
        alias.last_requested_at = stamp
    await session.flush()


@dataclass(frozen=True)
class PreparedRun:
    row: RecommendationRun
    traces: tuple[RecommendationCandidateFeature, ...]
    impressions: tuple[RecommendationImpression, ...]


async def prepare(
    session: AsyncSession,
    steam_id: int,
    request: RunRequest,
    inputs: RankingInputs,
    generated: GeneratedRun,
    key: GenerationKey,
    now: datetime,
) -> PreparedRun:
    generated = validate_generated(generated, request)
    if generated.policy_version != key.policy_version:
        raise ContractError("policy mismatch")
    traces = generated.candidate_snapshot
    features = await load_public_features(session, [trace.feature_hash for trace in traces])
    if any(
        trace.feature_hash not in features or features[trace.feature_hash].app_id != trace.app_id
        for trace in traces
    ):
        raise ContractError("missing immutable catalog feature")
    by_trace = {trace.app_id: trace for trace in traces}
    if any(
        not platform_matches(
            item.app_id,
            features[by_trace[item.app_id].feature_hash].platforms,
            request.context.platform,
        )
        for item in generated.items
    ):
        raise ContractError("platform scope")
    item_adapter = _ITEM
    items = [
        ItemOut(
            impression_id=uuid4(),
            app_id=item.app_id,
            name=features[by_trace[item.app_id].feature_hash].name,
            catalog_id=features[by_trace[item.app_id].feature_hash].catalog_id
            or (f"steam:{item.app_id}" if item.app_id > 0 else None),
            platforms=list(features[by_trace[item.app_id].feature_hash].platforms)
            or (["PC"] if item.app_id > 0 else []),
            store_links=list(features[by_trace[item.app_id].feature_hash].store_links)
            or (
                [StoreLink("steam", f"https://store.steampowered.com/app/{item.app_id}/")]
                if item.app_id > 0
                else []
            ),
            cover_url=features[by_trace[item.app_id].feature_hash].cover_url
            or (
                f"https://cdn.akamai.steamstatic.com/steam/apps/{item.app_id}/header.jpg"
                if item.app_id > 0
                else None
            ),
            steam_app_id=item.app_id if item.app_id > 0 else None,
            rank=item.rank,
            pool=item.pool,
            ownership_label=issued_ownership_label(item.pool, item.explanation),
            verdict=item.verdict,
            shown_reason=item.shown_reason,
            reasons=list(item.reasons),
            explanation=cast(
                dict[str, object], item_adapter.dump_python(item, mode="json")["explanation"]
            ),
            section=item.section,
            context_assessments=item.context_assessments,
        )
        for item in generated.items
    ]
    by_id = {item.app_id: item for item in items}
    snapshot = inputs.profile_snapshot
    versions = VersionsOut(
        ingestion_revision=snapshot.ingestion_revision,
        preferences_revision=inputs.prefs_revision,
        declared_input_revision=inputs.preferences.declared_input_revision,
        state_revision=inputs.state_revision,
        feedback_revision=inputs.feedback_revision,
        catalog_version=inputs.catalog_version,
        profile_version=snapshot.profile_version,
        builder_version=snapshot.builder_version,
        policy_version=generated.policy_version,
    )
    run = RunOut(
        run_id=uuid4(),
        created_at=now,
        as_of=request.as_of,
        mode=request.mode,
        scope=request.scope,
        context=request.context,
        versions=versions,
        items=items,
        lead=(by_id[generated.lead_app_id] if generated.lead_app_id is not None else None),
        alternatives=[by_id[app] for app in generated.alternative_app_ids],
        owned=[by_id[app] for app in generated.owned_app_ids],
        discovery=[by_id[app] for app in generated.discovery_app_ids],
        unknown=[by_id[app] for app in generated.unknown_app_ids],
        notes=list(generated.notes),
        context_assessments=generated.context_assessments,
    )
    anchors = snapshot.profile.interest_anchors
    if len(anchors) > 10:
        raise ContractError("anchor bound")
    content = StoredContent(
        run=run,
        generated=generated,
        generation_key=key,
        library_synced_at=inputs.library_synced_at,
        achievement_synced_at=inputs.achievement_synced_at,
        confirmed_timezone=inputs.preferences.timezone,
        anchor_summaries=[
            dict(
                app_ids=list(anchor.app_ids),
                tags=list(anchor.tags),
                facets=list(anchor.facets),
                source=anchor.source,
                evidence_ids=list(anchor.evidence_ids),
            )
            for anchor in anchors
        ],
    )
    payload = content.model_dump(mode="json", warnings="error")
    # Count all private duplicated presentation/trace bytes, not just the main JSON row.
    private_bytes = len(canonical_json(payload).encode("utf-8"))
    trace_payloads = [
        trace_reference(run.run_id, position, trace) for position, trace in enumerate(traces, 1)
    ]
    impression_payloads = [
        dict(
            schema_version="saved-run-v1",
            item=item.model_dump(mode="json"),
            generated=item_adapter.dump_python(private, mode="json"),
            versions=versions.model_dump(mode="json"),
        )
        for item, private in zip(items, generated.items, strict=True)
    ]
    private_bytes += len(canonical_json(trace_payloads).encode("utf-8"))
    private_bytes += len(canonical_json(impression_payloads).encode("utf-8"))
    if private_bytes > MAX_SNAPSHOT_BYTES:
        raise ContractError("private snapshot size")
    row = RecommendationRun(
        id=run.run_id,
        steam_id=steam_id,
        auth_generation=inputs.auth_generation,
        profile_snapshot_id=snapshot.snapshot_id,
        mode=request.mode,
        scope=request.scope,
        context=_CONTEXT.dump_python(request.context, mode="json"),
        as_of=request.as_of,
        created_at=now,
        cache_key=key.normalized_key,
        versions=versions.model_dump(mode="json"),
        policy_version=generated.policy_version,
        sampling_seed=generated.sampling_seed,
        force_refresh=request.force_refresh,
        content=payload,
    )
    read_content(row)
    candidates = tuple(
        RecommendationCandidateFeature(
            steam_id=steam_id,
            auth_generation=inputs.auth_generation,
            run_id=row.id,
            app_id=trace.app_id,
            feature_hash=trace.feature_hash,
            position=position,
            trace=payload,
        )
        for position, (trace, payload) in enumerate(zip(traces, trace_payloads, strict=True), 1)
    )
    impressions = tuple(
        RecommendationImpression(
            id=item.impression_id,
            steam_id=steam_id,
            auth_generation=inputs.auth_generation,
            run_id=row.id,
            app_id=item.app_id,
            position=item.rank,
            ownership=item.pool,
            shown_reason=item.shown_reason,
            verdict=item.verdict,
            content=payload,
        )
        for item, payload in zip(items, impression_payloads, strict=True)
    )
    return PreparedRun(row, candidates, impressions)


async def persist(session: AsyncSession, prepared: PreparedRun) -> RecommendationRun:
    """Only private inserts, under the caller's short account-generation lock."""
    session.add(prepared.row)
    await session.flush()
    session.add_all(prepared.traces)
    session.add_all(prepared.impressions)
    await session.flush()
    return prepared.row
