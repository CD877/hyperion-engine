"""SimilarScorer and PlaystyleScorer.

Both scorers are pure functions over in-memory data — no DB, no I/O.
Each returns a list of ScoredGame sorted descending by raw_score.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile

# Playstyle trait weights (must sum to 1.0)
_SESSION_W = 0.25
_ACHIEVE_W = 0.20
_DIFFICULTY_W = 0.15
_STICKINESS_W = 0.10
_TAGS_W = 0.30

# Playstyle mode blend
_TASTE_BLEND = 0.20
_TRAIT_BLEND = 0.80

# Multiplicative penalty applied when a candidate's distinctive tags (top-3 by
# strength × IDF — its "genre signature") share zero overlap with the user's
# genre_fingerprint. Targets false positives like "recommend a shooter to a
# strategy player because the shooter has Multiplayer tagged." 0.7 is severe
# but not crushing — genuinely on-signal traits can still push picks through.
_GENRE_MISMATCH_FACTOR = 0.7
_SIGNATURE_TOP_N = 3
# Tags below this IDF are too ubiquitous (Singleplayer floors at ≈ 0.4) to
# count as "distinctive taste signal." Filtered out of the user's fingerprint
# before the overlap check.
_DISTINCTIVE_TAG_IDF_MIN = 0.6
# "Mode" tags describe HOW you play (solo vs co-op vs competitive), not WHAT
# you play. They have non-floor IDF in our catalog (Multiplayer ≈ 1.33) but
# they're not actually genre signal — a shooter and a strategy game can both
# be Multiplayer. Dropping them from the alignment check on both sides stops
# Multiplayer-tagged shooters from matching Multiplayer-tagged strategy fans.
_MODE_TAGS: frozenset[str] = frozenset(
    {
        "Singleplayer",
        "Multiplayer",
        "Co-op",
        "Online Co-Op",
        "Local Co-Op",
        "Local Multiplayer",
        "PvP",
        "PvE",
        "MMO",
        "Massively Multiplayer",
        "Cross-Platform Multiplayer",
        "Split Screen",
    }
)

# Mood mode blend weights (per spec §5 — Mode 3 — Mood).
# Raw score = cosine(game, recent_context_centroid) * _MOOD_TASTE_W
#           + session_length_match(game, recent_sessions) * _MOOD_SESSION_W
# normalize_scores() later rescales the top candidate to 1.0.
_MOOD_TASTE_W = 1.0
_MOOD_SESSION_W = 0.5

# Session-profile target hours, shared by Playstyle + Mood scorers.
_SESSION_TARGET_HOURS: dict[str, float] = {
    "short": 2.0,
    "medium": 10.0,
    "long": 30.0,
    "marathon": 60.0,
}


@dataclass
class ScoredGame:
    game: CatalogGame
    raw_score: float
    reasons: list[str] = field(default_factory=list)


def _cosine(a: list[float], b: list[float]) -> float:
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    denom = float(np.linalg.norm(va)) * float(np.linalg.norm(vb))
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


class SimilarScorer:
    """Ranks candidates by max cosine similarity to the user's top-3 played games."""

    def __init__(
        self,
        top3_embeddings: list[list[float]],
        top3_names: list[str] | None = None,
    ) -> None:
        self._top3 = top3_embeddings
        self._top3_names = top3_names or [
            f"your top game #{i + 1}" for i in range(len(top3_embeddings))
        ]

    def score(
        self,
        candidates: list[CatalogGame],
        taste_embedding: list[float],  # noqa: ARG002
    ) -> list[ScoredGame]:
        results: list[ScoredGame] = []
        for game in candidates:
            if game.embedding is None or len(game.embedding) == 0:
                continue
            sims = [
                (_cosine(game.embedding, emb), name)
                for emb, name in zip(self._top3, self._top3_names, strict=False)
            ]
            best_sim, best_name = max(sims, key=lambda x: x[0])
            results.append(
                ScoredGame(game=game, raw_score=best_sim, reasons=[f"Similar to {best_name}"])
            )
        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results


