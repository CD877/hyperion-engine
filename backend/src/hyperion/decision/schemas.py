"""Decision Report response shapes.

`DecisionItem` is the internal dataclass the service produces; `DecisionReport`
is the FastAPI response model. Keeping them as separate types means the
service stays Pydantic-free (cheap to unit-test) and the route layer owns
all JSON-shaping concerns.

The frontend type in `frontend/src/lib/api.ts` mirrors this shape one-for-one
— if you add a field here, add it there.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from hyperion.decision.verdicts import Confidence, SourceMode, Verdict

# ---------------------------------------------------------------------------
# Internal (service-layer) dataclass
# ---------------------------------------------------------------------------


@dataclass
class DecisionItem:
    """One row in the decision report. Service-layer struct.

    `igdb_game_id` is None when the catalog row has no IGDB mapping yet
    (Step 1's `canonical-ids` backfill hasn't filled it, or the game just
    doesn't exist in IGDB). The frontend handles None gracefully — it
    drops the link but still shows the card.

    `risk` and `best_time_to_play` are None when we lack the signal to be
    honest about them — surfacing a placeholder would be worse than
    silence.
    """

    app_id: int
    name: str
    cover_url: str
    score: float
    verdict: Verdict
    confidence: Confidence
    why_this_fits: str
    risk: str | None
    best_time_to_play: str | None
    evidence_tags: list[str]
    source_mode: SourceMode
    igdb_game_id: int | None = None
    # Subgenre facets matched by the candidate (e.g. "jrpg",
    # "netherrealm_cinematic_fighter"). Populated from `decision.facets`.
    # Used by the preference layer for score adjustment and by the (future)
    # feedback UI to populate `feedback_reason = wrong_subgenre`.
    facets: list[str] = field(default_factory=list)
    # Original rank within its source pool — useful for feedback rows and
    # for analytics ("did the top pick get clicked?").
    rank: int = 0


@dataclass
class DecisionSection:
    """A bucket of items for one verdict (or 'PLAY_NEXT' etc.)."""

    verdict: Verdict
    label: str
    description: str
    items: list[DecisionItem] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Pydantic response models (route-layer)
# ---------------------------------------------------------------------------


class DecisionItemOut(BaseModel):
    app_id: int
    igdb_game_id: int | None = None
    name: str
    cover_url: str
    score: float
    verdict: Verdict
    confidence: Confidence
    why_this_fits: str
    risk: str | None = None
    best_time_to_play: str | None = None
    evidence_tags: list[str] = Field(default_factory=list)
    facets: list[str] = Field(default_factory=list)
    source_mode: SourceMode
    rank: int


class DecisionSectionOut(BaseModel):
    verdict: Verdict
    label: str
    description: str
    items: list[DecisionItemOut] = Field(default_factory=list)


class DecisionReport(BaseModel):
    """Top-level response for `POST /recommend/decision-report`."""

    steam_id: int
    source_mode: SourceMode
    sections: list[DecisionSectionOut]
    # Flat list of every item — frontend can read either, but flat is the
    # source-of-truth for analytics + feedback rows (one feedback row per
    # `app_id` + `rank` + `verdict` shown).
    items: list[DecisionItemOut]
    # Cold-start / safe-degradation breadcrumbs the UI can show inline.
    # Empty list when nothing degraded.
    notes: list[str] = Field(default_factory=list)


def to_out(item: DecisionItem) -> DecisionItemOut:
    """Internal dataclass -> Pydantic response model."""
    return DecisionItemOut(
        app_id=item.app_id,
        igdb_game_id=item.igdb_game_id,
        name=item.name,
        cover_url=item.cover_url,
        score=item.score,
        verdict=item.verdict,
        confidence=item.confidence,
        why_this_fits=item.why_this_fits,
        risk=item.risk,
        best_time_to_play=item.best_time_to_play,
        evidence_tags=list(item.evidence_tags),
        facets=list(item.facets),
        source_mode=item.source_mode,
        rank=item.rank,
    )


# Per-verdict UI labels + section descriptions. Kept in one place so frontend
# and tests reference the same canonical strings.
SECTION_LABELS: dict[Verdict, tuple[str, str]] = {
    Verdict.PLAY_NEXT: (
        "Play next from your backlog",
        "Owned games that fit your current taste — pick one up tonight.",
    ),
    Verdict.BUY_OR_WISHLIST: (
        "Buy or wishlist next",
        "Strong fits you don't own yet. High confidence we'd recommend these at full price.",
    ),
    Verdict.WAIT_FOR_SALE: (
        # The Verdict enum value stays WAIT_FOR_SALE for backend stability
        # (feedback rows, analytics, classifier). The user-facing label
        # deliberately drops the "Wait for sale" wording — we have no Steam
        # price data, so promising sale intelligence overclaims. "Wishlist
        # for later" is honest: solid match, not urgent.
        "Wishlist for later",
        "Solid matches that aren't urgent — wishlist and revisit later.",
    ),
    Verdict.LIKELY_BOUNCE: (
        "Likely skip / bounce risk",
        "Behavioural signals suggest you'd bounce off these. Save your time.",
    ),
    Verdict.ALREADY_PLAYED_RISK: (
        "Already played elsewhere?",
        "Cross-platform evidence suggests you've already played these on another store.",
    ),
}
