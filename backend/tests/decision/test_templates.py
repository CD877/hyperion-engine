"""Unit tests for template helpers.

Pure functions — no DB, no I/O. The harder tests pin specific deterministic
strings so a tweak to the templates leaves an obvious diff to review.
"""

from __future__ import annotations

from datetime import UTC, datetime

from hyperion.decision.templates import (
    LONG_GAME_HOURS,
    best_time_to_play,
    evidence_tags,
    risk,
    source_mode_label,
    why_this_fits,
)
from hyperion.decision.verdicts import Verdict
from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.scorers import ScoredGame

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_game(
    app_id: int = 100,
    name: str = "Test Game",
    hltb_main_hours: float | None = 20.0,
    tags: dict[str, int] | None = None,
) -> CatalogGame:
    g = CatalogGame()
    g.app_id = app_id
    g.name = name
    g.cover_url = ""
    g.tags = tags if tags is not None else {}
    g.positive = 100
    g.negative = 10
    g.owners_min = 0
    g.avg_playtime_forever = 0
    g.hltb_main_hours = hltb_main_hours
    g.hltb_extra_hours = None
    g.hltb_completionist_hours = None
    g.embedding = None
    g.igdb_game_id = None
    g.igdb_external_game_id = None
    return g


def _make_profile(
    *,
    weekday_distribution: list[float] | None = None,
    hour_distribution: list[float] | None = None,
    dominant_curve_shape: str = "steady",
    binge_coefficient: float = 0.0,
    genre_fingerprint: dict[str, float] | None = None,
) -> PlayerProfile:
    return PlayerProfile(
        steam_id=1,
        computed_at=datetime.now(UTC),
        taste_embedding=[0.1] * 4,
        weekday_distribution=weekday_distribution or [0.0] * 7,
        hour_distribution=hour_distribution or [0.0] * 24,
        dominant_curve_shape=dominant_curve_shape,
        binge_coefficient=binge_coefficient,
        genre_fingerprint=genre_fingerprint or {},
    )


# ---------------------------------------------------------------------------
# why_this_fits
# ---------------------------------------------------------------------------


def test_why_this_fits_joins_top_two_reasons():
    scored = ScoredGame(
        game=_make_game(),
        raw_score=0.8,
        reasons=["Matches your Fighting preference", "Fits your ~30-min session style"],
    )
    out = why_this_fits(scored)
    assert "Fighting preference" in out
    assert "30-min session" in out
    assert " · " in out  # join glyph between the two reasons


def test_why_this_fits_handles_single_reason():
    scored = ScoredGame(game=_make_game(), raw_score=0.5, reasons=["Only reason"])
    assert why_this_fits(scored) == "Only reason"


def test_why_this_fits_falls_back_when_empty():
    scored = ScoredGame(game=_make_game(), raw_score=0.5, reasons=[])
    out = why_this_fits(scored)
    assert "taste" in out.lower()


# ---------------------------------------------------------------------------
# risk
# ---------------------------------------------------------------------------


def test_risk_fires_for_long_game_dropped_curve():
    scored = ScoredGame(
        game=_make_game(hltb_main_hours=LONG_GAME_HOURS + 10),
        raw_score=0.7,
        reasons=["Matches your Strategy preference"],
    )
    profile = _make_profile(
        dominant_curve_shape="dropped",
        genre_fingerprint={"Strategy": 0.4},
    )
    out = risk(scored, profile, Verdict.BUY_OR_WISHLIST)
    assert out is not None
    assert "exceed" in out.lower() or "commitment" in out.lower()
    assert "dropped" in out


def test_risk_silent_for_short_game_even_when_dropped():
    scored = ScoredGame(
        game=_make_game(hltb_main_hours=10),
        raw_score=0.7,
        reasons=["Matches your Strategy preference"],
    )
    profile = _make_profile(
        dominant_curve_shape="dropped",
        genre_fingerprint={"Strategy": 0.4},
    )
    assert risk(scored, profile, Verdict.BUY_OR_WISHLIST) is None


def test_risk_silent_when_curve_unknown():
    """No false-positives when we lack curve data."""
    scored = ScoredGame(
        game=_make_game(hltb_main_hours=80),
        raw_score=0.7,
        reasons=["Matches your Strategy preference"],
    )
    profile = _make_profile(
        dominant_curve_shape="unknown",
        genre_fingerprint={"Strategy": 0.4},
    )
    assert risk(scored, profile, Verdict.BUY_OR_WISHLIST) is None


def test_risk_flags_genre_leap_when_no_named_match():
    """A reasons list with NO 'Matches your X preference' line + a non-empty
    fingerprint = the genre alignment penalty fired -> flag the leap."""
    scored = ScoredGame(
        game=_make_game(),
        raw_score=0.7,
        reasons=["Fits your ~30-min session style", "Achievement depth matches"],
    )
    profile = _make_profile(genre_fingerprint={"Strategy": 0.4})
    out = risk(scored, profile, Verdict.BUY_OR_WISHLIST)
    assert out is not None
    assert "leap" in out.lower() or "different" in out.lower() or "signature" in out.lower()


