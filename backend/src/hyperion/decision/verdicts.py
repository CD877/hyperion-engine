"""Verdict enum + deterministic classifier.

Pure functions only. No DB, no I/O, no LLM. The contract is:

    classify(score, owned, abandoned, dropped_evidence, cross_platform_match)
    -> (Verdict, Confidence)

Inputs are facts the service computes from `ScoredGame` + `OwnedGame` rows
+ `PlayerUnlock` cross-platform rows. Keeping classification pure means it's
deterministic, dirt-cheap to unit-test, and tunable via constants in one
file. Acceptance criterion: same inputs → same verdict, no hidden state.

Verdict rules (from PR spec):
- Owned + high score + not abandoned         -> PLAY_NEXT
- Not owned + high score                     -> BUY_OR_WISHLIST
- Not owned + medium score                   -> WAIT_FOR_SALE
- Dropped-curve evidence on a long game      -> LIKELY_BOUNCE
- Cross-platform unlock evidence exists      -> ALREADY_PLAYED_RISK

Confidence is HIGH/MEDIUM/LOW based on score band and which signals fired.
Defaults err toward WAIT_FOR_SALE/LOW when signals are thin — "wait" is the
safe degradation because it doesn't push a purchase and doesn't waste a
backlog slot.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

SourceMode = Literal["similar", "playstyle", "mood", "mixed"]

# Score thresholds. Tunable in one place. The recommender's
# `normalize_scores` rescales the top candidate to 1.0, so these are absolute
# bands on the post-normalization score.
SCORE_HIGH = 0.80
SCORE_MEDIUM = 0.55


class Verdict(StrEnum):
    PLAY_NEXT = "PLAY_NEXT"
    BUY_OR_WISHLIST = "BUY_OR_WISHLIST"
    WAIT_FOR_SALE = "WAIT_FOR_SALE"
    LIKELY_BOUNCE = "LIKELY_BOUNCE"
    ALREADY_PLAYED_RISK = "ALREADY_PLAYED_RISK"


class Confidence(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


def _confidence_from_score(score: float) -> Confidence:
    if score >= SCORE_HIGH:
        return Confidence.HIGH
    if score >= SCORE_MEDIUM:
        return Confidence.MEDIUM
    return Confidence.LOW


def classify(
    *,
    score: float,
    owned: bool,
    abandoned: bool,
    dropped_evidence: bool,
    cross_platform_match: bool,
) -> tuple[Verdict, Confidence]:
    """Map facts about a candidate to a verdict + confidence.

    Precedence (first match wins):
      1. ALREADY_PLAYED_RISK — overrides everything. If real cross-platform
         evidence exists (PSN/Xbox/GOG unlock on the same canonical game),
         the user should not be told to play/buy this. Always HIGH confidence
         since we have an authoritative match.
      2. LIKELY_BOUNCE (abandoned-owned) — owned + abandoned, regardless of
         score. The user already empirically bounced off this game (>2h
         playtime + 90+ days inactive). Showing it as Wishlist/Buy/Play-Next
         is a trust-killer: "you already tried this, why are you suggesting
         it again?" Always HIGH confidence — the empirical bounce evidence
         beats any score-based call.
      3. LIKELY_BOUNCE (dropped-curve) — dropped-curve evidence (long HLTB
         game + user's dominant_curve == "dropped"). Fires regardless of
         owned/unowned — "you'd bounce off this either way." Beats PLAY_NEXT
         on conflict: behavioural patterns are stronger signal than ownership.
      4. PLAY_NEXT — owned, not abandoned, score crosses the high band. The
         user already has it; we're saying "this one, next."
      5. BUY_OR_WISHLIST — unowned + high score.
      6. WAIT_FOR_SALE — unowned + medium score. Also the safe default for
         "score below medium but not classified elsewhere" — never pushes a
         purchase, never wastes a backlog slot.
    """
    if cross_platform_match:
        return Verdict.ALREADY_PLAYED_RISK, Confidence.HIGH

    if owned and abandoned:
        # Empirical bounce evidence — user already tried this and stopped.
        # Don't re-surface as Wishlist/Buy/Play-Next regardless of how well
        # the embedding matches. HIGH confidence because the signal is a
        # fact about the user, not a guess about the game.
        return Verdict.LIKELY_BOUNCE, Confidence.HIGH

    if dropped_evidence:
        # Behavioural-pattern warning beats ownership: an owned long game on
        # a dropped-curve player is "you'd bounce off this," not "play next."
        # Confidence is bounded by the score — a strong dropped signal on a
        # weakly-scored candidate is still a soft warn, not a hard block.
        return Verdict.LIKELY_BOUNCE, _confidence_from_score(score)

    if owned and not abandoned and score >= SCORE_HIGH:
        return Verdict.PLAY_NEXT, _confidence_from_score(score)

    if not owned and score >= SCORE_HIGH:
        return Verdict.BUY_OR_WISHLIST, Confidence.HIGH

    if not owned and score >= SCORE_MEDIUM:
        return Verdict.WAIT_FOR_SALE, Confidence.MEDIUM

    # Default: WAIT_FOR_SALE at LOW. Safe degradation — doesn't push a
    # purchase, doesn't burn a backlog slot, doesn't claim certainty.
    return Verdict.WAIT_FOR_SALE, Confidence.LOW
