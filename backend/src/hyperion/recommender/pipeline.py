"""Canonical evidence-v1 ordering; no I/O and no legacy scorer activation.

Similar: preference-adjusted max supported anchor cosine, then overlap.
Playstyle: adjusted supported tag/facet overlap, then anchor cosine.
Mood: fresh recent cosine, falling back to lifetime anchors, then overlap.
Tuple ties use app_id. Distinct tuple tiers map to 1/(tier+1) for MMR,
never to certainty. MMR uses lambda=.7 across the complete eligible union.
Series policy is identity; all pilots fail closed pending their own gates.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import timedelta
from math import isfinite, sqrt

from hyperion.catalog.feature_contracts import platform_matches
from hyperion.evidence import EvidenceRef
from hyperion.profile.affinity import AffinityProjection, project_affinity
from hyperion.profile.contracts import ProfileSourceContribution
from hyperion.profile.external import ExternalGameSource
from hyperion.recommender.channels import _MODE_TAGS, ownership
from hyperion.recommender.contracts import (
    Candidate,
    CandidateTrace,
    PilotFlags,
    RankingInputs,
    RunRequest,
)
from hyperion.recommender.policy import CandidatePolicyFacts, eligibility, preference_adjustments

# Nine observed examples plus the candidate itself keeps cited app IDs <=10.
MAX_CITED_SOURCE_EXAMPLES = 9


def cosine(left: tuple[float, ...], right: tuple[float, ...]) -> float | None:
    """Missing, zero or invalid vectors confer no similarity or diversity penalty."""
    if not left or len(left) != len(right) or any(not isfinite(x) for x in (*left, *right)):
        return None
    norm = sqrt(sum(x * x for x in left) * sum(x * x for x in right))
    return (
        max(0.0, min(1.0, sum(a * b for a, b in zip(left, right, strict=True)) / norm))
        if norm
        else None
    )


def rank_candidates(
    candidates: tuple[Candidate, ...],
    inputs: RankingInputs,
    request: RunRequest,
    flags: PilotFlags,
    *,
    affinity: AffinityProjection | None = None,
) -> tuple[CandidateTrace, ...]:
    """Rank all <=300 unique candidates before any surface/display projection.

    Canonical generation always supplies R2b's verified current projection. The
    compatibility four-argument call has no source blobs: it can use declarations
    only, never stale observed aggregate vectors/citations from the snapshot.
    """
    if flags.achievement_semantics or flags.series_intelligence:
        raise ValueError("Unvalidated pilot cannot be enabled")
    if len(candidates) > 300 or len({c.app_id for c in candidates}) != len(candidates):
        raise ValueError("At most 300 unique candidates required")
    if affinity is None:
        affinity = project_affinity(
            (),
            {},
            game_states=inputs.game_states,
            preferences=inputs.preferences,
            expected_encoder_version=None,
        )
    rejected_support = {
        app for app, state in inputs.game_states.items() if state.enjoyment == "not_for_me"
    }
    if rejected_support & set(affinity.supporting_app_ids):
        raise ValueError("Affinity projection predates current game states")
    fresh = inputs.library_synced_at is not None and timedelta(
        0
    ) <= request.as_of - inputs.library_synced_at <= timedelta(hours=24)
    anchors = tuple(a for a in affinity.anchors if a.source != "recent")
    supported = set(affinity.supporting_app_ids)
    facet_weights: dict[str, float] = defaultdict(float)
    for source in inputs.profile_snapshot.source_contributions:
        if source.app_id in supported:
            for facet, weight in source.facet_contributions:
                facet_weights[facet] += weight
    native_sources = tuple(
        s
        for s in inputs.profile_snapshot.profile.external_sources
        if s.source_id in affinity.supporting_external_ids
    )
    for native_source in native_sources:
        for facet, weight in native_source.facet_contributions:
            facet_weights[facet] += weight
    for facet, weight in inputs.preferences.facet_weights.items():
        if weight > 1:
            facet_weights[facet] += 1.0
    tag_weights = {
        tag.casefold(): weight
        for tag, weight in affinity.genre_fingerprint.items()
        if tag.casefold() not in _MODE_TAGS
    }
    traces: dict[int, CandidateTrace] = {}
    orders: dict[int, tuple[float, float]] = {}
    vectors = {c.app_id: c.embedding for c in candidates}
    for candidate in sorted(candidates, key=lambda c: c.app_id):
        state = inputs.game_states.get(candidate.app_id)
        codes = eligibility(
            candidate,
            CandidatePolicyFacts(
                explicit_state=state.status if state else None,
                excluded=state.excluded if state else False,
                enjoyment=state.enjoyment if state else None,
            ),
        )
        if not platform_matches(candidate.app_id, candidate.platforms, request.context.platform):
            codes += ("outside_platform",)
        pool = ownership(candidate.app_id, inputs)
        if candidate.app_id in inputs.active_dismissed_app_ids:
            codes += ("active_dismissal",)
        if request.scope != "either" and pool != (
            "owned" if request.scope == "library" else "unowned"
        ):
            codes += ("outside_scope",)
        if codes:
            traces[candidate.app_id] = CandidateTrace(
                candidate.app_id,
                pool,
                candidate.channels,
                False,
                codes,
                0.0,
                0.0,
                0.0,
                (),
                (),
                {},
                candidate.feature_hash,
            )
            continue
        similarities = tuple((cosine(candidate.embedding, a.embedding), a) for a in anchors)
        lifetime = max((v for v, _ in similarities if v is not None), default=None)
        recent = cosine(candidate.embedding, affinity.recent_taste_embedding) if fresh else None
        tags = {t.casefold() for t in candidate.tags} - _MODE_TAGS
        tag_overlap = sum(w for t, w in tag_weights.items() if t in tags) / (
            sum(tag_weights.values()) or 1.0
        )
        facet_overlap = sum(w for f, w in facet_weights.items() if f in candidate.facets) / (
            sum(facet_weights.values()) or 1.0
        )
        overlap = max(tag_overlap, facet_overlap)
        factor, adjustments = preference_adjustments(
            candidate, inputs.preferences.facet_weights, inputs.prefs_revision
        )
        similarity = recent if request.mode == "mood" and recent is not None else lifetime
        primary, secondary = (
            (overlap, similarity or 0.0)
            if request.mode == "playstyle"
            else (similarity or 0.0, overlap)
        )
        orders[candidate.app_id] = (primary * factor, secondary * factor)
        vector_support_ids: set[int] = set()
        if similarity is not None and similarity > 0:
            if request.mode == "mood" and recent is not None:
                vector_support_ids.update(
                    app
                    for anchor in affinity.anchors
                    if anchor.source == "recent"
                    for app in anchor.vector_app_ids
                )
            else:
                vector_support_ids.update(
                    app
                    for value, anchor in similarities
                    if value == lifetime
                    for app in anchor.vector_app_ids
                )
        vector_external_ids: set[str] = set()
        if similarity is not None and similarity > 0:
            if request.mode == "mood" and recent is not None:
                vector_external_ids.update(
                    identity
                    for a in affinity.anchors
                    if a.source == "recent"
                    for identity in a.vector_external_ids
                )
            else:
                vector_external_ids.update(
                    identity
                    for value, a in similarities
                    if value == lifetime
                    for identity in a.vector_external_ids
                )
        overlap_support_ids: set[int] = set()
        for source in inputs.profile_snapshot.source_contributions:
            if source.app_id not in supported:
                continue
            tag_support = (
                tag_overlap > 0
                and tag_overlap == overlap
                and any(
                    weight > 0 and tag.casefold() in tags and tag_weights.get(tag.casefold(), 0) > 0
                    for tag, weight in source.tag_contributions
                )
            )
            facet_support = (
                facet_overlap > 0
                and facet_overlap == overlap
                and any(
                    weight > 0 and facet in candidate.facets
                    for facet, weight in source.facet_contributions
                )
            )
            if tag_support or facet_support:
                overlap_support_ids.add(source.app_id)
        source_rows = [
            source
            for source in inputs.profile_snapshot.source_contributions
            if source.app_id in (vector_support_ids | overlap_support_ids) & supported
        ]
        # Examples explain aggregate support, never unassessed per-title cosine.
        # Full source observations/features stay at the immutable snapshot once.
        source_rows.sort(
            key=lambda source: (
                -sum(weight for tag, weight in source.tag_contributions if tag.casefold() in tags)
                - sum(
                    weight
                    for facet, weight in source.facet_contributions
                    if facet in candidate.facets
                ),
                -source.base_weight,
                source.app_id,
            )
        )
        native_overlap = {
            s.source_id
            for s in native_sources
            if (
                tag_overlap > 0
                and tag_overlap == overlap
                and any(
                    t.casefold() in tags and tag_weights.get(t.casefold(), 0) > 0 for t in s.tags
                )
            )
            or (
                facet_overlap > 0
                and facet_overlap == overlap
                and set(s.facets) & set(candidate.facets)
            )
        }
        native_rows = [
            s for s in native_sources if s.source_id in vector_external_ids | native_overlap
        ]
        combined_sources: list[ProfileSourceContribution | ExternalGameSource] = [
            *source_rows,
            *native_rows,
        ]
        combined = sorted(
            combined_sources,
            key=lambda source: (
                -sum(weight for tag, weight in source.tag_contributions if tag.casefold() in tags)
                - sum(
                    weight
                    for facet, weight in source.facet_contributions
                    if facet in candidate.facets
                ),
                -source.base_weight,
                str(getattr(source, "source_id", getattr(source, "app_id", ""))),
            ),
        )
        cited = combined[:MAX_CITED_SOURCE_EXAMPLES]
        cited_catalog = [s for s in source_rows if s in cited]
        cited_native = [s for s in native_rows if s in cited]
        refs: list[EvidenceRef] = [
            EvidenceRef(
                f"catalog:{candidate.app_id}",
                "catalog_candidate",
                "catalog",
                (candidate.app_id,),
                None,
                1,
                None,
                "limited",
                {"feature_hash": candidate.feature_hash, "channels": candidate.channels},
            )
        ]
        if combined:
            refs.append(
                EvidenceRef(
                    f"affinity:{candidate.app_id}",
                    "observed_affinity",
                    "observed_play",
                    tuple(s.app_id for s in cited_catalog),
                    None,
                    len(combined),
                    None,
                    "limited",
                    {
                        "basis": "aggregate_anchor_support"
                        if vector_support_ids or vector_external_ids
                        else "tag_facet_overlap",
                        "vector_supporting_app_count": len(vector_support_ids & supported),
                        "vector_supporting_external_count": len(vector_external_ids),
                        "overlap_supporting_app_count": len(overlap_support_ids),
                        "overlap_supporting_external_count": len(native_overlap),
                        "profile_snapshot_id": str(inputs.profile_snapshot.snapshot_id),
                        "profile_version": inputs.profile_snapshot.profile_version,
                        "state_revision": inputs.state_revision,
                        "supporting_app_count": len(source_rows),
                        "supporting_source_count": len(combined),
                        "cited_example_count": len(cited),
                        "cited_examples_only": True,
                        "per_title_similarity_assessed": False,
                        "source_features": tuple(
                            {"app_id": s.app_id, "feature_hash": s.feature_hash}
                            for s in cited_catalog
                        ),
                        "external_sources": tuple(s.citation() for s in cited_native),
                    },
                )
            )
        explicit = tuple(
            {"facet": facet, "weight": inputs.preferences.facet_weights[facet]}
            for facet in sorted(set(candidate.facets) & inputs.preferences.facet_weights.keys())
            if inputs.preferences.facet_weights[facet] != 1.0
        )
        if explicit:
            refs.append(
                EvidenceRef(
                    f"preferences:{inputs.prefs_revision}:{candidate.app_id}",
                    "explicit_preferences",
                    "explicit",
                    (),
                    None,
                    0,
                    None,
                    "limited",
                    {
                        "revision": inputs.prefs_revision,
                        "facets": explicit,
                        "has_interest": any(
                            inputs.preferences.facet_weights[f] > 1.0
                            for f in candidate.facets
                            if f in inputs.preferences.facet_weights
                        ),
                        "aggregate_multiplier": factor,
                    },
                )
            )
        capabilities = sorted(
            (
                e
                for e in candidate.evidence
                if e.kind == "catalog_capability"
                and e.source == "catalog"
                and e.strength == "supported"
                and e.app_ids == (candidate.app_id,)
                and e.detail.get("verified") is True
                and e.detail.get("capability") == "multiplayer_only"
            ),
            key=lambda e: e.evidence_id,
        )
        if capabilities:
            refs.append(
                replace(
                    capabilities[0],
                    detail={
                        "verified": True,
                        "capability": "multiplayer_only",
                    },
                )
            )
        traces[candidate.app_id] = CandidateTrace(
            candidate.app_id,
            pool,
            candidate.channels,
            not codes,
            codes,
            primary,
            primary * factor,
            0.0,
            adjustments,
            tuple(refs),
            {
                "anchor_cosine": lifetime,
                "recent_cosine": recent,
                "tag_overlap": tag_overlap,
                "facet_overlap": facet_overlap,
                "overlap": overlap,
                "preference_multiplier": factor,
                "series_multiplier": 1.0,
                "supporting_source_count": float(len(combined)),
                "cited_source_count": float(len(cited)),
            },
            candidate.feature_hash,
        )
    remaining = [app for app, trace in traces.items() if trace.eligible]
    tiers = {
        order: index
        for index, order in enumerate(sorted({orders[a] for a in remaining}, reverse=True))
    }
    selected: list[int] = []
    penalties: dict[int, float] = defaultdict(float)
    relevance = {app: 1.0 / (1 + tiers[orders[app]]) for app in remaining}

    def refresh_priority(app: int) -> int:
        # Prefer supported alternatives, never unrelated zero-evidence filler.
        return int(
            not (
                request.force_refresh
                and inputs.previous_suggested_app_ids
                and app not in inputs.previous_suggested_app_ids
                and max(orders[app]) > 0
            )
        )

    while remaining:
        app = min(
            remaining,
            key=lambda a: (refresh_priority(a), -(0.7 * relevance[a] - 0.3 * penalties[a]), a),
        )
        trace = traces[app]
        traces[app] = replace(
            trace,
            selection_score=0.7 * relevance[app] - 0.3 * penalties[app],
            features={
                **trace.features,
                "ordinal_relevance": relevance[app],
                "diversity_penalty": penalties[app],
                "previously_suggested": float(app in inputs.previous_suggested_app_ids),
            },
        )
        selected.append(app)
        remaining.remove(app)
        for other in remaining:
            penalties[other] = max(penalties[other], cosine(vectors[app], vectors[other]) or 0.0)
    return tuple(traces[a] for a in (*selected, *(a for a in traces if not traces[a].eligible)))
