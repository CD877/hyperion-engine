"""Structured score-explanation types.

The recommender's flat `reasons: list[str]` field is fine for the UI's
bullet-list display, but it's lossy: the scorer's actual trait-fit values,
the weights it applied, and the nearest-neighbour game references all
collapse into 1-2 strings of human text. Stage B's LLM Taste Narrative
will need the underlying numbers to produce good prose ("you scored 0.85
on session fit and 0.62 on tag overlap; what stood out was Fighting").

This module defines a uniform `Explanation` schema that every scorer
populates. Backwards-compatible: callers that only read `reasons` keep
working unchanged. The flat `reasons` field is still computed (it's the
display surface today and we don't want to push UI work into this PR).

Design choices:

- **Dataclasses, not Pydantic.** Scorers are pure-function hot paths; we
  don't need Pydantic validation overhead there. The route layer converts
  to dicts at the boundary.

- **Mode-agnostic shape.** Similar, Playstyle, and Mood populate the same
  schema. Empty `contributions`/`neighbours`/`adjustments` lists are
  fine — consumers iterate and filter. Avoids three parallel schemas.

- **Numeric values stay floats, not strings.** The whole point is to
  preserve numbers for downstream consumers. UI formatting happens at the
  display layer, not at scorer time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TraitContribution:
    """One trait's contribution to the candidate's base score.

    `name` is a stable identifier ("session_fit", "tag_overlap", etc.) for
    downstream code to filter on. `label` is human-readable and mirrors the
    text that would appear in the flat `reasons` list. `detail` carries
    free-form per-trait context: for tag matches it's the matched tag;
    for session fits it's the matched-anchor type (median vs marathon).
    """

    name: str
    fit: float
    weight: float
    label: str
    detail: dict[str, Any] | None = None


@dataclass(frozen=True)
class NeighbourRef:
    """A reference owned-game the scorer compared this candidate against.

    Currently only Similar mode emits these (each candidate names the one
    top-3 game it scored highest against). Playstyle could surface them
    too in a later refactor — the tag-overlap component implicitly cites
    games via tag matching, but the explicit nearest-neighbour list is the
    cleaner signal.
    """

    app_id: int | None
    name: str
    similarity: float
    playtime_hours: int | None = None


@dataclass(frozen=True)
class ScoreAdjustment:
    """A multiplicative adjustment applied after base scoring.

    Captures *why* a candidate ended up with a different final score than
    its trait-weighted sum suggests. `applied` is True when the factor
    actually moved the score (i.e. != 1.0); consumers can ignore no-op
    adjustments when rendering. Storing the no-op cases anyway lets us
    surface things like "no genre penalty applied" affirmatively in
    debug views.
    """

    name: str
    factor: float
    applied: bool
    reason: str


@dataclass
class Explanation:
    """Structured trace of how a candidate's score was computed.

    Not frozen because the engine may overwrite `final_score` after
    post-scoring normalisation (the normalised score that gets returned
    to the client). Other fields are populated once by the scorer and
    shouldn't be mutated downstream.
    """

    mode: str
    base_score: float
    final_score: float
    contributions: list[TraitContribution] = field(default_factory=list)
    neighbours: list[NeighbourRef] = field(default_factory=list)
    adjustments: list[ScoreAdjustment] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialise to JSON-safe dict for API responses."""
        return {
            "mode": self.mode,
            "base_score": round(self.base_score, 4),
            "final_score": round(self.final_score, 4),
            "contributions": [
                {
                    "name": c.name,
                    "fit": round(c.fit, 4),
                    "weight": round(c.weight, 4),
                    "weighted": round(c.fit * c.weight, 4),
                    "label": c.label,
                    "detail": c.detail,
                }
                for c in self.contributions
            ],
            "neighbours": [
                {
                    "app_id": n.app_id,
                    "name": n.name,
                    "similarity": round(n.similarity, 4),
                    "playtime_hours": n.playtime_hours,
                }
                for n in self.neighbours
            ],
            "adjustments": [
                {
                    "name": a.name,
                    "factor": round(a.factor, 4),
                    "applied": a.applied,
                    "reason": a.reason,
                }
                for a in self.adjustments
            ],
        }