def test_risk_silent_for_cold_start_empty_fingerprint():
    """No fingerprint -> we can't claim a genre leap."""
    scored = ScoredGame(
        game=_make_game(),
        raw_score=0.7,
        reasons=["Fits your ~30-min session style"],
    )
    profile = _make_profile(genre_fingerprint={})  # cold-start
    assert risk(scored, profile, Verdict.BUY_OR_WISHLIST) is None


def test_risk_fallback_for_likely_bounce_verdict():
    scored = ScoredGame(
        game=_make_game(hltb_main_hours=10),
        reasons=["Matches your Action preference"],
        raw_score=0.6,
    )
    profile = _make_profile(genre_fingerprint={"Action": 0.4})
    out = risk(scored, profile, Verdict.LIKELY_BOUNCE)
    assert out is not None
    assert "bounce" in out.lower() or "down" in out.lower()


def test_risk_fallback_for_already_played_verdict():
    scored = ScoredGame(
        game=_make_game(hltb_main_hours=10),
        reasons=["Matches your Action preference"],
        raw_score=0.6,
    )
    profile = _make_profile(genre_fingerprint={"Action": 0.4})
    out = risk(scored, profile, Verdict.ALREADY_PLAYED_RISK)
    assert out is not None
    assert "cross-platform" in out.lower() or "elsewhere" in out.lower() or "already" in out.lower()


# ---------------------------------------------------------------------------
# best_time_to_play
# ---------------------------------------------------------------------------


def test_best_time_to_play_returns_none_for_cold_start():
    profile = _make_profile()  # zero distributions
    assert best_time_to_play(profile) is None


def test_best_time_to_play_picks_peak_day_and_hour_bucket():
    """Sunday (index 6) is the peak day + evening hours peak -> sunday evening."""
    wd = [0.05] * 7
    wd[6] = 0.50  # Sunday dominant
    hd = [0.0] * 24
    hd[20] = 0.6  # 20:00 = evening bucket (17-21)
    profile = _make_profile(weekday_distribution=wd, hour_distribution=hd)
    out = best_time_to_play(profile)
    assert out is not None
    assert "Sunday" in out
    assert "evenings" in out


def test_best_time_to_play_co_peak_days():
    """Two near-equal peak days -> render 'Saturday or Sunday'."""
    wd = [0.05] * 7
    wd[5] = 0.40  # Saturday
    wd[6] = 0.40  # Sunday
    hd = [0.0] * 24
    hd[22] = 0.5  # 22:00 = late evening (21-23 + 0-4)
    profile = _make_profile(weekday_distribution=wd, hour_distribution=hd)
    out = best_time_to_play(profile)
    assert out is not None
    assert "Saturday" in out
    assert "Sunday" in out


# ---------------------------------------------------------------------------
# evidence_tags
# ---------------------------------------------------------------------------


def test_evidence_tags_emits_shared_genre_tags():
    scored = ScoredGame(
        game=_make_game(tags={"Strategy": 100, "Turn-Based": 50, "Random Other": 20}),
        raw_score=0.5,
        reasons=[],
    )
    profile = _make_profile(
        genre_fingerprint={"Strategy": 0.4, "Turn-Based": 0.3, "Adventure": 0.1},
    )
    out = evidence_tags(scored, profile)
    assert "Strategy" in out
    assert "Turn-Based" in out
    assert "Random Other" not in out  # not in fingerprint
    assert "Adventure" not in out  # not on the game


def test_evidence_tags_caps_shared_tags_at_three():
    scored = ScoredGame(
        game=_make_game(tags={f"Tag{i}": 100 for i in range(5)}),
        raw_score=0.5,
        reasons=[],
    )
    profile = _make_profile(
        genre_fingerprint={f"Tag{i}": 0.1 for i in range(5)},
    )
    out = evidence_tags(scored, profile)
    shared = [t for t in out if t.startswith("Tag")]
    assert len(shared) == 3


def test_evidence_tags_includes_binge_mode_when_coefficient_high():
    scored = ScoredGame(game=_make_game(), raw_score=0.5, reasons=[])
    profile = _make_profile(binge_coefficient=0.95)
    assert "binge-mode" in evidence_tags(scored, profile)


def test_evidence_tags_skips_binge_mode_when_coefficient_low():
    scored = ScoredGame(game=_make_game(), raw_score=0.5, reasons=[])
    profile = _make_profile(binge_coefficient=0.5)
    assert "binge-mode" not in evidence_tags(scored, profile)


def test_evidence_tags_includes_curve_when_known():
    scored = ScoredGame(game=_make_game(), raw_score=0.5, reasons=[])
    profile = _make_profile(dominant_curve_shape="steady")
    assert "steady-curve" in evidence_tags(scored, profile)


def test_evidence_tags_skips_curve_when_unknown():
    scored = ScoredGame(game=_make_game(), raw_score=0.5, reasons=[])
    profile = _make_profile(dominant_curve_shape="unknown")
    assert not any("curve" in t for t in evidence_tags(scored, profile))


# ---------------------------------------------------------------------------
# source_mode_label
# ---------------------------------------------------------------------------


def test_source_mode_label_pass_through():
    assert source_mode_label("similar") == "similar"
    assert source_mode_label("playstyle") == "playstyle"
    assert source_mode_label("mood") == "mood"


def test_source_mode_label_defaults_unknown_to_mixed():
    assert source_mode_label("anything-else") == "mixed"
    assert source_mode_label("") == "mixed"
