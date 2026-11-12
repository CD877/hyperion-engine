"""Bounded canonical retrieval. No scoring, private writes or legacy activation.

The detailed result is internal: diagnostics describe work and never enter keys or
scores. The caller owns the transaction, including immutable public-feature writes.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import timedelta
from time import perf_counter
from types import MappingProxyType
from typing import Literal, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog import encoder
from hyperion.catalog.feature_contracts import (
    CatalogFeatureData,
    is_embedding_verified,
    platform_matches,
)
from hyperion.catalog.tag_classes import MODE_TAGS
from hyperion.decision.facets import ALL_FACETS
from hyperion.evidence import EvidenceRef, Ownership
from hyperion.favourites.anchor import favourite_anchor
from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.profile.affinity import AffinityProjection, project_affinity
from hyperion.profile.evidence import TasteAnchor
from hyperion.recommender.contracts import (
    Candidate,
    Channel,
    ContextAssessment,
    GenerationKey,
    RankingInputs,
    RunRequest,
)
from hyperion.recommender.editions import edition_base_key
from hyperion.recommender.tag_idf import get_tag_idf
from hyperion.recommender.version import EVIDENCE_POLICY_VERSION

CHANNEL_ORDER: tuple[Channel, ...] = (
    "familiar",
    "recent",
    "compatible",
    "interest",
    "explore",
    "backlog",
)
MAX_INSPECTED_ROWS = 1200
MAX_RETRIEVAL_QUERIES = 140


@dataclass(frozen=True)
class RetrievalQuery:
    channel: Channel
    kind: Literal["vector", "attributes", "explore", "backlog"]
    limit: int
    offset: int = 0
    vector: tuple[float, ...] = ()
    tags: tuple[str, ...] = ()
    facets: tuple[str, ...] = ()
    omit_app_ids: frozenset[int] = frozenset()
    sampling_seed: str = ""


class CandidateRepository(Protocol):
    async def load_sources(self, hashes: Iterable[str]) -> dict[str, CatalogFeatureData]: ...
    async def load_apps(self, app_ids: Iterable[int]) -> dict[int, CatalogFeatureData]: ...
    async def fetch(self, query: RetrievalQuery) -> tuple[CatalogFeatureData, ...]: ...
    async def ensure(self, features: Iterable[CatalogFeatureData]) -> None: ...


@dataclass(frozen=True)
class ChannelCoverage:
    requested: int
    returned: int = 0
    inspected: int = 0
    rejected: int = 0
    query_count: int = 0
    elapsed_ms: float = 0.0
    exhausted: bool = False


@dataclass(frozen=True)
class RetrievalDiagnostics:
    retrieval_queries: int
    inspected_rows: int
    rejected_rows: int
    elapsed_ms: float
    retained_public_features: int


@dataclass(frozen=True)
class RetrievalResult:
    candidates: tuple[Candidate, ...]
    notes: tuple[str, ...]
    effective_quotas: ImmutableMapping[Channel, int]
    coverage: ImmutableMapping[Channel, ChannelCoverage]
    diagnostics: RetrievalDiagnostics
    sampling_seed: str
    context_assessments: tuple[ContextAssessment, ...]
    affinity: AffinityProjection
    # The catalog IDF the affinity was selected with; reasons name shared tags by it.
    tag_idf: ImmutableMapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "effective_quotas", freeze_mapping(self.effective_quotas))
        object.__setattr__(self, "coverage", MappingProxyType(dict(self.coverage)))
        object.__setattr__(self, "tag_idf", freeze_mapping(self.tag_idf))


def ownership(app_id: int, inputs: RankingInputs) -> Ownership:
    if app_id in inputs.library_app_ids:
        return "owned"
    if app_id in inputs.uncertain_app_ids or inputs.current_owned_app_ids is None:
        return "unknown"
    return "unowned"


def excluded_app_ids(inputs: RankingInputs) -> frozenset[int]:
    return inputs.active_dismissed_app_ids | frozenset(
        app
        for app, state in inputs.game_states.items()
        if state.excluded
        or state.status in {"completed", "played_elsewhere"}
        or state.enjoyment == "not_for_me"
    )


def is_eligible(app_id: int, inputs: RankingInputs, request: RunRequest) -> bool:
    pool = ownership(app_id, inputs)
    return app_id not in excluded_app_ids(inputs) and (
        request.scope == "either" or pool == ("owned" if request.scope == "library" else "unowned")
    )


def generation_key(
    inputs: RankingInputs, request: RunRequest, *, policy_version: str = EVIDENCE_POLICY_VERSION
) -> GenerationKey:
    snapshot = inputs.profile_snapshot
    return GenerationKey(
        inputs.auth_generation,
        snapshot.profile_version,
        inputs.catalog_version,
        snapshot.builder_version,
        policy_version,
        inputs.prefs_revision,
        inputs.state_revision,
        inputs.active_dismissal_digest,
        request.as_of.date().isoformat(),
        request.mode,
        request.scope,
        request.context,
        request.request_id if request.force_refresh else None,
    )


def sampling_seed(
    inputs: RankingInputs, request: RunRequest, *, policy_version: str = EVIDENCE_POLICY_VERSION
) -> str:
    # GenerationKey is the sole serialization. Domain separation has no clock/request
    # ID in ordinary mode; the forced UUID is already part of normalized_key.
    key = generation_key(inputs, request, policy_version=policy_version)
    domain = "forced" if request.force_refresh else "ordinary"
    return hashlib.sha256(
        f"{inputs.auth_generation}:{key.normalized_key}:{domain}".encode()
    ).hexdigest()


def merge_channels(
    channels: Mapping[Channel, Sequence[Candidate]], cap: int = 300
) -> tuple[Candidate, ...]:
    if not 0 <= cap <= 300:
        raise ValueError("canonical cap must be between 0 and 300")
    joined: dict[int, Candidate] = {}
    for channel in CHANNEL_ORDER:
        for candidate in channels.get(channel, ()):
            previous = joined.get(candidate.app_id)
            if previous is not None:
                if (
                    previous.feature_hash != candidate.feature_hash
                    or previous.ownership != candidate.ownership
                ):
                    raise ValueError("candidate feature/ownership mismatch")
                refs = {e.evidence_id: e for e in previous.evidence}
                for evidence in candidate.evidence:
                    if evidence.evidence_id in refs and refs[evidence.evidence_id] != evidence:
                        raise ValueError("candidate evidence mismatch")
                    refs[evidence.evidence_id] = evidence
                candidate = replace(
                    previous,
                    channels=tuple(
                        c for c in CHANNEL_ORDER if c in (*previous.channels, *candidate.channels)
                    ),
                    evidence=tuple(refs.values()),
                )
            joined[candidate.app_id] = candidate
    result: list[Candidate] = []
    selected: set[int] = set()
    for index in range(max((len(v) for v in channels.values()), default=0)):
        for channel in CHANNEL_ORDER:
            rows = channels.get(channel, ())
            if index < len(rows) and rows[index].app_id not in selected:
                app = rows[index].app_id
                if len(result) < cap:
                    result.append(joined[app])
                    selected.add(app)
    return tuple(result)


def _matches(feature: CatalogFeatureData, query: RetrievalQuery) -> bool:
    return bool(
        {t.casefold() for t, _ in feature.tags} & {t.casefold() for t in query.tags}
        or set(feature.facets) & set(query.facets)
    )


def favourite_query(channel: Channel, anchor: TasteAnchor) -> RetrievalQuery:
    """The one interest-channel query a favourite adds (spec §7.6). It asks for the
    property the reason will cite: the anchor's facets, else its tags. Only an anchor with
    neither is retrieved by its vector. Its nearest neighbours that share no property are
    reached through the Similar cosine, not retrieved here."""
    if anchor.facets:
        return RetrievalQuery(channel, "attributes", 0, facets=anchor.facets)
    if anchor.tags:
        return RetrievalQuery(channel, "attributes", 0, tags=anchor.tags)
    return RetrievalQuery(channel, "vector", 0, vector=anchor.embedding)


async def _favourite_anchors(
    repository: CandidateRepository,
    inputs: RankingInputs,
    *,
    tag_idf: Mapping[str, float] | None,
    expected_encoder_version: str | None,
) -> tuple[tuple[TasteAnchor, ...], dict[int, CatalogFeatureData]]:
    """One anchor per declared favourite the catalog still holds. A favourite marked Not
    for me, or withdrawn from the catalog, anchors nothing."""
    if not inputs.favourites:
        return (), {}
    loaded = await repository.load_apps(f.app_id for f in inputs.favourites)
    anchors: list[TasteAnchor] = []
    for favourite in inputs.favourites:
        state = inputs.game_states.get(favourite.app_id)
        feature = loaded.get(favourite.app_id)
        if feature is None or (state is not None and state.enjoyment == "not_for_me"):
            continue
        anchor = favourite_anchor(
            feature, tag_idf=tag_idf or {}, expected_encoder_version=expected_encoder_version
        )
        if anchor is not None:
            anchors.append(anchor)
    return tuple(anchors), loaded


async def retrieve_from_repository(
    repository: CandidateRepository,
    inputs: RankingInputs,
    request: RunRequest,
    *,
    expected_encoder_version: str | None,
    policy_version: str = EVIDENCE_POLICY_VERSION,
    tag_idf: Mapping[str, float] | None = None,
) -> RetrievalResult:
    started = perf_counter()
    seed = sampling_seed(inputs, request, policy_version=policy_version)
    sources = inputs.profile_snapshot.source_contributions
    features = await repository.load_sources(s.feature_hash for s in sources)
    # The same catalog IDF the profile page projects: it selects which observed tags
    # form the fingerprint and the interest anchors, never how much they weigh.
    affinity = project_affinity(
        sources,
        features,
        external_sources=inputs.profile_snapshot.profile.external_sources,
        game_states=inputs.game_states,
        preferences=inputs.preferences,
        expected_encoder_version=expected_encoder_version,
        tag_idf=tag_idf,
    )
    # Declared favourites are testimony, additional to observed play: they never enter the
    # observed anchors, the fingerprint or the profile.
    favourite_anchors, favourite_features = await _favourite_anchors(
        repository, inputs, tag_idf=tag_idf, expected_encoder_version=expected_encoder_version
    )
    affinity = replace(affinity, favourite_anchors=favourite_anchors)
    supported = [
        features[s.feature_hash] for s in sources if s.app_id in affinity.supporting_app_ids
    ]
    anchors = [
        a for a in affinity.anchors if a.source != "recent" and (a.embedding or a.tags or a.facets)
    ]
    explicit = tuple(
        sorted(f for f, w in inputs.preferences.facet_weights.items() if w > 1 and f in ALL_FACETS)
    )
    shared_tags = tuple(
        sorted({t for f in supported for t, _ in f.tags if t.casefold() in MODE_TAGS})
    )
    native = inputs.profile_snapshot.profile.external_sources
    shared_tags = tuple(
        sorted(set(shared_tags) | {t for s in native for t in s.tags if t.casefold() in MODE_TAGS})
    )
    shared_facets = tuple(
        sorted(
            {facet for f in supported for facet in f.facets}
            | {facet for s in native for facet in s.facets}
        )
    )
    notes: list[str] = []
    if any(w > 1 and f not in ALL_FACETS for f, w in inputs.preferences.facet_weights.items()):
        notes.append("unsupported_interest_vocabulary")
    if expected_encoder_version is None:
        notes.append("verified_encoder_unavailable_tag_fallback")
    age = request.as_of - inputs.library_synced_at if inputs.library_synced_at else None
    fresh = age is not None and timedelta(0) <= age <= timedelta(hours=24)
    recent = bool(affinity.recent_taste_embedding) and fresh
    if not recent:
        notes.append(
            "recent_stale"
            if age is not None and timedelta(hours=24) < age <= timedelta(days=7)
            else "recent_unavailable"
        )
    compatible = bool(shared_tags or shared_facets)
    if not compatible:
        notes.append("compatible_observables_unavailable")
    quotas: dict[Channel, int] = dict(zip(CHANNEL_ORDER, (100, 40, 40, 40, 20, 60), strict=True))
    quotas["familiar"], quotas["explore"] = {
        "familiar": (120, 0),
        "balanced": (100, 20),
        "adventurous": (80, 40),
    }[request.context.discovery]

    def transfer(channel: Channel, destination: Channel) -> None:
        quotas[destination] += quotas[channel]
        quotas[channel] = 0

    if not anchors:
        transfer("familiar", "explore")
        notes.append("catalog_only_fallback")
    if not recent:
        transfer("recent", "familiar" if anchors else "explore")
    # The interest channel carries testimony: explicit facet weights and declared favourites.
    interest_testimony = bool(explicit or favourite_anchors)
    if not compatible:
        transfer(
            "compatible",
            "interest" if interest_testimony else "familiar" if anchors else "explore",
        )
    if not interest_testimony:
        transfer("interest", "familiar" if anchors else "explore")
    if not inputs.library_app_ids or request.scope == "discovery":
        quotas["backlog"] = 0
    quotas["explore"] = min(120, quotas["explore"])
    if request.scope == "library":
        # Explore retrieves unowned titles only, so in library scope its slots could
        # serve nothing; they widen the backlog instead of being lost.
        transfer("explore", "backlog" if inputs.library_app_ids else "familiar")
    candidates: dict[Channel, list[Candidate]] = {c: [] for c in CHANNEL_ORDER}
    coverage: dict[Channel, ChannelCoverage] = {}
    retained: dict[str, CatalogFeatureData] = {}
    inspected = queries = rejected = 0
    familiar_first: set[int] = set()
    evidence_by_id = {e.evidence_id: e for e in affinity.evidence}

    async def collect(
        channel: Channel, specs: Sequence[tuple[RetrievalQuery, tuple[str, ...]]], reserve: int
    ) -> None:
        nonlocal inspected, queries, rejected
        began = perf_counter()
        quota = quotas[channel]
        count = bad = query_count = 0
        exhausted = False
        by_app: dict[int, Candidate] = {}
        # Every page omits what this channel has already fetched, accepted or rejected,
        # so overlapping anchors add new rows instead of refetching the same ones, and a
        # short page means the pool ran out, not the budget.
        seen: set[int] = set()
        budget = min(4 * quota, max(0, MAX_INSPECTED_ROWS - inspected - reserve))
        for index, (base, ref_ids) in enumerate(specs):
            target = quota // len(specs) + int(index < quota % len(specs))
            matched = 0
            for page in range(4):
                limit = min(target - matched, budget - count)
                if limit <= 0 or queries >= MAX_RETRIEVAL_QUERIES:
                    exhausted |= matched < target
                    break
                query = replace(
                    base, limit=limit, offset=0, omit_app_ids=base.omit_app_ids | frozenset(seen)
                )
                rows = await repository.fetch(query)
                if len(rows) > limit:
                    raise ValueError("repository exceeded bounded query limit")
                queries += 1
                query_count += 1
                count += len(rows)
                inspected += len(rows)
                seen.update(f.app_id for f in rows)
                if channel == "familiar" and index == 0 and page == 0:
                    familiar_first.update(f.app_id for f in rows)
                for feature in rows:
                    verified = bool(expected_encoder_version) and is_embedding_verified(
                        feature, expected_encoder_version=expected_encoder_version or ""
                    )
                    allowed = is_eligible(feature.app_id, inputs, request)
                    allowed &= platform_matches(
                        feature.app_id, feature.platforms, request.context.platform
                    )
                    allowed &= (
                        query.kind != "backlog" or ownership(feature.app_id, inputs) == "owned"
                    )
                    allowed &= query.kind != "explore" or (
                        ownership(feature.app_id, inputs) != "owned"
                        and feature.app_id not in query.omit_app_ids
                    )
                    allowed &= query.kind != "vector" or verified
                    allowed &= query.kind != "attributes" or _matches(feature, query)
                    if not allowed:
                        bad += 1
                        rejected += 1
                        continue
                    detail: dict[str, object] = {
                        "channel": channel,
                        "feature_hash": feature.feature_hash,
                        "basis": "catalog_attribute_overlap"
                        if channel == "compatible"
                        else query.kind,
                    }
                    if feature.reviews < 50:
                        detail["limitations"] = ("limited_catalog_evidence",)
                    matched_refs = ref_ids
                    if channel == "interest" and any(r.startswith("fav:") for r in ref_ids):
                        # The favourites this row was retrieved for. A row that is an
                        # edition of a favourite is the same game and is never supported by it.
                        detail["favourite_app_ids"] = tuple(
                            app
                            for app in (int(r[4:]) for r in ref_ids if r.startswith("fav:"))
                            if app in favourite_features
                            and edition_base_key(favourite_features[app].name)
                            != edition_base_key(feature.name)
                        )
                    if channel == "compatible":
                        support = tuple(
                            sorted(
                                f.app_id
                                for f in supported
                                if {t.casefold() for t, _ in f.tags if t.casefold() in MODE_TAGS}
                                & {t.casefold() for t, _ in feature.tags}
                                or set(f.facets) & set(feature.facets)
                            )
                        )
                        detail["supporting_app_ids"] = support
                        matched_refs = tuple(f"play:{app}" for app in support)
                    refs = tuple(evidence_by_id[r] for r in matched_refs if r in evidence_by_id)
                    citation = EvidenceRef(
                        f"retrieval:{channel}:{feature.app_id}:{query.kind}",
                        "retrieval",
                        "catalog",
                        (feature.app_id,),
                        None,
                        1,
                        None,
                        "limited",
                        detail,
                    )
                    item = Candidate(
                        feature.app_id,
                        feature.name,
                        feature.embedding if verified and feature.embedding is not None else (),
                        tuple(t for t, _ in feature.tags),
                        feature.facets,
                        feature.reviews,
                        feature.positive_ratio,
                        feature.hltb_main_hours,
                        ownership(feature.app_id, inputs),
                        (channel,),
                        feature.feature_hash,
                        (*refs, citation),
                        feature.catalog_id,
                        feature.platforms,
                    )
                    previous = by_app.get(feature.app_id)
                    if previous is not None:
                        if previous.feature_hash != item.feature_hash:
                            raise ValueError("candidate feature changed during retrieval")
                        refs_by_id = {
                            e.evidence_id: e for e in (*previous.evidence, *item.evidence)
                        }
                        item = replace(previous, evidence=tuple(refs_by_id.values()))
                    else:
                        matched += 1
                    by_app[feature.app_id] = item
                    retained[feature.feature_hash] = feature
                if len(rows) < limit or matched >= target:
                    break
            else:
                exhausted |= matched < target
        candidates[channel] = list(by_app.values())
        coverage[channel] = ChannelCoverage(
            quota, len(by_app), count, bad, query_count, (perf_counter() - began) * 1000, exhausted
        )
        if exhausted:
            notes.append(f"{channel}_retrieval_budget_exhausted")
        if quota and not by_app:
            notes.append(f"{channel}_no_candidates")

    # Discover actual absent sources before allocating their slots to later channels.
    order: tuple[Channel, ...] = (
        "recent",
        "compatible",
        "interest",
        "familiar",
        "explore",
        "backlog",
    )
    for position, channel in enumerate(order):
        specs: list[tuple[RetrievalQuery, tuple[str, ...]]] = []
        if channel == "recent" and recent:
            refs = tuple(
                e.evidence_id
                for e in affinity.evidence
                if any(s.app_id in e.app_ids and s.recent_weight > 0 for s in sources)
                or any(
                    e.detail.get("external_source_id") == s.source_id and s.recent_weight > 0
                    for s in native
                )
            )
            specs = [
                (RetrievalQuery(channel, "vector", 0, vector=affinity.recent_taste_embedding), refs)
            ]
        elif channel == "compatible" and compatible:
            specs = [
                (
                    RetrievalQuery(
                        channel, "attributes", 0, tags=shared_tags, facets=shared_facets
                    ),
                    (),
                )
            ]
        elif channel == "interest":
            specs = [
                (
                    RetrievalQuery(channel, "attributes", 0, facets=(f,)),
                    (f"pref:{inputs.preferences.revision}:{f}",),
                )
                for f in explicit
            ]
            specs.extend(
                (favourite_query(channel, a), a.evidence_ids) for a in affinity.favourite_anchors
            )
        elif channel == "familiar":
            specs = [
                (
                    RetrievalQuery(
                        channel,
                        "vector" if a.embedding else "attributes",
                        0,
                        vector=a.embedding,
                        tags=a.tags,
                        facets=a.facets,
                    ),
                    a.evidence_ids,
                )
                for a in anchors
            ]
        elif channel == "explore":
            specs = [
                (
                    RetrievalQuery(
                        channel,
                        "explore",
                        0,
                        omit_app_ids=frozenset(familiar_first),
                        sampling_seed=seed,
                    ),
                    (),
                )
            ]
        elif channel == "backlog":
            specs = [(RetrievalQuery(channel, "backlog", 0, facets=explicit), ())]
        # Identical queries are one observable, even when several anchors (or a favourite
        # and an explicit facet) support it. Union their source refs before dividing the
        # channel quota.
        if channel in {"familiar", "interest"}:
            grouped: dict[tuple[object, ...], tuple[RetrievalQuery, tuple[str, ...]]] = {}
            for spec, refs in specs:
                identity = (
                    (spec.kind, spec.vector)
                    if spec.kind == "vector"
                    else (spec.kind, spec.tags, spec.facets)
                )
                if identity in grouped:
                    previous, previous_refs = grouped[identity]
                    grouped[identity] = (previous, tuple(dict.fromkeys((*previous_refs, *refs))))
                else:
                    grouped[identity] = (spec, refs)
            specs = list(grouped.values())
        reserve = sum(quotas[c] for c in order[position + 1 :])
        await collect(channel, specs, reserve)
        if (
            quotas[channel]
            and not candidates[channel]
            and channel in {"recent", "compatible", "interest"}
        ):
            destination: Channel = (
                "interest"
                if channel == "compatible" and interest_testimony
                else "familiar"
                if anchors
                else "explore"
            )
            transfer(channel, destination)
            quotas["explore"] = min(120, quotas["explore"])
    merged = merge_channels(candidates)
    # Retain only the canonical bounded set, through the producer's one hash/store.
    # Favourite features ride along so every cited favourite has its immutable lineage.
    public = tuple(
        {
            f.feature_hash: f
            for f in (*(retained[c.feature_hash] for c in merged), *favourite_features.values())
        }.values()
    )
    await repository.ensure(public)
    if not merged:
        notes.append("no_usable_evidence")
    assessments = (
        ContextAssessment(
            "available_minutes",
            request.context.available_minutes,
            "not_assessed",
            "No measured session-duration attributes",
            (),
        ),
        ContextAssessment(
            "energy",
            request.context.energy,
            "not_assessed",
            "No measured energy-demand attributes",
            (),
        ),
        ContextAssessment(
            "social",
            request.context.social,
            "not_assessed",
            "Catalog capabilities only; candidate conflicts assessed by ranking",
            (),
        ),
        ContextAssessment(
            "discovery", request.context.discovery, "assessed", "Versioned raw channel quotas", ()
        ),
    )
    return RetrievalResult(
        merged,
        tuple(dict.fromkeys(notes)),
        quotas,
        coverage,
        RetrievalDiagnostics(
            queries, inspected, rejected, (perf_counter() - started) * 1000, len(public)
        ),
        seed,
        assessments,
        affinity,
        tag_idf=dict(tag_idf or {}),
    )


async def retrieve_candidates_detailed(
    session: AsyncSession,
    inputs: RankingInputs,
    request: RunRequest,
    *,
    policy_version: str = EVIDENCE_POLICY_VERSION,
) -> RetrievalResult:
    from hyperion.recommender.retrieval import SQLCandidateRepository

    expected = encoder.verified_encoder_version()
    return await retrieve_from_repository(
        SQLCandidateRepository(session, inputs, request, expected),
        inputs,
        request,
        expected_encoder_version=expected,
        policy_version=policy_version,
        tag_idf=await get_tag_idf(session),
    )


async def retrieve_candidates(
    session: AsyncSession, inputs: RankingInputs, request: RunRequest
) -> tuple[Candidate, ...]:
    return (await retrieve_candidates_detailed(session, inputs, request)).candidates
