from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PlayerProfile:
    steam_id: int
    computed_at: datetime

    # Embedding of the player's taste (weighted average of game embeddings)
    taste_embedding: list[float] = field(default_factory=list)

    # --- Headline library stats (for UI; not used by scorers) ---
    # Cheap to compute in the builder (already iterates owned_games), surfacing
    # them on the profile avoids a second DB roundtrip from the /profile route.
    games_owned: int = 0
    total_playtime_minutes: int = 0

    # --- Scalar traits (all 0.0–1.0 unless noted) ---

    # Ratio of achieved / total achievements across played games (0–1)
    completionist: float = 0.0

    # Weighted avg playtime per session proxy: playtime_forever / num_sessions_estimate
    # Stored as hours; not clamped
    avg_session_hours: float = 0.0

    # Fraction of owned games with >30 min playtime (engagement breadth)
    stickiness: float = 0.0

    # Fraction of playtime in the last 2 weeks vs total (recency weight)
    recency_drift: float = 0.0

    # Preference for hard/rare achievements: avg global unlock % of achieved achievements
    # Low value = prefers hard achievements; stored inverted: 1 - avg_pct (0–1)
    difficulty_seeker: float = 0.0

    # Top-3 genre fingerprint: {tag: weight} e.g. {"RPG": 0.4, "Action": 0.3, ...}
    genre_fingerprint: dict[str, float] = field(default_factory=dict)

    # Session profile: "short" | "medium" | "long" | "marathon"
    session_profile: str = "medium"

    # --- Recent-context signals (drive Mood mode) ---
    # Embedding of games played in the last 2 weeks, playtime_2weeks-weighted.
    # Empty when the user has no recent activity — Mood falls back to taste_embedding.
    recent_taste_embedding: list[float] = field(default_factory=list)

    # Session profile computed from recent 2-week activity alone. Empty string when
    # no recent activity; Mood falls back to lifetime session_profile in that case.
    recent_session_profile: str = ""

    # --- Behavioural traits from achievement-unlock clustering ---
    # See profile.session_analysis. All defaults are zero so a player with no
    # achievement data keeps the existing shallow traits without errors.
    # Session length estimates derived from REAL clustered unlocks (not the
    # lifetime 45-min heuristic in avg_session_hours).
    inferred_total_sessions: int = 0
    inferred_median_session_hours: float = 0.0
    inferred_p90_session_hours: float = 0.0
    # std(session_lengths) / mean. ≥1 ≈ bingeable/spiky, <0.5 ≈ steady.
    binge_coefficient: float = 0.0
    # Achievements unlocked per hour of inferred play.
    achievement_velocity: float = 0.0
    # Normalised 7-element weekday distribution (Mon..Sun) and 24-element
    # hour-of-day distribution (UTC). Sum to 1.0 when there's any activity.
    weekday_distribution: list[float] = field(default_factory=lambda: [0.0] * 7)
    hour_distribution: list[float] = field(default_factory=lambda: [0.0] * 24)
    # Per-player completion-curve archetype aggregated across games.
    # "rushed" | "steady" | "back-loaded" | "dropped" | "unknown"
    dominant_curve_shape: str = "unknown"