class PlaystyleScorer:
    """Ranks candidates by trait compatibility (80%) + taste similarity (20%).

    Optional `tag_idf` argument to `score()` down-weights generic tags like
    Singleplayer / Multiplayer inside the tag-overlap component. Without it the
    scorer falls back to uniform tag weights (legacy behaviour preserved for
    the unit tests that don't pipe IDF in).
    """

    def score(
        self,
        candidates: list[CatalogGame],
        taste_embedding: list[float],
        profile: PlayerProfile,
        tag_idf: dict[str, float] | None = None,
    ) -> list[ScoredGame]:
        results: list[ScoredGame] = []
        for game in candidates:
            if game.embedding is None or len(game.embedding) == 0:
                continue
            taste_sim = _cosine(game.embedding, taste_embedding)
            trait_score, reasons = self._trait_match(game, profile, tag_idf)
            raw = taste_sim * _TASTE_BLEND + trait_score * _TRAIT_BLEND
            # Penalise off-genre candidates: when the game's distinctive tags
            # share nothing with the user's fingerprint, knock the score down
            # so "shooter for a strategy player" doesn't reach the top-10 just
            # because session/achievement traits fire near-1.0 for every game.
            alignment = _genre_alignment(game, profile, tag_idf)
            raw *= alignment
            results.append(ScoredGame(game=game, raw_score=raw, reasons=reasons))
        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results

    def _trait_match(
        self,
        game: CatalogGame,
        profile: PlayerProfile,
        tag_idf: dict[str, float] | None = None,
    ) -> tuple[float, list[str]]:
        components: list[tuple[float, float, str]] = []

        # Session length fit
        desired = _SESSION_TARGET_HOURS.get(profile.session_profile, 10.0)
        game_hours = game.hltb_main_hours or (game.avg_playtime_forever / 60.0)
        ratio = min(game_hours, desired) / max(game_hours, desired, 0.01)
        components.append(
            (ratio, _SESSION_W, f"Matches your {profile.session_profile} session style")
        )

        # Achievement depth fit (completionist proxy via review ratio)
        total_reviews = game.positive + game.negative
        review_ratio = game.positive / total_reviews if total_reviews > 0 else 0.5
        achieve_fit = 1.0 - abs(review_ratio - profile.completionist)
        components.append(
            (achieve_fit, _ACHIEVE_W, "Achievement depth matches your completionist score")
        )

        # Difficulty fit
        difficulty_proxy = 1.0 - review_ratio
        difficulty_fit = 1.0 - abs(difficulty_proxy - profile.difficulty_seeker)
        components.append((difficulty_fit, _DIFFICULTY_W, "Difficulty curve fits how you play"))

        # Stickiness fit (has defined campaign length)
        has_hltb = 1.0 if game.hltb_main_hours is not None else 0.0
        stickiness_fit = 1.0 - abs(has_hltb - profile.stickiness)
        components.append((stickiness_fit, _STICKINESS_W, "Game length suits your play habits"))

        # Tag overlap with the user's genre fingerprint. Produces per-game reason
        # text so cards don't all cite the same two generic traits. When `tag_idf`
        # is present, generic tags (Singleplayer, Multiplayer) are down-weighted
        # so distinctive matches (Strategy, Roguelike) surface as the top reason.
        tag_fit, tag_reason, tag_named = _tag_overlap(game, profile, tag_idf)
        components.append((tag_fit, _TAGS_W, tag_reason))

        total = sum(score * weight for score, weight, _ in components)
        ranked = sorted(components, key=lambda c: c[0] * c[1], reverse=True)

        # Reason selection: when the tag component surfaced a concrete shared tag,
        # always surface it as reason #1 — even when its weighted contribution is
        # outranked by session/achievement fits that fire near-1.0 for most games.
        # The goal is per-card reason variety, not raw contribution ranking.
        if tag_named:
            other = next(r for f, w, r in ranked if r != tag_reason)
            reasons = [tag_reason, other]
        else:
            reasons = [r for _, _, r in ranked[:2]]

        return total, reasons


