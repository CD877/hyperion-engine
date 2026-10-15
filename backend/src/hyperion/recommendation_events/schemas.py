"""Canonical transport types and immutable internal service results."""

from dataclasses import dataclass

from hyperion.private_api_contract import (
    EventCreate as EventCreate,
)
from hyperion.private_api_contract import (
    EventOut as EventOut,
)
from hyperion.private_api_contract import (
    EventReceipt as EventReceipt,
)
from hyperion.private_api_contract import (
    ObservationOut as ObservationOut,
)
from hyperion.private_api_contract import (
    RunOutcomeSummary as RunOutcomeSummary,
)


@dataclass(frozen=True)
class EventResult:
    receipt: EventReceipt
    created: bool


@dataclass(frozen=True)
class ActiveDismissals:
    app_ids: frozenset[int]
    digest: str
