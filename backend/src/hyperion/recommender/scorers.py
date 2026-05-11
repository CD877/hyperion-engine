"""SimilarScorer and PlaystyleScorer.

Both scorers are pure functions over in-memory data — no DB, no I/O.
Each returns a list of ScoredGame sorted descending by raw_score.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.explanation import (
    Explanation,
    NeighbourRef,
    ScoreAdjustment,
    TraitContribution,
)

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

# Legacy session-profile bucket → target-game-hours map. Used only when the
# player has no behavioural trait data (no achievement timestamps). Kept for
# cold-start compatibility. Real users hit the inferred-fit path instead.
_SESSION_TARGET_HOURS: dict[str, float] = {
    "short": 2.0,
    "medium": 10.0,
    "long": 30.0,
    "marathon": 60.0,
}

# Multiplier from per-session length to preferred-total-game-hours. A player
# whose typical session is 30 min and who plays steadily will finish a ~15 h
# game in ~30 sessions; heuristic but grounded in roughly a month of casual
# play. Used with median to produce a "typical game length" anchor, and with
# p90 to produce a "marathon game length" anchor the scorer can reward too.
_SESSIONS_TO_FINISH = 30

# Penalty applied to games whose HLTB main hours exceed this threshold when
# the player's dominant completion-curve is "dropped" — they tend to
# abandon games, so epic-length games are a trust-killer pick. 0.85 is mild
# (not a kill) because sometimes a dropped player really does want that next
# big commitment; the penalty just de-emphasises.
_DROPPED_CURVE_LONG_GAME_THRESHOLD = 60.0
_DROPPED_CURVE_FACTOR = 0.85

# Mood mode timing affinity — how strongly the user's weekday × hour
# distribution for the query's `now` timestamp influences the Mood score.
# Small weight so timing is a nudge, not a dominant signal; Mood is still
# fundamentally about recent taste and session fit.
_MOOD_TIMING_W = 0.3


@dataclass
class ScoredGame:
    game: CatalogGame
    raw_score: float
    reasons: list[str] = field(default_factory=list)
    # Structured trace of how raw_score was produced. None for cold-start
    # scorers that don't populate it (legacy code paths in tests). The
    # route layer omits the explanation key from the response when None
    # so the wire shape stays minimal for clients that don't want it.
    explanation: Explanation | None = None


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

            # Emit every top-3 candidate as a neighbour, not just the winner —
            # downstream consumers (LLM narration, debug UI) can see how close
            # the other anchors were. The "best" is identifiable by its higher
            # similarity score; no need for an explicit "is_best" flag.
            neighbours = [
                NeighbourRef(app_id=None, name=name, similarity=sim)
                for sim, name in sims
            ]
            explanation = Explanation(
                mode="similar",
                base_score=best_sim,
                final_score=best_sim,
                neighbours=neighbours,
            )

            results.append(
                ScoredGame(
                    game=game,
                    raw_score=best_sim,
                    reasons=[f"Similar to {best_name}"],
                    explanation=explanation,
                )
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
            trait_score, reasons, trait_contribs = self._trait_match(game, profile, tag_idf)
            base_score = taste_sim * _TASTE_BLEND + trait_score * _TRAIT_BLEND

            # Penalise off-genre candidates: when the game's distinctive tags
            # share nothing with the user's fingerprint, knock the score down
            # so "shooter for a strategy player" doesn't reach the top-10 just
            # because session/achievement traits fire near-1.0 for every game.
            alignment = _genre_alignment(game, profile, tag_idf)
            # Soft penalty when a "dropped"-archetype player is being shown a
            # 60+h epic — behavioural data says they tend to abandon, so don't
            # lead with games that only pay off at the end.
            dropped = _dropped_curve_penalty(game, profile)
            raw = base_score * alignment * dropped

            # Prepend the taste-cosine contribution to the structured trace
            # so the full base-score breakdown is captured.
            contributions = [
                TraitContribution(
                    name="taste_similarity",
                    fit=taste_sim,
                    weight=_TASTE_BLEND,
                    label="Embeddings overlap with your lifetime taste",
                ),
                *[
                    TraitContribution(
                        name=name,
                        fit=fit,
                        weight=weight * _TRAIT_BLEND,
                        label=label,
                        detail=detail,
                    )
                    for name, fit, weight, label, detail in trait_contribs
                ],
            ]
            adjustments = [
                ScoreAdjustment(
                    name="genre_alignment",
                    factor=alignment,
                    applied=alignment != 1.0,
                    reason=(
                        "Distinctive tags don't overlap with your fingerprint"
                        if alignment != 1.0
                        else "Genre signature overlaps with your fingerprint"
                    ),
                ),
                ScoreAdjustment(
                    name="dropped_curve",
                    factor=dropped,
                    applied=dropped != 1.0,
                    reason=(
                        "60+h game and your dominant curve is 'dropped'"
                        if dropped != 1.0
                        else "No long-game penalty applied"
                    ),
                ),
            ]
            explanation = Explanation(
                mode="playstyle",
                base_score=base_score,
                final_score=raw,
                contributions=contributions,
                adjustments=adjustments,
            )

            results.append(
                ScoredGame(game=game, raw_score=raw, reasons=reasons, explanation=explanation)
            )
        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results

    def _trait_match(
        self,
        game: CatalogGame,
        profile: PlayerProfile,
        tag_idf: dict[str, float] | None = None,
    ) -> tuple[float, list[str], list[tuple[str, float, float, str, dict | None]]]:
        """Compute per-trait fit, returning (total, reasons, structured_components).

        structured_components is `[(name, fit, weight, label, detail)]` — the
        caller wraps these into `TraitContribution` for the Explanation. We
        return raw tuples rather than dataclasses so this private method stays
        cheap (no imports leak into the unit-test fixtures).
        """
        # Working list keeps the legacy (fit, weight, label) shape that the
        # ranking + reason-selection logic below already depends on. We track
        # `name` and `detail` separately and zip back together at the end.
        components: list[tuple[float, float, str]] = []
        names: list[str] = []
        details: list[dict | None] = []

        # Session length fit — reads REAL median + p90 from clustered unlock
        # timestamps when available. Falls back to the legacy bucket for
        # cold-start players with no achievement data.
        session_fit, session_reason = _inferred_session_fit(game, profile)
        components.append((session_fit, _SESSION_W, session_reason))
        names.append("session_fit")
        details.append(
            {
                "median_hours": profile.inferred_median_session_hours,
                "p90_hours": profile.inferred_p90_session_hours,
                "game_hltb_hours": game.hltb_main_hours,
            }
        )

        # Achievement depth fit (completionist proxy via review ratio)
        total_reviews = game.positive + game.negative
        review_ratio = game.positive / total_reviews if total_reviews > 0 else 0.5
        achieve_fit = 1.0 - abs(review_ratio - profile.completionist)
        components.append(
            (achieve_fit, _ACHIEVE_W, "Achievement depth matches your completionist score")
        )
        names.append("achievement_fit")
        details.append({"review_ratio": review_ratio, "completionist": profile.completionist})

        # Difficulty fit
        difficulty_proxy = 1.0 - review_ratio
        difficulty_fit = 1.0 - abs(difficulty_proxy - profile.difficulty_seeker)
        components.append((difficulty_fit, _DIFFICULTY_W, "Difficulty curve fits how you play"))
        names.append("difficulty_fit")
        details.append(
            {
                "difficulty_proxy": difficulty_proxy,
                "difficulty_seeker": profile.difficulty_seeker,
            }
        )

        # Stickiness fit (has defined campaign length)
        has_hltb = 1.0 if game.hltb_main_hours is not None else 0.0
        stickiness_fit = 1.0 - abs(has_hltb - profile.stickiness)
        components.append((stickiness_fit, _STICKINESS_W, "Game length suits your play habits"))
        names.append("stickiness_fit")
        details.append({"has_hltb": bool(has_hltb), "stickiness": profile.stickiness})

        # Tag overlap with the user's genre fingerprint. Produces per-game reason
        # text so cards don't all cite the same two generic traits. When `tag_idf`
        # is present, generic tags (Singleplayer, Multiplayer) are down-weighted
        # so distinctive matches (Strategy, Roguelike) surface as the top reason.
        tag_fit, tag_reason, tag_named, top_tag = _tag_overlap(game, profile, tag_idf)
        components.append((tag_fit, _TAGS_W, tag_reason))
        names.append("tag_overlap")
        details.append({"matched_tag": top_tag} if top_tag else None)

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

        structured = [
            (name, fit, weight, label, detail)
            for name, (fit, weight, label), detail in zip(
                names, components, details, strict=True
            )
        ]

        return total, reasons, structured


def _tag_overlap(
    game: CatalogGame,
    profile: PlayerProfile,
    tag_idf: dict[str, float] | None = None,
) -> tuple[float, str, bool, str | None]:
    """Score how well a game's tags align with the user's top genres.

    Returns (fit 0-1, reason string, named-match flag, top_tag). The reason
    names the strongest shared tag, giving each card per-game reason variety
    instead of generic trait text. The named flag is True when a concrete tag
    was found — the caller uses it to force the tag reason into the surfaced
    reasons list. `top_tag` is the same tag in raw form for structured detail
    (None when no match).

    When `tag_idf` is provided, each tag's contribution is multiplied by its IDF
    weight so generic tags (Singleplayer/Multiplayer appear on ~every game) lose
    ranking power relative to distinctive tags. Pass `None` to keep uniform
    weights — the contract is unchanged aside from rarer-tag matches ranking up.
    """
    if not isinstance(game.tags, dict) or not game.tags or not profile.genre_fingerprint:
        return 0.0, "Tagged similarly to games you play", False, None

    # Normalize game tag votes to 0-1 (fraction of the top tag's vote count).
    max_votes = max(game.tags.values()) if game.tags else 1
    if max_votes <= 0:
        return 0.0, "Tagged similarly to games you play", False, None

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
        return 0.0, "Tagged differently from games you usually play", False, None

    contributions.sort(reverse=True)
    top_tag = contributions[0][1]
    # Clamp fit to [0, 1]. IDF weights can exceed 1, and multiple matches
    # accumulate — cap so the tag component stays comparable to the other fits.
    fit = min(total_fit, 1.0)
    reason = f"Matches your {top_tag} preference"
    return fit, reason, True, top_tag


def _inferred_session_fit(
    game: CatalogGame, profile: PlayerProfile
) -> tuple[float, str]:
    """Return (fit 0-1, reason) using the player's REAL session-length stats.

    Anchors:
      - typical_target = median_session_hours × 30  (games you'd finish steadily)
      - marathon_target = p90_session_hours × 30    (games that fit your deep binges)

    A candidate's HLTB main hours (or avg_playtime_forever fallback) is scored
    against BOTH anchors; the higher fit wins. That way a "steady 30-min player
    with occasional 3-hour binges" (binge_coefficient ≈ 1) gets credit for both
    short 15-h games AND long 90-h games.

    Falls back to the legacy session_profile bucket when no inferred data is
    available (cold-start players with zero achievement timestamps).
    """
    median_h = profile.inferred_median_session_hours
    p90_h = profile.inferred_p90_session_hours

    if median_h <= 0 or p90_h <= 0:
        desired = _SESSION_TARGET_HOURS.get(profile.session_profile, 10.0)
        game_hours = game.hltb_main_hours or (game.avg_playtime_forever / 60.0)
        ratio = min(game_hours, desired) / max(game_hours, desired, 0.01)
        return ratio, f"Matches your {profile.session_profile} session style"

    game_hours = game.hltb_main_hours or (game.avg_playtime_forever / 60.0)
    if game_hours <= 0:
        return 0.0, "Unknown game length"

    typical_target = median_h * _SESSIONS_TO_FINISH
    marathon_target = p90_h * _SESSIONS_TO_FINISH

    fit_typical = min(game_hours, typical_target) / max(game_hours, typical_target, 0.01)
    fit_marathon = min(game_hours, marathon_target) / max(
        game_hours, marathon_target, 0.01
    )

    # Binge-weighted blend: spiky players (binge_coef high) get credit for
    # marathon-anchor matches. Steady players (low binge_coef) lean on typical.
    binge = min(1.0, profile.binge_coefficient)
    fit = max(fit_typical, fit_marathon * binge + fit_typical * (1 - binge))

    # Reason text names the matched anchor so cards are self-explanatory.
    if fit_marathon > fit_typical and binge >= 0.7:
        reason = f"Fits your occasional {p90_h:.1f}h-binge rhythm"
    elif median_h < 1.0:
        reason = f"Fits your ~{int(median_h * 60)}-min session style"
    else:
        reason = f"Fits your ~{median_h:.1f}h session style"
    return fit, reason


def _dropped_curve_penalty(
    game: CatalogGame, profile: PlayerProfile
) -> float:
    """Soft penalty for long games when the player's dominant curve is 'dropped'.

    Returns 1.0 (no penalty) for everyone else or when the game is short.
    """
    if profile.dominant_curve_shape != "dropped":
        return 1.0
    if game.hltb_main_hours is None:
        return 1.0
    if game.hltb_main_hours < _DROPPED_CURVE_LONG_GAME_THRESHOLD:
        return 1.0
    return _DROPPED_CURVE_FACTOR


def _timing_affinity(
    profile: PlayerProfile, now: datetime | None = None
) -> float:
    """Return 0-1 affinity for the player's typical play-time vs. the query's `now`.

    Pulls the user's weekday × hour distributions and reads out the cell
    corresponding to `now`. Normalised against the player's peak cell so the
    value is relative — 1.0 means "this is your best play-window"; 0.0 means
    "you almost never play at this hour/day."

    Cheap guardrails: if distributions are empty (cold-start) or `now` is None,
    returns 1.0 (no effect). Scorers pass this through as a multiplicative
    factor so empty-signal users are never penalised.
    """
    if now is None:
        return 1.0
    wd = profile.weekday_distribution
    hd = profile.hour_distribution
    if not wd or not hd or sum(wd) == 0 or sum(hd) == 0:
        return 1.0

    # Simple rectangular product: p(weekday) × p(hour). Peak is max weekday × max hour.
    wd_v = wd[now.weekday()]
    hd_v = hd[now.hour]
    peak = max(wd) * max(hd)
    if peak <= 0:
        return 1.0
    raw = wd_v * hd_v / peak
    # Floor at 0.4 so "you never play at this hour" doesn't zero-out a good
    # pick entirely — timing is a nudge, not a gate. User can always override
    # by just playing at the query time.
    return max(0.4, min(1.0, raw))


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
        now: datetime | None = None,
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

        # Timing affinity is a scalar applied uniformly to every candidate
        # this request — it reflects "how much is this your usual game-time?".
        timing_factor = _timing_affinity(profile, now)

        results: list[ScoredGame] = []
        for game in candidates:
            if game.embedding is None or len(game.embedding) == 0:
                continue

            taste_sim = _cosine(game.embedding, anchor_emb)
            # Prefer inferred session-fit (real median/p90) when available.
            # Falls through to the legacy bucket for cold-start users.
            session_fit, session_reason = _inferred_session_fit(game, profile)

            base_score = taste_sim * _MOOD_TASTE_W + session_fit * _MOOD_SESSION_W
            dropped = _dropped_curve_penalty(game, profile)
            raw = base_score * timing_factor * dropped

            reasons = _mood_reasons(
                taste_sim=taste_sim,
                session_fit=session_fit,
                anchor_session=anchor_session,
                using_recent=using_recent,
                profile=profile,
                now=now,
            )

            contributions = [
                TraitContribution(
                    name="recent_taste_similarity" if using_recent else "lifetime_taste_similarity",
                    fit=taste_sim,
                    weight=_MOOD_TASTE_W,
                    label=(
                        "Matches what you've been playing lately"
                        if using_recent
                        else "Matches your overall taste"
                    ),
                    detail={"using_recent_centroid": using_recent},
                ),
                TraitContribution(
                    name="session_fit",
                    fit=session_fit,
                    weight=_MOOD_SESSION_W,
                    label=session_reason,
                    detail={"anchor_session": anchor_session},
                ),
            ]
            adjustments = [
                ScoreAdjustment(
                    name="timing_affinity",
                    factor=timing_factor,
                    applied=timing_factor != 1.0,
                    reason=(
                        "Below your peak weekday/hour"
                        if timing_factor < 1.0
                        else "At or near your peak play time"
                    ),
                ),
                ScoreAdjustment(
                    name="dropped_curve",
                    factor=dropped,
                    applied=dropped != 1.0,
                    reason=(
                        "60+h game and your dominant curve is 'dropped'"
                        if dropped != 1.0
                        else "No long-game penalty applied"
                    ),
                ),
            ]
            explanation = Explanation(
                mode="mood",
                base_score=base_score,
                final_score=raw,
                contributions=contributions,
                adjustments=adjustments,
            )

            results.append(
                ScoredGame(game=game, raw_score=raw, reasons=reasons, explanation=explanation)
            )

        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results


_WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _mood_reasons(
    taste_sim: float,
    session_fit: float,
    anchor_session: str,
    using_recent: bool,
    profile: PlayerProfile | None = None,
    now: datetime | None = None,
) -> list[str]:
    """Generate 1-2 human-readable reasons for a Mood pick.

    Primary reason cites the anchor signal (recent vs. lifetime). Secondary
    reason cites either the session-length fit or — when we have `now` AND
    the user's timing distributions look sharp — the play-time rhythm.
    """
    primary = (
        "Matches what you've been playing lately"
        if using_recent
        else "Matches your overall taste"
    )
    reasons = [primary]

    # Timing reason — only fires when we actually know the query time AND the
    # user has a strong peak on the matching weekday (e.g. Sunday dominance).
    if (
        now is not None
        and profile is not None
        and profile.weekday_distribution
        and sum(profile.weekday_distribution) > 0
    ):
        wd = profile.weekday_distribution
        current_wd = now.weekday()
        current_share = wd[current_wd]
        peak_share = max(wd)
        # "Peak day" = today's weekday is within 10% of the user's top day.
        if peak_share > 0 and current_share >= peak_share * 0.9:
            reasons.append(f"{_WEEKDAY_NAMES[current_wd]}s are one of your peak play days")
            return reasons

    if session_fit >= 0.7 and anchor_session:
        reasons.append(f"Fits your {anchor_session}-session rhythm")
    elif taste_sim < 0.3:
        # Low taste overlap — be honest about why it's still here
        reasons.append("A change of pace from your usual picks")
    return reasons
