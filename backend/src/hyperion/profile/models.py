from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PlayerProfile:
    steam_id: int
    computed_at: datetime

    # Embedding of the player's taste (weighted average of game embeddings)
    taste_embedding: list[float] = field(default_factory=list)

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
