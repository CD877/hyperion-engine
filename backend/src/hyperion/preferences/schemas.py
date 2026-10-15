"""Full replacement request bodies for the frozen private correction API."""

from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from hyperion.decision.facets import ALL_FACETS
from hyperion.preferences.contracts import AvailableMinutes, Enjoyment, GameStatus


class UnknownFacet(ValueError):
    pass


Weight = Annotated[float, Field(ge=0.25, le=2.0, allow_inf_nan=False)]
Revision = Annotated[int, Field(ge=0, le=2**31 - 1, strict=True)]


class PreferencesReplace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_revision: Revision
    facet_weights: dict[str, Weight] = Field(max_length=21)
    timezone: str | None
    typical_available_minutes: AvailableMinutes | None

    @field_validator("facet_weights")
    @classmethod
    def known_facets(cls, weights: dict[str, float]) -> dict[str, float]:
        if set(weights) - set(ALL_FACETS):
            raise UnknownFacet("Unknown facet")
        return weights

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("Unknown IANA timezone") from None
        return value


class GameStateReplace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_revision: Revision
    status: GameStatus
    excluded: bool
    enjoyment: Enjoyment | None
    platform: str | None = Field(max_length=40)
    note: str | None = Field(max_length=500)
