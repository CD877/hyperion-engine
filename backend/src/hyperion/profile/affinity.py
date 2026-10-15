"""Pure current affinity derived from retained sources and current user testimony."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from hyperion.catalog.feature_contracts import CatalogFeatureData, is_embedding_verified
from hyperion.evidence import EvidenceRef
from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.contracts import ProfileSourceContribution
from hyperion.profile.embedding import compute_taste_embedding
from hyperion.profile.evidence import TasteAnchor
from hyperion.profile.traits import compute_genre_fingerprint


@dataclass(frozen=True)
class AffinityProjection:
    supporting_app_ids: tuple[int, ...]
    taste_embedding: tuple[float, ...]
    recent_taste_embedding: tuple[float, ...]
    genre_fingerprint: ImmutableMapping[str, float]
    anchors: tuple[TasteAnchor, ...]
    evidence: tuple[EvidenceRef, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "genre_fingerprint", freeze_mapping(self.genre_fingerprint))


def project_affinity(
    source_contributions: Sequence[ProfileSourceContribution],
    public_features: Mapping[str, CatalogFeatureData],
    *,
    game_states: Mapping[int, UserGameState],
    preferences: PreferencesOut,
    expected_encoder_version: str | None,
    tag_idf: Mapping[str, float] | None = None,
) -> AffinityProjection:
    """Only not_for_me removes support; exclusion/status do not infer dislike.

    Features resolve once by immutable hash. Missing/mismatched references fail
    closed. Missing provenance leaves tags usable but never supplies a vector.
    """
    sources = sorted(
        (
            s
            for s in source_contributions
            if s.base_weight > 0
            and not (s.app_id in game_states and game_states[s.app_id].enjoyment == "not_for_me")
        ),
        key=lambda s: s.app_id,
    )
    resolved: list[tuple[ProfileSourceContribution, CatalogFeatureData]] = []
    for source in sources:
        feature = public_features.get(source.feature_hash)
        if (
            feature is None
            or feature.app_id != source.app_id
            or feature.feature_hash != source.feature_hash
        ):
            raise ValueError("Missing or mismatched immutable source feature")
        resolved.append((source, feature))

    def centroid(
        members: Sequence[tuple[ProfileSourceContribution, CatalogFeatureData]],
        recent: bool = False,
    ) -> tuple[tuple[float, ...], tuple[int, ...]]:
        contributors = [
            (s, f)
            for s, f in members
            if expected_encoder_version
            and f.embedding is not None
            and is_embedding_verified(f, expected_encoder_version=expected_encoder_version)
            and (s.recent_weight if recent else s.base_weight) > 0
        ]
        vectors = [
            (f.embedding, s.recent_weight if recent else s.base_weight)
            for s, f in contributors
            if f.embedding is not None
        ]
        return tuple(compute_taste_embedding(vectors)), tuple(s.app_id for s, _ in contributors)

    totals: dict[str, float] = {}
    evidence: list[EvidenceRef] = []
    for source, _feature in resolved:
        for tag, weight in source.tag_contributions:
            totals[tag] = totals.get(tag, 0.0) + weight
        evidence.append(
            EvidenceRef(
                f"play:{source.app_id}",
                "observed_play",
                "observed_play",
                (source.app_id,),
                None,
                1,
                None,
                "limited",
                {"tags": tuple(t for t, _ in source.tag_contributions)},
            )
        )
    lifetime, lifetime_ids = centroid(resolved)
    recent, recent_ids = centroid(resolved, recent=True)
    anchors: list[TasteAnchor] = []
    if resolved:
        anchors.append(
            TasteAnchor(
                tuple(s.app_id for s, _ in resolved),
                lifetime,
                tuple(sorted(totals)),
                "lifetime",
                tuple(f"play:{s.app_id}" for s, _ in resolved),
                lifetime_ids,
            )
        )
    selected = sorted(totals, key=lambda tag: (-totals[tag] * (tag_idf or {}).get(tag, 1.0), tag))[
        :8
    ]
    for tag in selected:
        members = [(s, f) for s, f in resolved if tag in dict(s.tag_contributions)]
        vector, vector_ids = centroid(members)
        anchors.append(
            TasteAnchor(
                tuple(s.app_id for s, _ in members),
                vector,
                (tag,),
                "interest",
                tuple(f"play:{s.app_id}" for s, _ in members),
                vector_ids,
            )
        )
    recent_members = [(s, f) for s, f in resolved if s.recent_weight > 0]
    if recent_members:
        anchors.append(
            TasteAnchor(
                tuple(s.app_id for s, _ in recent_members),
                recent,
                tuple(sorted({t for s, _ in recent_members for t, _ in s.tag_contributions})),
                "recent",
                tuple(f"play:{s.app_id}" for s, _ in recent_members),
                recent_ids,
            )
        )
    for facet, weight in sorted(preferences.facet_weights.items()):
        if weight > 1.0:
            evidence.append(
                EvidenceRef(
                    f"pref:{preferences.revision}:{facet}",
                    "interest",
                    "explicit",
                    (),
                    None,
                    0,
                    None,
                    "limited",
                    {"facet": facet},
                )
            )
    return AffinityProjection(
        tuple(s.app_id for s, _ in resolved),
        lifetime,
        recent,
        compute_genre_fingerprint(totals, tag_idf=tag_idf),
        tuple(anchors),
        tuple(evidence),
    )
