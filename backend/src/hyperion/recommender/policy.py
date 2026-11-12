"""evidence-v1 direct policy. No observed inactivity, duration or dislike heuristic.

The one observed fact that excludes is a cited completion record (an unlock whose own
text says the game was finished, the platinum, or a complete unlock set). It applies only
while the reported state is unknown: any state the player reported outranks it.

A game the owner declared a favourite is not suggested back to them (`declared_favourite`):
it is exactly that title that shapes their suggestions. The one exception is a game they
report as playing or paused, which stays eligible as a resumable pick.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Literal

from hyperion.evidence import CompletionSignal
from hyperion.recommender.contracts import Candidate


@dataclass(frozen=True)
class CandidatePolicyFacts:
    explicit_state: str | None = None
    excluded: bool = False
    enjoyment: Literal["enjoyed", "not_for_me"] | None = None
    averse_facets: tuple[str, ...] = ()
    interested_facets: tuple[str, ...] = ()
    playtime_minutes: int | None = None
    last_played: datetime | None = None
    hltb_main_hours: float | None = None
    completion: CompletionSignal | None = None
    declared_favourite: bool = False


def eligibility(candidate: Candidate, facts: CandidatePolicyFacts) -> tuple[str, ...]:
    """Return direct do-not-show facts only, consistently across all channels."""
    return tuple(
        code
        for applies, code in (
            (facts.excluded, "explicit_exclusion"),
            (facts.explicit_state == "completed", "explicit_completed"),
            (facts.explicit_state == "played_elsewhere", "reported_played_elsewhere"),
            (facts.enjoyment == "not_for_me", "reported_not_for_me"),
            # A declared favourite is a game the player already knows and named: it shapes
            # suggestions and is not suggested back, except while they report it playing or
            # paused (a resumable pick; Dennie, 2026-11-11). The one place to change it.
            (
                facts.declared_favourite and facts.explicit_state not in ("playing", "paused"),
                "declared_favourite",
            ),
            (
                facts.completion is not None and facts.explicit_state in (None, "unknown"),
                "observed_completed",
            ),
        )
        if applies
    )


def preference_adjustments(
    candidate: Candidate, weights: Mapping[str, float], revision: int
) -> tuple[float, tuple[dict[str, object], ...]]:
    """Multiply matching declared facets, disclosing each factor and final cap."""
    multiplier = 1.0
    factors: list[dict[str, object]] = []
    for facet in sorted(set(candidate.facets) & weights.keys()):
        weight = weights[facet]
        if not isfinite(weight) or weight <= 0:
            raise ValueError("Preference factor must be finite and positive")
        if weight == 1:
            continue
        factors.append(
            {"kind": "explicit_facet", "facet": facet, "factor": weight, "revision": revision}
        )
        multiplier *= weight
    capped = min(4.0, max(0.25, multiplier))
    if capped != multiplier:
        factors.append({"kind": "aggregate_cap", "factor": capped, "uncapped": multiplier})
    return capped, tuple(factors)