def _tag_overlap(
    game: CatalogGame,
    profile: PlayerProfile,
    tag_idf: dict[str, float] | None = None,
) -> tuple[float, str, bool]:
    """Score how well a game's tags align with the user's top genres.

    Returns (fit 0-1, reason string, named-match flag). The reason names the
    strongest shared tag, giving each card per-game reason variety instead of
    generic trait text. The named flag is True when a concrete tag was found —
    the caller uses it to force the tag reason into the surfaced reasons list.

    When `tag_idf` is provided, each tag's contribution is multiplied by its IDF
    weight so generic tags (Singleplayer/Multiplayer appear on ~every game) lose
    ranking power relative to distinctive tags. Pass `None` to keep uniform
    weights — the contract is unchanged aside from rarer-tag matches ranking up.
    """
    if not isinstance(game.tags, dict) or not game.tags or not profile.genre_fingerprint:
        return 0.0, "Tagged similarly to games you play", False

    # Normalize game tag votes to 0-1 (fraction of the top tag's vote count).
    max_votes = max(game.tags.values()) if game.tags else 1
    if max_votes <= 0:
        return 0.0, "Tagged similarly to games you play", False

    # For each tag the user cares about, score = profile_weight × game_tag_strength × idf.
    contributions: list[tuple[float, str]] = []
    total_fit = 0.0
    for tag, profile_weight in profile.genre_fingerprint.items():
        votes = game.tags.get(tag, 0)
        if votes <= 0:
            continue
        strength = votes / max_votes
        weight = tag_idf.get(tag, 1.0) if tag_idf else 1.0
        contrib = profile_weight * strength * weight
        total_fit += contrib
        contributions.append((contrib, tag))

    if not contributions:
        return 0.0, "Tagged differently from games you usually play", False

    contributions.sort(reverse=True)
    top_tag = contributions[0][1]
    # Clamp fit to [0, 1]. IDF weights can exceed 1, and multiple matches
    # accumulate — cap so the tag component stays comparable to the other fits.
    fit = min(total_fit, 1.0)
    reason = f"Matches your {top_tag} preference"
    return fit, reason, True


def _genre_alignment(
    game: CatalogGame,
    profile: PlayerProfile,
    tag_idf: dict[str, float] | None,
) -> float:
    """Return 1.0 when the candidate's distinctive tags overlap with the user's
    genre fingerprint, else `_GENRE_MISMATCH_FACTOR`.

    "Distinctive tags" = top-N of the game's tags ranked by strength × IDF.
    Generic tags (Multiplayer/Singleplayer with IDF near the floor) are
    naturally de-prioritised; niche tags (Fighting, FPS, Racing, Roguelike)
    surface. When none of those appear in the user's preferred genres the
    candidate gets penalised — it's a real mismatch even if other traits fit.

    No penalty when we lack signal to judge (no tags on either side, or no
    IDF map) — alignment defaults to 1.0 to avoid false-penalising the test
    suite's synthetic fixtures that don't pipe IDF through.
    """
    if not isinstance(game.tags, dict) or not game.tags or not profile.genre_fingerprint:
        return 1.0
    if tag_idf is None:
        return 1.0

    max_votes = max(game.tags.values()) if game.tags else 1
    if max_votes <= 0:
        return 1.0

    # Skip mode tags when ranking the game's signature — they're not genre signal.
    scored = [
        (votes / max_votes * tag_idf.get(tag, 1.0), tag)
        for tag, votes in game.tags.items()
        if tag not in _MODE_TAGS
    ]
    scored.sort(reverse=True)
    signature = {tag for _, tag in scored[:_SIGNATURE_TOP_N]}

    # Only count genuinely distinctive profile tags for overlap — excluding
    # Singleplayer/Multiplayer etc. that show up in nearly every fingerprint.
    distinctive_profile_tags = {
        tag
        for tag in profile.genre_fingerprint
        if tag not in _MODE_TAGS
        and tag_idf.get(tag, 1.0) >= _DISTINCTIVE_TAG_IDF_MIN
    }
    if not distinctive_profile_tags:
        # User has no distinctive preferences we can judge against — don't
        # penalise. Happens for users whose entire fingerprint is generic tags.
        return 1.0

    if signature & distinctive_profile_tags:
        return 1.0
    return _GENRE_MISMATCH_FACTOR


