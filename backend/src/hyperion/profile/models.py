"""One deeply immutable profile value for observed snapshots and legacy consumers.

Legacy trait slots remain readable for historical snapshots only. New evidence-v1
builds leave invented session/difficulty/retention slots inert; ranking owns their
removal from current policies. Serialize with Pydantic TypeAdapter, never asdict.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from hyperion.evidence import EvidenceRef
from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.profile.evidence import TasteAnchor
from hyperion.profile.external import ExternalGameSource


@dataclass(frozen=True)
class PlayerProfile:
    steam_id: int
    computed_at: datetime
    taste_embedding: tuple[float, ...] = ()
    games_owned: int | None = None
    total_playtime_minutes: int = 0
    completionist: float = 0.0
    avg_session_hours: float = 0.0
    stickiness: float = 0.0
    recency_drift: float = 0.0
    difficulty_seeker: float = 0.0
    genre_fingerprint: ImmutableMapping[str, float] = field(default_factory=dict)
    session_profile: str = "unknown"
    recent_taste_embedding: tuple[float, ...] = ()
    recent_session_profile: str = ""
    inferred_total_sessions: int = 0
    inferred_median_session_hours: float = 0.0
    inferred_p90_session_hours: float = 0.0
    binge_coefficient: float = 0.0
    achievement_velocity: float = 0.0
    weekday_distribution: tuple[float, ...] = (0.0,) * 7
    hour_distribution: tuple[float, ...] = (0.0,) * 24
    dominant_curve_shape: str = "unknown"
    evidence: tuple[EvidenceRef, ...] = ()
    interest_anchors: tuple[TasteAnchor, ...] = ()
    profile_schema_version: str = "legacy-v0"
    external_sources: tuple[ExternalGameSource, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "taste_embedding",
            "recent_taste_embedding",
            "weekday_distribution",
            "hour_distribution",
            "evidence",
            "interest_anchors",
            "external_sources",
        ):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        object.__setattr__(self, "genre_fingerprint", freeze_mapping(self.genre_fingerprint))
