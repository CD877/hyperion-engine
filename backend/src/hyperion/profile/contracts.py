"""Immutable source snapshot seam. Sources keep private weights, not copied vectors."""

from dataclasses import dataclass
from math import isfinite
from uuid import UUID

from hyperion.catalog.feature_contracts import CatalogFeatureData
from hyperion.profile.models import PlayerProfile


@dataclass(frozen=True)
class ProfileSourceContribution:
    app_id: int
    base_weight: float
    tag_contributions: tuple[tuple[str, float], ...]
    facet_contributions: tuple[tuple[str, float], ...]
    feature_hash: str
    recent_weight: float = 0.0

    def __post_init__(self) -> None:
        if any(
            not isfinite(weight) or weight < 0 for weight in (self.base_weight, self.recent_weight)
        ):
            raise ValueError("Source weight must be finite and nonnegative")


@dataclass(frozen=True)
class ProfileSnapshot:
    snapshot_id: UUID
    profile_version: str
    profile: PlayerProfile
    builder_version: str
    ingestion_revision: int
    catalog_version: str
    source_contributions: tuple[ProfileSourceContribution, ...] = ()


@dataclass(frozen=True)
class ProfileBuildResult:
    profile: PlayerProfile
    source_contributions: tuple[ProfileSourceContribution, ...]
    public_features: tuple[CatalogFeatureData, ...]

    def __post_init__(self) -> None:
        features = {feature.feature_hash: feature.app_id for feature in self.public_features}
        if len(features) != len(self.public_features):
            raise ValueError("Duplicate public feature references")
        for source in self.source_contributions:
            if features.get(source.feature_hash) != source.app_id:
                raise ValueError("Each source requires its matching public feature")
