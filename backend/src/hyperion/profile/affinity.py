"""Pure current affinity derived from retained sources and current user testimony."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from hyperion.catalog.feature_contracts import CatalogFeatureData, is_embedding_verified
from hyperion.evidence import EvidenceRef
from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.contracts import ProfileSourceContribution
from hyperion.profile.embedding import compute_taste_embedding
from hyperion.profile.evidence import TasteAnchor
from hyperion.profile.external import ExternalGameSource
from hyperion.profile.traits import compute_genre_fingerprint


@dataclass(frozen=True)
class AffinityProjection:
    supporting_app_ids: tuple[int, ...]
    taste_embedding: tuple[float, ...]
    recent_taste_embedding: tuple[float, ...]
    genre_fingerprint: ImmutableMapping[str, float]
    anchors: tuple[TasteAnchor, ...]
    evidence: tuple[EvidenceRef, ...]
    supporting_external_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "genre_fingerprint", freeze_mapping(self.genre_fingerprint))


@dataclass(frozen=True)
class _Member:
    app_id: int | None
    external_id: str | None
    name: str
    base_weight: float
    recent_weight: float
    tags: tuple[tuple[str, float], ...]
    embedding: tuple[float, ...] | None
    ref: EvidenceRef


def project_affinity(
    source_contributions: Sequence[ProfileSourceContribution],
    public_features: Mapping[str, CatalogFeatureData],
    *,
    game_states: Mapping[int, UserGameState],
    preferences: PreferencesOut,
    expected_encoder_version: str | None,
    tag_idf: Mapping[str, float] | None = None,
    external_sources: Sequence[ExternalGameSource] = (),
) -> AffinityProjection:
    """Current catalog and native evidence, with independently verified vectors."""
    members: list[_Member] = []
    for source in sorted(source_contributions, key=lambda s: s.app_id):
        if source.base_weight <= 0 or (
            source.app_id in game_states and game_states[source.app_id].enjoyment == "not_for_me"
        ):
            continue
        feature = public_features.get(source.feature_hash)
        if (
            feature is None
            or feature.app_id != source.app_id
            or feature.feature_hash != source.feature_hash
        ):
            raise ValueError("Missing or mismatched immutable source feature")
        vector = (
            feature.embedding
            if expected_encoder_version
            and is_embedding_verified(feature, expected_encoder_version=expected_encoder_version)
            else None
        )
        ref = EvidenceRef(
            f"play:{source.app_id}",
            "observed_play",
            "observed_play",
            (source.app_id,),
            None,
            1,
            None,
            "limited",
            {"tags": tuple(t for t, _ in source.tag_contributions), "name": feature.name},
        )
        members.append(
            _Member(
                source.app_id,
                None,
                feature.name,
                source.base_weight,
                source.recent_weight,
                source.tag_contributions,
                vector,
                ref,
            )
        )
    for external in sorted(external_sources, key=lambda s: s.source_id):
        vector = (
            external.embedding if external.verified_embedding(expected_encoder_version) else None
        )
        ref = EvidenceRef(
            f"play:{external.source_id}",
            "observed_play",
            "observed_play",
            (),
            external.observed_at,
            1,
            None,
            "limited",
            {
                "tags": external.tags,
                "name": external.name,
                "external_source_id": external.source_id,
                "platform": external.platform,
                "metadata_source_urls": external.metadata_source_urls,
                "playtime_minutes": external.playtime_minutes,
                "metadata_enriched": bool(external.metadata_source_urls),
            },
        )
        members.append(
            _Member(
                None,
                external.source_id,
                external.name,
                external.base_weight,
                external.recent_weight,
                external.tag_contributions,
                vector,
                ref,
            )
        )

    def centroid(
        selected: Sequence[_Member], recent: bool = False
    ) -> tuple[tuple[float, ...], tuple[int, ...], tuple[str, ...]]:
        positive = [
            m
            for m in selected
            if m.embedding is not None and (m.recent_weight if recent else m.base_weight) > 0
        ]
        vectors = [
            (m.embedding, m.recent_weight if recent else m.base_weight)
            for m in positive
            if m.embedding is not None
        ]
        return (
            tuple(compute_taste_embedding(vectors)),
            tuple(m.app_id for m in positive if m.app_id is not None),
            tuple(m.external_id for m in positive if m.external_id is not None),
        )

    def anchor(
        selected: Sequence[_Member],
        tags: tuple[str, ...],
        source: Literal["lifetime", "recent", "interest"],
    ) -> TasteAnchor:
        vector, ids, external_ids = centroid(selected, recent=source == "recent")
        return TasteAnchor(
            tuple(m.app_id for m in selected if m.app_id is not None),
            vector,
            tags,
            source,
            tuple(m.ref.evidence_id for m in selected),
            ids,
            tuple(m.external_id for m in selected if m.external_id is not None),
            external_ids,
        )

    totals: dict[str, float] = {}
    for member in members:
        for tag, weight in member.tags:
            totals[tag] = totals.get(tag, 0.0) + weight
    lifetime, _, _ = centroid(members)
    recent, _, _ = centroid(members, recent=True)
    anchors = [anchor(members, tuple(sorted(totals)), "lifetime")] if members else []
    selected = sorted(totals, key=lambda tag: (-totals[tag] * (tag_idf or {}).get(tag, 1.0), tag))[
        :8
    ]
    for tag in selected:
        anchors.append(anchor([m for m in members if tag in dict(m.tags)], (tag,), "interest"))
    recent_members = [m for m in members if m.recent_weight > 0]
    if recent_members:
        anchors.append(
            anchor(
                recent_members,
                tuple(sorted({t for m in recent_members for t, _ in m.tags})),
                "recent",
            )
        )
    evidence = [m.ref for m in members]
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
        tuple(m.app_id for m in members if m.app_id is not None),
        lifetime,
        recent,
        compute_genre_fingerprint(totals, tag_idf=tag_idf),
        tuple(anchors),
        tuple(evidence),
        tuple(m.external_id for m in members if m.external_id is not None),
    )
