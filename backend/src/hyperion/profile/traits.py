"""Pure trait computation functions. No I/O, no DB, safe to unit-test."""

from __future__ import annotations


def compute_completionist(
    achieved: int,
    total: int,
) -> float:
    """Ratio of unlocked / total achievements. 0 when no achievements available."""
    if total == 0:
        return 0.0
    return min(1.0, achieved / total)


def compute_stickiness(
    games_with_playtime: int,
    total_owned: int,
    threshold_minutes: int = 30,
) -> float:
    """Fraction of owned games with playtime > threshold. 0 when no games owned."""
    if total_owned == 0:
        return 0.0
    return min(1.0, games_with_playtime / total_owned)


def compute_recency_drift(
    playtime_2weeks_minutes: int,
    playtime_forever_minutes: int,
) -> float:
    """Fraction of all-time playtime that occurred in the last 2 weeks."""
    if playtime_forever_minutes == 0:
        return 0.0
    return min(1.0, playtime_2weeks_minutes / playtime_forever_minutes)


def compute_difficulty_seeker(avg_global_unlock_pct: float) -> float:
    """Invert global unlock rate: low pct = player prefers hard achievements."""
    return max(0.0, min(1.0, 1.0 - avg_global_unlock_pct / 100.0))


def compute_genre_fingerprint(
    tag_playtimes: dict[str, int],
    top_n: int = 15,
) -> dict[str, float]:
    """
    Given {tag: total_playtime_minutes}, return top_n tags normalised to sum=1.
    Returns {} when no data.

    Why top-15 by default: generic tags (Singleplayer, Multiplayer) appear on
    nearly every game and crowd out distinctive genre tags. For a user with
    broad taste — e.g. heavy on Civ AND fighting games — niche tags like
    Fighting, 2D Fighter, 4X, Turn-Based land around rank 9-14 and need the
    wider top_n to be visible. Downstream scorers apply IDF weighting so
    generic tags already lose ranking power; capping too tight just hides
    real signal without helping.
    """
    if not tag_playtimes:
        return {}
    sorted_tags = sorted(tag_playtimes.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    total = sum(v for _, v in sorted_tags)
    if total == 0:
        return {}
    return {tag: round(v / total, 4) for tag, v in sorted_tags}


def compute_session_profile(avg_session_hours: float) -> str:
    """Classify session length into a discrete label."""
    if avg_session_hours < 0.5:
        return "short"
    if avg_session_hours < 2.0:
        return "medium"
    if avg_session_hours < 5.0:
        return "long"
    return "marathon"


def compute_avg_session_hours(
    playtime_forever_minutes: int,
    num_sessions_estimate: int,
) -> float:
    """Average hours per estimated session. 0 when no sessions."""
    if num_sessions_estimate == 0:
        return 0.0
    return (playtime_forever_minutes / 60.0) / num_sessions_estimate
