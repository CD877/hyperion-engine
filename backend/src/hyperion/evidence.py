"""Pure leaf types shared by profile and ranking; no SQL/HTTP dependencies."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from hyperion.immutable import ImmutableMapping, freeze_mapping

Strength = Literal["unknown", "limited", "supported"]
Ownership = Literal["owned", "unowned", "unknown"]


@dataclass(frozen=True)
class EvidenceRef:
    evidence_id: str
    kind: str
    source: str
    app_ids: tuple[int, ...]
    observed_at: datetime | None
    sample_size: int
    coverage: float | None
    strength: Strength
    detail: ImmutableMapping[str, object]

    def __post_init__(self) -> None:
        object.__setattr__(self, "detail", freeze_mapping(self.detail))
