"""User testimony contracts, independent of persistence and transport."""

from dataclasses import dataclass, field
from typing import Literal

GameStatus = Literal[
    "unknown", "unplayed", "playing", "paused", "completed", "dropped", "played_elsewhere"
]
Enjoyment = Literal["enjoyed", "not_for_me"]
AvailableMinutes = Literal[15, 30, 60, 120]


@dataclass(frozen=True)
class PreferencesOut:
    revision: int = 0
    declared_input_revision: int = 0
    facet_weights: dict[str, float] = field(default_factory=dict)
    timezone: str | None = None
    typical_available_minutes: AvailableMinutes | None = None


@dataclass(frozen=True)
class UserGameState:
    app_id: int
    revision: int = 0
    status: GameStatus = "unknown"
    excluded: bool = False
    enjoyment: Enjoyment | None = None
    platform: str | None = None
    note: str | None = None
    source: Literal["user_report"] = "user_report"
