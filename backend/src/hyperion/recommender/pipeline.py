"""Canonical evidence-v1 ordering; no I/O and no legacy scorer activation.

Similar: preference-adjusted max supported anchor cosine, then overlap.
Playstyle: adjusted supported tag/facet overlap, then anchor cosine.
Mood: fresh recent cosine, falling back to lifetime anchors, then overlap.

Relevance is continuous: the mode's primary component plus a small secondary
tiebreak, times declared preferences and the observed play-mode fit, normalised
to the best eligible candidate. It is an internal ordering signal, never a
probability. MMR (relevance .75, diversity .25) only chooses among candidates
within RELEVANCE_FLOOR of the best; weaker ones follow once those run out, so
diversity can reorder relevant picks but never pull in unrelated ones.
Series policy is identity; all pilots fail closed pending their own gates.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from datetime import timedelta
from math import isfinite, log1p, sqrt

from hyperion.catalog.feature_contracts import platform_matches
from hyperion.catalog.tag_classes import MODE_TAGS
from hyperion.evidence import CompletionSignal, EvidenceRef
from hyperion.favourites.anchor import declaration_ref, favourite_property, favourite_refs
from hyperion.favourites.contracts import DeclaredFavourite
from hyperion.profile.affinity import (
    AffinityProjection,
    CentroidBasis,
    MemberVector,
    project_affinity,
)
from hyperion.profile.contracts import ProfileSourceContribution
from hyperion.profile.evidence import TasteAnchor
from hyperion.profile.external import ExternalGameSource
from hyperion.recommender.channels import ownership
from hyperion.recommender.contracts import (
    Candidate,
    CandidateTrace,
    PilotFlags,
    RankingInputs,
    RunRequest,
)
from hyperion.recommender.editions import edition_base_key
from hyperion.recommender.policy import CandidatePolicyFacts, eligibility, preference_adjustments

# Nine observed examples plus the candidate itself keeps cited app IDs <=10.
MAX_CITED_SOURCE_EXAMPLES = 9


def completion_refs(app_id: int, signals: tuple[CompletionSignal, ...]) -> tuple[EvidenceRef, ...]:
    """Cite the provider records behind an observed_completed exclusion in the saved trace."""
    return tuple(
        EvidenceRef(
            f"completion:{app_id}:{signal.platform}:{signal.source_key}",
            "completion_unlock",
            "observed_play",
            (app_id,) if app_id > 0 else (),
            signal.unlocked_at,
            1,
            None,
            "supported",
            signal.citation(),
        )
        for signal in signals
    )


def _same_edition(favourite: DeclaredFavourite, candidate: Candidate) -> bool:
    """A favourite never supports, nor is compared with, itself or another edition of itself.

    The exact app matters since a favourite reported playing or paused stays a candidate.
    """
    return favourite.app_id == candidate.app_id or (
        favourite.name is not None
        and edition_base_key(favourite.name) == edition_base_key(candidate.name)
    )


def favourite_similarities(
    candidate: Candidate,
    anchors: Iterable[TasteAnchor],
    favourites: dict[int, DeclaredFavourite],
) -> tuple[tuple[float | None, TasteAnchor], ...]:
    """Candidate cosine to each declared favourite's anchor (Similar mode only)."""
    return tuple(
        (cosine(candidate.embedding, anchor.embedding), anchor)
        for anchor in anchors
        if (favourite := favourites.get(anchor.app_ids[0])) is not None
        and not _same_edition(favourite, candidate)
    )


def retrieval_favourite_ids(candidate: Candidate) -> set[int]:
    """The favourites the interest channel retrieved this candidate for."""
    ids: set[int] = set()
    for ref in candidate.evidence:
        cited = ref.detail.get("favourite_app_ids") if ref.kind == "retrieval" else None
        if isinstance(cited, tuple):
            ids.update(app for app in cited if isinstance(app, int))
    return ids


SECONDARY_WEIGHT = 0.005  # a tiebreak only: the mode's primary signal leads
RELEVANCE_FLOOR = 0.6
MMR_RELEVANCE = 0.75
# How a game is played, not what it is. A title with these tags and no
# single-player tag is treated as multiplayer-only.
MULTIPLAYER_TAGS = frozenset(
    {
        "multiplayer",
        "multi-player",
        "online pvp",
        "pvp",
        "co-op",
        "online co-op",
        "massively multiplayer",
        "mmorpg",
        "battle royale",
    }
)
MIN_MULTIPLAYER_FIT = 0.35


