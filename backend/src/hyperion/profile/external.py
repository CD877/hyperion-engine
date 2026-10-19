"""Immutable native game evidence, separate from the Steam candidate catalog."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from math import isfinite, log1p

from hyperion.catalog.feature_contracts import canonical_json, make_encoder_input


def has_recent_observation(
    observations: Sequence[tuple[datetime, datetime]], as_of: datetime
) -> bool:
    """A capture and its last-played timestamp must qualify together."""
    return any(
        timedelta(0) <= as_of - played <= timedelta(days=14)
        and timedelta(0) <= as_of - observed <= timedelta(hours=24)
        for observed, played in observations
    )


@dataclass(frozen=True)
class ExternalGameSource:
    source_id: str
    platform: str
    name: str
    tags: tuple[str, ...]
    facets: tuple[str, ...]
    playtime_minutes: float
    source_keys: tuple[str, ...]
    observed_at: datetime
    last_played_at: datetime | None = None
    metadata_source_urls: tuple[str, ...] = ()
    recent_weight: float = 0.0
    embedding: tuple[float, ...] | None = None
    canonical_input_hash: str | None = None
    embedding_input_hash: str | None = None
    embedding_encoder_version: str | None = None
    play_observations: tuple[tuple[datetime, datetime], ...] = ()

    def __post_init__(self) -> None:
        for field in ("tags", "facets", "source_keys", "metadata_source_urls"):
            object.__setattr__(self, field, tuple(getattr(self, field)))
        object.__setattr__(
            self, "play_observations", tuple(tuple(pair) for pair in self.play_observations)
        )
        if any(stamp.utcoffset() is None for pair in self.play_observations for stamp in pair):
            raise ValueError("Native observation timestamps must be timezone aware")
        if self.embedding is not None:
            object.__setattr__(self, "embedding", tuple(self.embedding))
            if len(self.embedding) != 384 or any(not isfinite(v) for v in self.embedding):
                raise ValueError("Native embedding must contain 384 finite values")
        if not self.source_id or not self.name or not self.source_keys:
            raise ValueError("Native source requires a real provider identity and name")
        if self.observed_at.utcoffset() is None or (
            self.last_played_at is not None and self.last_played_at.utcoffset() is None
        ):
            raise ValueError("Native observation timestamps must be timezone aware")
        if any(not isfinite(w) or w < 0 for w in (self.playtime_minutes, self.recent_weight)):
            raise ValueError("Native weights must be finite and nonnegative")

    @property
    def base_weight(self) -> float:
        # A game in played history is still evidence when Sony omits duration.
        return log1p(max(1, self.playtime_minutes))

    @property
    def tag_contributions(self) -> tuple[tuple[str, float], ...]:
        return tuple((tag, self.base_weight) for tag in self.tags)

    @property
    def facet_contributions(self) -> tuple[tuple[str, float], ...]:
        return tuple((facet, self.base_weight) for facet in self.facets)

    @property
    def feature_hash(self) -> str:
        # Public attributes only; private history is retained in the profile JSON.
        return hashlib.sha256(
            canonical_json(
                {
                    "source_id": self.source_id,
                    "platform": self.platform,
                    "name": self.name,
                    "tags": self.tags,
                    "facets": self.facets,
                    "metadata_source_urls": self.metadata_source_urls,
                    "embedding": self.embedding,
                    "canonical_input_hash": self.canonical_input_hash,
                    "embedding_input_hash": self.embedding_input_hash,
                    "embedding_encoder_version": self.embedding_encoder_version,
                }
            ).encode("utf-8")
        ).hexdigest()

    def current_recent_weight(self, as_of: datetime) -> float:
        observations = self.play_observations or (
            ((self.observed_at, self.last_played_at),) if self.last_played_at is not None else ()
        )
        if not has_recent_observation(observations, as_of):
            return 0.0
        return self.base_weight

    def verified_embedding(self, expected_encoder_version: str | None) -> bool:
        encoded = make_encoder_input(self.name, self.tags)
        return bool(
            self.embedding is not None
            and expected_encoder_version
            and self.embedding_encoder_version == expected_encoder_version
            and self.canonical_input_hash == encoded.input_hash
            and self.embedding_input_hash == encoded.input_hash
        )

    def citation(self) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "name": self.name,
            "platform": self.platform,
            "metadata_source_urls": self.metadata_source_urls,
            "feature_hash": self.feature_hash,
        }


def current_external_sources(
    sources: Sequence[ExternalGameSource], current: Sequence[ExternalGameSource], as_of: datetime
) -> tuple[ExternalGameSource, ...]:
    """No disconnected or replaced source can support a current request."""
    live = {s.source_id: s for s in current}
    return tuple(
        replace(source, recent_weight=live[source.source_id].current_recent_weight(as_of))
        for source in sources
        if source.source_id in live and source.source_keys == live[source.source_id].source_keys
    )


def enrich_external_sources(
    sources: Sequence[ExternalGameSource], *, as_of: datetime, expected_encoder_version: str | None
) -> tuple[ExternalGameSource, ...]:
    """Encode public name/tags only with verified local bytes; tags survive absence."""
    from hyperion.catalog import encoder

    result = tuple(replace(s, recent_weight=s.current_recent_weight(as_of)) for s in sources)
    if (
        not result
        or expected_encoder_version is None
        or encoder.verified_encoder_version() != expected_encoder_version
    ):
        return result
    encoded = [make_encoder_input(source.name, source.tags) for source in result]
    try:
        vectors = encoder.load_encoder().encode(
            [value.text for value in encoded], normalize_embeddings=True
        )
        enriched = tuple(
            replace(
                source,
                embedding=tuple(float(v) for v in vector),
                canonical_input_hash=value.input_hash,
                embedding_input_hash=value.input_hash,
                embedding_encoder_version=expected_encoder_version,
            )
            for source, value, vector in zip(result, encoded, vectors, strict=True)
        )
    except (RuntimeError, OSError, ValueError):
        return result
    # Recheck artifact identity after loading/encoding before stamping provenance.
    return enriched if encoder.verified_encoder_version() == expected_encoder_version else result
