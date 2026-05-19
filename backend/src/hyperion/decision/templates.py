"""Deterministic templating for decision-report cards.

Pure functions. No LLM, no randomness, no I/O. Given a `ScoredGame` +
`PlayerProfile` + (optional) cross-platform context, produce:

- `why_this_fits`  — single-line synthesis of the scorer's reasons
- `risk`           — single line OR None when there's no real risk signal
- `best_time_to_play` — "Sunday evenings (your peak)" or None when we lack
                        peak-day evidence
- `evidence_tags`  — the structured tags the scorer used (shared tag matches
                     + curve archetype + binge mode)

Templates are explicit because the value prop is "explain *exactly* why."
LLM narration is Stage B and reads off this same structured evidence. Keep
this module template-only so the Stage B LLM swap is one wiring change.
"""

from __future__ import annotations

from hyperion.decision.verdicts import SourceMode, Verdict
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.scorers import ScoredGame

# HLTB hours threshold above which a long-game risk warning fires for
# dropped-curve players. Matches the scorers._DROPPED_CURVE_LONG_GAME_THRESHOLD
# constant so the risk text + the score penalty agree.
LONG_GAME_HOURS = 60.0

_WEEKDAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def why_this_fits(scored: ScoredGame) -> str:
    """First line of evidence — joins the top scorer reasons.

    The scorers already produce ranked reasons; we take the first two and
    join with " · ". Returns a sensible default when reasons are empty
    (cold-start edge case)."""
    reasons = [r for r in scored.reasons if r]
    if not reasons:
        return "Matches your overall taste signal."
    if len(reasons) == 1:
        return reasons[0]
    return f"{reasons[0]} · {reasons[1]}"


def risk(scored: ScoredGame, profile: PlayerProfile, verdict: Verdict) -> str | None:
    """Single-line warning, or None when there's nothing honest to warn about.

    Risk text is *deterministic* — same inputs always produce the same
    string. The four checks (in order):
      1. Long game + dropped curve   → "may exceed your typical commitment"
      2. Genre alignment penalty fired (we infer it from scorer's reasons)
         → "genre is a leap from your usual picks"
      3. LIKELY_BOUNCE verdict       → fallback "behavioural signals suggest
                                         you'd put this down early"
      4. ALREADY_PLAYED_RISK verdict → "cross-platform evidence suggests
                                         you've already played this"
    """
    game = scored.game

    # 1. Long-game commitment risk for a "dropped" player.
    if (
        profile.dominant_curve_shape == "dropped"
        and game.hltb_main_hours is not None
        and game.hltb_main_hours >= LONG_GAME_HOURS
    ):
        return (
            f"At ~{int(game.hltb_main_hours)}h main, this may exceed your "
            "typical commitment — your dominant pattern is 'dropped' on long games."
        )

    # 2. Genre-alignment penalty leaves a fingerprint in the reasons.
    #    The PlaystyleScorer doesn't emit a dedicated reason for it, so we
    #    infer from the absence of any "Matches your X preference" line.
    has_genre_match = any("Matches your" in r and "preference" in r for r in scored.reasons)
    if not has_genre_match and profile.genre_fingerprint:
        return "Genre signature is a leap from your usual picks."

    # 3. + 4. Verdict-driven fallbacks for the buckets that always need a risk note.
    if verdict == Verdict.LIKELY_BOUNCE:
        return "Behavioural signals suggest you'd put this down early."

    if verdict == Verdict.ALREADY_PLAYED_RISK:
        return "Cross-platform unlock evidence suggests you've already played this."

    return None


def best_time_to_play(profile: PlayerProfile) -> str | None:
    """Render a "best time" hint from the user's weekday + hour peaks.

    Returns None when distributions are empty (cold-start). Otherwise produces
    one of three flavours:
      - "{Weekday} {part-of-day} (your peak)" when a single peak day dominates
      - "{Weekday} or {Weekday} {part-of-day}" when two days are co-peak
      - "{part-of-day}" alone if no day is dominant

    Part-of-day buckets the hour distribution into early-morning / morning /
    afternoon / evening / late-night so users don't see "23:00 UTC" raw.
    """
    wd = profile.weekday_distribution
    hd = profile.hour_distribution
    if not wd or not hd or sum(wd) == 0 or sum(hd) == 0:
        return None

    # Peak day(s) — within 10% of the max share = co-peak.
    peak_share = max(wd)
    if peak_share <= 0:
        return None
    peak_days = [i for i, w in enumerate(wd) if w >= peak_share * 0.9]

    # Peak hour bucket.
    peak_hour = hd.index(max(hd))
    part = _hour_bucket(peak_hour)

    if len(peak_days) == 1:
        return f"{_WEEKDAY_NAMES[peak_days[0]]} {part} (your peak)"
    if len(peak_days) == 2:
        return (
            f"{_WEEKDAY_NAMES[peak_days[0]]} or "
            f"{_WEEKDAY_NAMES[peak_days[1]]} {part}"
        )
    # 3+ days at peak — the day signal isn't really informative, lean on hour.
    return part.capitalize()


def evidence_tags(scored: ScoredGame, profile: PlayerProfile) -> list[str]:
    """Structured tags the scorer used.

    Mirrors what the LLM narrator would read in Stage B. Includes:
      - shared genre fingerprint tags present on the candidate (cap 3)
      - "binge-mode" if user's binge_coefficient >= 0.7
      - "{curve}-curve" if the user has a known dominant curve
    """
    out: list[str] = []
    if isinstance(scored.game.tags, dict) and profile.genre_fingerprint:
        shared = [t for t in profile.genre_fingerprint if t in scored.game.tags]
        out.extend(shared[:3])

    if profile.binge_coefficient >= 0.7:
        out.append("binge-mode")

    if profile.dominant_curve_shape and profile.dominant_curve_shape != "unknown":
        out.append(f"{profile.dominant_curve_shape}-curve")

    return out


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _hour_bucket(hour: int) -> str:
    """Map 0-23 UTC hour into a coarse part-of-day label.

    The user's hour distribution is duration-weighted UTC. We translate to
    plain English buckets — "23:00 UTC" → "late evenings". Bucket bounds
    are conservative: late-night absorbs the 21-02 window because that's
    where most adult-evening gaming clusters globally.
    """
    if 5 <= hour < 10:
        return "early mornings"
    if 10 <= hour < 13:
        return "late mornings"
    if 13 <= hour < 17:
        return "afternoons"
    if 17 <= hour < 21:
        return "evenings"
    # 21..23 + 0..4 — the late-night window
    return "late evenings"


def source_mode_label(mode: str) -> SourceMode:
    """Map an internal mode string to the per-item `source_mode` value.

    `mode` is one of "similar"|"playstyle"|"mood"; "mixed" is reserved for
    future when the service blends multiple modes. Unknown modes default
    to "mixed" rather than echoing untrusted input.
    """
    if mode == "similar":
        return "similar"
    if mode == "playstyle":
        return "playstyle"
    if mode == "mood":
        return "mood"
    return "mixed"


# Re-export the small public surface so the service can import from one place.
__all__ = [
    "LONG_GAME_HOURS",
    "best_time_to_play",
    "evidence_tags",
    "risk",
    "source_mode_label",
    "why_this_fits",
]