def _multiplayer_only(tags: Iterable[str]) -> bool:
    folded = {t.casefold() for t in tags}
    return bool(folded & MULTIPLAYER_TAGS) and "singleplayer" not in folded


def multiplayer_only_share(
    sources: Iterable[ProfileSourceContribution], native: Iterable[ExternalGameSource]
) -> float | None:
    """Share of observed play weight spent in multiplayer-only titles; None without play."""
    total = multiplayer = 0.0
    for source in sources:
        total += source.base_weight
        if _multiplayer_only(t for t, _ in source.tag_contributions):
            multiplayer += source.base_weight
    for game in native:
        if not game.tags:
            continue  # No public attributes: its play mode is unknown, not solo.
        weight = log1p(max(0.0, game.playtime_minutes))
        total += weight
        if _multiplayer_only(game.tags):
            multiplayer += weight
    return multiplayer / total if total > 0 else None


def mode_fit(candidate: Candidate, share: float | None) -> float:
    """Down-weight multiplayer-only titles for players whose history rarely includes them."""
    verified_online_only = any(
        e.kind == "catalog_capability"
        and e.strength == "supported"
        and e.detail.get("verified") is True
        and e.detail.get("capability") == "multiplayer_only"
        for e in candidate.evidence
    )
    if share is None or not (verified_online_only or _multiplayer_only(candidate.tags)):
        return 1.0
    return min(1.0, MIN_MULTIPLAYER_FIT + 2.0 * share)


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


