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


CompletionPlatform = Literal["steam", "playstation", "xbox"]
CompletionBasis = Literal["completion_unlock", "platinum", "all_unlocks"]

_PLATFORM_LABEL = {"steam": "Steam", "playstation": "PlayStation", "xbox": "Xbox"}
_RECORD = {"steam": "achievement", "playstation": "trophy", "xbox": "achievement"}


@dataclass(frozen=True)
class CompletionSignal:
    """A provider record whose own content says a game was finished; never a proxy.

    ``completion_unlock`` cites an unlocked achievement or earned trophy whose text says
    the game, story or campaign was completed. ``platinum`` cites the earned PlayStation
    platinum. ``all_unlocks`` cites a complete unlock set with its counts. ``source_key``
    is the platform record key (Steam api name, PSN trophy key, Xbox ``title:achievement``,
    or the title key for a full set).
    """

    platform: CompletionPlatform
    basis: CompletionBasis
    source_key: str
    unlocked_at: datetime | None
    name: str | None = None
    description: str | None = None
    unlocked_count: int | None = None
    total_count: int | None = None

    def citation(self) -> dict[str, object]:
        """JSON-safe facts for saved traces: the record itself, nothing derived."""
        return {
            "platform": self.platform,
            "basis": self.basis,
            "source_key": self.source_key,
            "unlocked_at": self.unlocked_at.isoformat() if self.unlocked_at else None,
            "name": self.name,
            "description": self.description,
            "unlocked_count": self.unlocked_count,
            "total_count": self.total_count,
        }

    def sentence(self) -> str:
        platform = _PLATFORM_LABEL[self.platform]
        when = self.unlocked_at.date().isoformat() if self.unlocked_at else None
        if self.basis == "all_unlocks":
            tail = f", last {when}" if when else ""
            return (
                f"Every {_RECORD[self.platform]} unlocked on {platform} "
                f"({self.unlocked_count} of {self.total_count}){tail}."
            )
        title = f' "{self.name}"' if self.name else ""
        if self.basis == "platinum":
            tail = f", {when}" if when else ""
            return f"Platinum trophy{title} earned on {platform}{tail}."
        text = f" ({self.description})" if self.description else ""
        tail = f", unlocked {when}" if when else ""
        return f"Finished on {platform}: {_RECORD[self.platform]}{title}{text}{tail}."