class MoodScorer:
    """Ranks candidates by "right now, this week" resonance (spec §5 — Mode 3).

    Anchor signals come from the player's last-2-week activity:
      - `recent_taste_embedding`: playtime_2weeks-weighted centroid of played games
      - `recent_session_profile`: session-length bucket from recent playtime

    When the user has no recent activity the scorer falls back to the lifetime
    `taste_embedding` + `session_profile`, so the endpoint still returns picks
    for dormant users — they just lean on lifetime taste instead of "recent."

    Score formula (normalize_scores re-scales top candidate to 1.0 downstream):
        raw = cosine(game.embedding, anchor_emb) * _MOOD_TASTE_W
            + session_length_match(game, anchor_session) * _MOOD_SESSION_W
    """

    def score(
        self,
        candidates: list[CatalogGame],
        profile: PlayerProfile,
    ) -> list[ScoredGame]:
        using_recent = bool(profile.recent_taste_embedding)
        anchor_emb = (
            profile.recent_taste_embedding
            if using_recent
            else profile.taste_embedding
        )
        anchor_session = profile.recent_session_profile or profile.session_profile

        if not anchor_emb:
            # No taste signal at all — nothing to score against.
            return []

        results: list[ScoredGame] = []
        for game in candidates:
            if game.embedding is None or len(game.embedding) == 0:
                continue

            taste_sim = _cosine(game.embedding, anchor_emb)
            session_fit = _session_length_match(game, anchor_session)

            raw = taste_sim * _MOOD_TASTE_W + session_fit * _MOOD_SESSION_W
            reasons = _mood_reasons(
                taste_sim=taste_sim,
                session_fit=session_fit,
                anchor_session=anchor_session,
                using_recent=using_recent,
            )
            results.append(ScoredGame(game=game, raw_score=raw, reasons=reasons))

        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results


def _session_length_match(game: CatalogGame, session_profile: str) -> float:
    """Return a 0-1 fit score between the game's expected length and the session bucket.

    Uses HLTB main_hours when available, otherwise avg_playtime_forever.
    """
    desired = _SESSION_TARGET_HOURS.get(session_profile, 10.0)
    game_hours = game.hltb_main_hours or (game.avg_playtime_forever / 60.0)
    if game_hours <= 0:
        return 0.0
    return min(game_hours, desired) / max(game_hours, desired, 0.01)


def _mood_reasons(
    taste_sim: float,
    session_fit: float,
    anchor_session: str,
    using_recent: bool,
) -> list[str]:
    """Generate 1-2 human-readable reasons for a Mood pick.

    Primary reason cites the anchor signal (recent vs. lifetime). Secondary
    reason cites the session-length fit when it's meaningfully strong.
    """
    primary = (
        "Matches what you've been playing lately"
        if using_recent
        else "Matches your overall taste"
    )
    reasons = [primary]
    if session_fit >= 0.7 and anchor_session:
        reasons.append(f"Fits your {anchor_session}-session rhythm")
    elif taste_sim < 0.3:
        # Low taste overlap — be honest about why it's still here
        reasons.append("A change of pace from your usual picks")
    return reasons