def _without_self(
    app_id: int,
    anchor: TasteAnchor,
    basis: CentroidBasis | None,
    member: MemberVector | None,
) -> tuple[float, ...]:
    """The anchor a played title is judged against: its own vector taken back out.

    A title always resembles a centroid it helped build, and most of all a small one.
    """
    if basis is None or member is None or app_id not in anchor.vector_app_ids:
        return anchor.embedding
    return basis.without(member.vector, member.base_weight)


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
    bases = {id(a): b for a, b in zip(affinity.anchors, affinity.anchor_bases, strict=False)}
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
        if tag.casefold() not in MODE_TAGS
    }
    share = multiplayer_only_share(
        (s for s in inputs.profile_snapshot.source_contributions if s.app_id in supported),
        native_sources,
    )
    traces: dict[int, CandidateTrace] = {}
    scores: dict[int, float] = {}
    vectors = {c.app_id: c.embedding for c in candidates}
    favourite_by_app = {f.app_id: f for f in inputs.favourites}
    favourite_anchor_by_app = {a.app_ids[0]: a for a in affinity.favourite_anchors}
    for candidate in sorted(candidates, key=lambda c: c.app_id):
        state = inputs.game_states.get(candidate.app_id)
        completions = inputs.completions.get(candidate.app_id, ())
        codes = eligibility(
            candidate,
            CandidatePolicyFacts(
                explicit_state=state.status if state else None,
                excluded=state.excluded if state else False,
                enjoyment=state.enjoyment if state else None,
                completion=completions[0] if completions else None,
                declared_favourite=candidate.app_id in favourite_by_app,
            ),
        )
        if not platform_matches(candidate.app_id, candidate.platforms, request.context.platform):
            codes += ("outside_platform",)
        pool = ownership(candidate.app_id, inputs)
        if candidate.app_id in inputs.active_dismissed_app_ids:
            codes += ("active_dismissal",)
        if (
            pool != "owned"
            # Uncertain membership keeps its own honest "unknown" presentation.
            and candidate.app_id not in inputs.uncertain_app_ids
            and inputs.played_edition_keys
            and edition_base_key(candidate.name) in inputs.played_edition_keys
        ):
            # Another edition of something already owned or played is not a discovery.
            codes += ("edition_of_played",)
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
                (
                    *(
                        completion_refs(candidate.app_id, completions)
                        if "observed_completed" in codes
                        else ()
                    ),
                    *(
                        (declaration_ref(favourite_by_app[candidate.app_id]),)
                        if "declared_favourite" in codes
                        else ()
                    ),
                ),
                {},
                candidate.feature_hash,
            )
            continue
        member = affinity.member_vectors.get(candidate.app_id)
        similarities = tuple(
            (
                cosine(
                    candidate.embedding,
                    _without_self(candidate.app_id, a, bases.get(id(a)), member),
                ),
                a,
            )
            for a in anchors
        )
        # Similar only: a declared favourite is one more anchor in the max, but never in the
        # observed-support filters below, so a favourite-only max cites no played title.
        favoured = (
            favourite_similarities(candidate, affinity.favourite_anchors, favourite_by_app)
            if request.mode == "similar"
            else ()
        )
        lifetime = max(
            (v for v, _ in (*similarities, *favoured) if v is not None),
            default=None,
        )
        recent_centroid = (
            affinity.recent_basis.without(member.vector, member.recent_weight)
            if member is not None and member.recent_weight > 0
            else affinity.recent_taste_embedding
        )
        recent = cosine(candidate.embedding, recent_centroid) if fresh else None
        tags = {t.casefold() for t in candidate.tags} - MODE_TAGS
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
        fit = mode_fit(candidate, share)
        scores[candidate.app_id] = (primary + SECONDARY_WEIGHT * secondary) * factor * fit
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
        # A played title is never evidence for itself: its own membership of an anchor
        # or its own tags say nothing about whether it fits the rest of the history.
        vector_support_ids.discard(candidate.app_id)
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
            if source.app_id not in supported or source.app_id == candidate.app_id:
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
        # Favourites behind this pick: those the interest channel retrieved it for, plus the
        # one whose cosine made the Similar max. Each is cited through the property the
        # candidate actually shares with it, else as catalog similarity alone.
        supporting = retrieval_favourite_ids(candidate)
        if request.mode == "similar" and lifetime is not None and lifetime > 0:
            supporting.update(a.app_ids[0] for v, a in favoured if v == lifetime)
        favourite_support = [
            (
                favourite_by_app[app],
                favourite_property(
                    favourite_anchor_by_app[app],
                    candidate_facets=candidate.facets,
                    candidate_tags=candidate.tags,
                ),
            )
            for app in sorted(supporting)
            if app in favourite_by_app
            and app in favourite_anchor_by_app
            and not _same_edition(favourite_by_app[app], candidate)
        ]
        refs.extend(favourite_refs(favourite_support))
        traces[candidate.app_id] = CandidateTrace(
            candidate.app_id,
            pool,
            candidate.channels,
            not codes,
            codes,
            primary,
            primary * factor * fit,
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
                "mode_fit": fit,
                "series_multiplier": 1.0,
                "supporting_source_count": float(len(combined)),
                "cited_source_count": float(len(cited)),
            },
            candidate.feature_hash,
        )
    remaining = [app for app, trace in traces.items() if trace.eligible]
    best = max((scores[a] for a in remaining), default=0.0)
    relevance = {app: scores[app] / best if best > 0 else 0.0 for app in remaining}
    selected: list[int] = []
    penalties: dict[int, float] = defaultdict(float)
    previous = inputs.previous_suggested_app_ids

    def tier(app: int) -> int:
        # Relevant picks first; a refresh prefers relevant ones not already shown.
        # Below-floor candidates only follow once every relevant one is used.
        relevant = relevance[app] >= RELEVANCE_FLOOR
        if not relevant:
            return 2
        return int(bool(request.force_refresh and previous and app in previous))

    def selection(app: int) -> float:
        return MMR_RELEVANCE * relevance[app] - (1 - MMR_RELEVANCE) * penalties[app]

    while remaining:
        app = min(remaining, key=lambda a: (tier(a), -selection(a), a))
        trace = traces[app]
        traces[app] = replace(
            trace,
            selection_score=selection(app),
            features={
                **trace.features,
                "relevance": relevance[app],
                "diversity_penalty": penalties[app],
                "previously_suggested": float(app in previous),
            },
        )
        selected.append(app)
        remaining.remove(app)
        for other in remaining:
            penalties[other] = max(penalties[other], cosine(vectors[app], vectors[other]) or 0.0)
    return tuple(traces[a] for a in (*selected, *(a for a in traces if not traces[a].eligible)))
