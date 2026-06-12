"""Decision Report v1 — the commercial wedge.

Recommendations alone are commodity. The wedge is helping the user decide:
play now from backlog, buy/wishlist, wait for sale, skip, or "you already
played this elsewhere." This module groups scored candidates into those
buckets via a deterministic classifier (no LLM, no ML) and renders
template-based reason / risk / best-time strings.

Submodules:
- `verdicts`   — `Verdict` + `Confidence` enums + `classify()` pure function
- `templates`  — pure functions that produce `why_this_fits`, `risk`,
                 `best_time_to_play` from existing `PlayerProfile` + `ScoredGame`
- `schemas`    — `DecisionItem` dataclass + Pydantic response model
- `service`    — orchestrator: gather candidates (owned backlog + unowned
                 recommendations), classify, template, group into sections
"""

from hyperion.decision.schemas import DecisionItem, DecisionReport, DecisionSection
from hyperion.decision.verdicts import Confidence, Verdict, classify

__all__ = [
    "Confidence",
    "DecisionItem",
    "DecisionReport",
    "DecisionSection",
    "Verdict",
    "classify",
]
