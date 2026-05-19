"""Unit tests for the verdict classifier.

Pure-function module — no DB, no fixtures beyond a small helper. Each test
pins one specific rule from the spec so a regression triggers exactly one
failing test that names the broken rule.
"""

from __future__ import annotations

from hyperion.decision.verdicts import (
    SCORE_HIGH,
    SCORE_MEDIUM,
    Confidence,
    Verdict,
    classify,
)


def _classify(
    *,
    score: float = 0.5,
    owned: bool = False,
    abandoned: bool = False,
    dropped_evidence: bool = False,
    cross_platform_match: bool = False,
) -> tuple[Verdict, Confidence]:
    return classify(
        score=score,
        owned=owned,
        abandoned=abandoned,
        dropped_evidence=dropped_evidence,
        cross_platform_match=cross_platform_match,
    )


# ---------------------------------------------------------------------------
# ALREADY_PLAYED_RISK has highest precedence
# ---------------------------------------------------------------------------


def test_cross_platform_match_overrides_everything_else():
    """Even a high-score owned non-abandoned game becomes ALREADY_PLAYED_RISK
    when cross-platform evidence is present."""
    v, c = _classify(
        score=0.99,
        owned=True,
        abandoned=False,
        dropped_evidence=True,
        cross_platform_match=True,
    )
    assert v == Verdict.ALREADY_PLAYED_RISK
    assert c == Confidence.HIGH


def test_cross_platform_match_low_score_still_high_confidence():
    """The cross-platform signal IS the confidence — the score doesn't matter."""
    v, c = _classify(score=0.1, cross_platform_match=True)
    assert v == Verdict.ALREADY_PLAYED_RISK
    assert c == Confidence.HIGH


# ---------------------------------------------------------------------------
# PLAY_NEXT — owned + not abandoned + high score
# ---------------------------------------------------------------------------


def test_play_next_owned_high_score():
    v, c = _classify(score=0.92, owned=True, abandoned=False)
    assert v == Verdict.PLAY_NEXT
    assert c == Confidence.HIGH


def test_play_next_at_exact_high_threshold():
    """Boundary: score == SCORE_HIGH should classify as PLAY_NEXT."""
    v, c = _classify(score=SCORE_HIGH, owned=True, abandoned=False)
    assert v == Verdict.PLAY_NEXT
    assert c == Confidence.HIGH


def test_owned_abandoned_does_not_become_play_next():
    """Abandoned blocks PLAY_NEXT even with a strong score."""
    v, _ = _classify(score=0.95, owned=True, abandoned=True)
    assert v != Verdict.PLAY_NEXT


# ---------------------------------------------------------------------------
# LIKELY_BOUNCE (abandoned-owned) — Taste Model v2 fix
# ---------------------------------------------------------------------------


def test_abandoned_owned_high_score_classifies_as_likely_bounce():
    """The Beyond Earth bug: top-scored item is an owned game the user
    abandoned years ago. Was falling through to WAIT_FOR_SALE LOW. Should
    now be LIKELY_BOUNCE because the user already empirically bounced."""
    v, c = _classify(score=1.00, owned=True, abandoned=True)
    assert v == Verdict.LIKELY_BOUNCE
    assert c == Confidence.HIGH


def test_abandoned_owned_low_score_also_classifies_as_likely_bounce():
    """Empirical bounce evidence is independent of score — HIGH confidence
    regardless. A low-score abandoned game is still a "you bounced this"
    signal worth surfacing as a warning, not silently buried as LOW WAIT."""
    v, c = _classify(score=0.15, owned=True, abandoned=True)
    assert v == Verdict.LIKELY_BOUNCE
    assert c == Confidence.HIGH


def test_abandoned_owned_beats_dropped_curve():
    """Both signals point to LIKELY_BOUNCE; precedence test asserts the
    abandoned-owned rule fires first (it carries HIGH confidence; the
    dropped-curve rule scales confidence with score)."""
    v, c = _classify(
        score=0.50, owned=True, abandoned=True, dropped_evidence=True
    )
    assert v == Verdict.LIKELY_BOUNCE
    assert c == Confidence.HIGH  # abandoned wins → HIGH, not score-scaled MEDIUM


def test_cross_platform_still_beats_abandoned_owned():
    """ALREADY_PLAYED_RISK retains top precedence — cross-platform evidence
    is the most authoritative signal we can surface."""
    v, c = _classify(
        score=0.95, owned=True, abandoned=True, cross_platform_match=True
    )
    assert v == Verdict.ALREADY_PLAYED_RISK
    assert c == Confidence.HIGH


