"""Pure trait computation functions. No I/O, no DB, safe to unit-test."""

from __future__ import annotations

from collections.abc import Mapping


def known_ratio(numerator: int, denominator: int) -> float | None:
    """A bounded observed ratio; absent denominator remains unknown."""
    return min(1.0, max(0.0, numerator / denominator)) if denominator > 0 else None


def compute_completionist(achieved: int, total: int) -> float | None:
    """Legacy name for known imported achievement ratio, never a player trait."""
    return known_ratio(achieved, total)


def compute_stickiness(
    games_with_playtime: int, total_owned: int, threshold_minutes: int = 30
) -> float | None:
    """Legacy name for observed library engagement breadth, never retention."""
    return known_ratio(games_with_playtime, total_owned)


def compute_recency_drift(
    playtime_2weeks_minutes: int, playtime_forever_minutes: int
) -> float | None:
    """Legacy name for observed recent activity share, never taste drift."""
    return known_ratio(playtime_2weeks_minutes, playtime_forever_minutes)


def compute_difficulty_seeker(avg_global_unlock_pct: float) -> None:
    """Global achievement rarity cannot establish difficulty preference."""
    return None


def compute_genre_fingerprint(
    tag_playtimes: Mapping[str, float],
    top_n: int = 15,
    tag_idf: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """
    Given {tag: observed_support_weight}, return top_n tags normalised to sum=1.
    Returns {} when no data.

    When `tag_idf` is provided, tags are *ranked* for top-n selection by
    `playtime × idf` instead of raw playtime. This kicks ubiquitous tags
    (Singleplayer IDF ~0.4, Multiplayer ~1.3) out of the fingerprint and
    promotes genuinely distinctive tags (Strategy, Fighting, Anime) into
    the slots those generics were hogging.

    Fingerprint *weights* are still normalised supplied weights — IDF is used
    only for selection, not for re-weighting. This avoids double-applying
    IDF downstream: the Playstyle scorer multiplies each tag's contribution
    by IDF at scoring time, so if weights also had IDF baked in, rare tags
    would get squared IDF impact. Keeping weights as supplied-weight share
    preserves the scorer contract.

    Missing IDF entries default to 1.0 — treat unknown tags as "neither
    distinctive nor generic". When `tag_idf` is None the legacy path runs
    (rank by supplied support), keeping backwards compatibility for tests and
    any caller without a catalog.
    """
    if not tag_playtimes:
        return {}

    if tag_idf is None:
        sorted_tags = sorted(tag_playtimes.items(), key=lambda kv: (-kv[1], kv[0]))[:top_n]
    else:
        sorted_tags = sorted(
            tag_playtimes.items(),
            key=lambda kv: (-kv[1] * tag_idf.get(kv[0], 1.0), kv[0]),
        )[:top_n]

    total = sum(v for _, v in sorted_tags)
    if total == 0:
        return {}
    return {tag: round(v / total, 4) for tag, v in sorted_tags}


def compute_session_profile(avg_session_hours: float | None) -> str:
    """Playtime/unlock aggregates never establish a measured session style."""
    return "unknown"


def compute_avg_session_hours(playtime_forever_minutes: int, num_sessions_estimate: int) -> None:
    """Invented session counts cannot establish a measured session duration."""
    return None