def test_owned_active_high_score_still_plays_next():
    """The new rule must NOT regress active owned high-score games — those
    are still the bread-and-butter PLAY_NEXT case."""
    v, c = _classify(score=0.92, owned=True, abandoned=False)
    assert v == Verdict.PLAY_NEXT
    assert c == Confidence.HIGH


def test_unowned_high_score_unchanged():
    """Unowned + high score is unaffected by the new abandoned rule."""
    v, c = _classify(score=0.92, owned=False, abandoned=False)
    assert v == Verdict.BUY_OR_WISHLIST
    assert c == Confidence.HIGH


def test_owned_below_high_score_does_not_become_play_next():
    """Owned but only medium score should NOT push PLAY_NEXT — owned medium
    is essentially 'you have it but the fit isn't strong enough to surface.'"""
    v, _ = _classify(score=SCORE_HIGH - 0.01, owned=True, abandoned=False)
    assert v != Verdict.PLAY_NEXT


# ---------------------------------------------------------------------------
# LIKELY_BOUNCE — dropped-evidence
# ---------------------------------------------------------------------------


def test_likely_bounce_when_dropped_evidence_fires():
    """Dropped curve + long-game evidence becomes LIKELY_BOUNCE regardless
    of owned/unowned status (you'd bounce either way)."""
    v, _ = _classify(score=0.85, owned=False, dropped_evidence=True)
    assert v == Verdict.LIKELY_BOUNCE


def test_likely_bounce_works_even_when_owned():
    """An owned high-score game flagged as dropped-evidence is bounce risk,
    NOT play-next — the user's behavioural pattern is the stronger signal."""
    v, _ = _classify(score=0.95, owned=True, abandoned=False, dropped_evidence=True)
    assert v == Verdict.LIKELY_BOUNCE


def test_likely_bounce_confidence_tracks_score():
    """Confidence scales with score even within the LIKELY_BOUNCE bucket."""
    _, high_c = _classify(score=0.85, dropped_evidence=True)
    _, med_c = _classify(score=0.60, dropped_evidence=True)
    _, low_c = _classify(score=0.20, dropped_evidence=True)
    assert high_c == Confidence.HIGH
    assert med_c == Confidence.MEDIUM
    assert low_c == Confidence.LOW


# ---------------------------------------------------------------------------
# BUY_OR_WISHLIST — unowned + high score
# ---------------------------------------------------------------------------


def test_buy_or_wishlist_unowned_high():
    v, c = _classify(score=0.91, owned=False)
    assert v == Verdict.BUY_OR_WISHLIST
    assert c == Confidence.HIGH


def test_buy_or_wishlist_at_exact_high_threshold():
    v, _ = _classify(score=SCORE_HIGH, owned=False)
    assert v == Verdict.BUY_OR_WISHLIST


# ---------------------------------------------------------------------------
# WAIT_FOR_SALE — unowned + medium score (and as safe default)
# ---------------------------------------------------------------------------


def test_wait_for_sale_unowned_medium():
    v, c = _classify(score=0.65, owned=False)
    assert v == Verdict.WAIT_FOR_SALE
    assert c == Confidence.MEDIUM


def test_wait_for_sale_at_exact_medium_threshold():
    v, _ = _classify(score=SCORE_MEDIUM, owned=False)
    assert v == Verdict.WAIT_FOR_SALE


def test_wait_for_sale_low_default():
    """Below SCORE_MEDIUM: still wait-for-sale at LOW confidence. Safe
    degradation — never pushes a purchase, never wastes a backlog slot."""
    v, c = _classify(score=0.20, owned=False)
    assert v == Verdict.WAIT_FOR_SALE
    assert c == Confidence.LOW


# ---------------------------------------------------------------------------
# Confidence
# ---------------------------------------------------------------------------


def test_confidence_boundaries():
    """Confidence bands map to the same SCORE_HIGH / SCORE_MEDIUM thresholds."""
    _, high = _classify(score=SCORE_HIGH, owned=True)
    _, med = _classify(score=SCORE_MEDIUM, owned=False)
    _, low = _classify(score=0.0, owned=False)
    assert high == Confidence.HIGH
    assert med == Confidence.MEDIUM
    assert low == Confidence.LOW
