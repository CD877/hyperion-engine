"""Orchestrate profile computation from DB data."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.profile.embedding import compute_taste_embedding
from hyperion.profile.models import PlayerProfile
from hyperion.profile.session_analysis import compute_behavioural_traits
from hyperion.profile.traits import (
    compute_avg_session_hours,
    compute_completionist,
    compute_difficulty_seeker,
    compute_genre_fingerprint,
    compute_recency_drift,
    compute_session_profile,
    compute_stickiness,
)
from hyperion.recommender.tag_idf import get_tag_idf

log = logging.getLogger(__name__)

# Heuristic: assume an average session is ~45 minutes; derive session count from playtime
_AVG_SESSION_MINUTES = 45


async def build_profile(session: AsyncSession, steam_id: int) -> PlayerProfile:
    now = datetime.now(UTC)

    # --- owned games ---
    games_result = await session.execute(
        select(OwnedGame).where(OwnedGame.steam_id == steam_id)
    )
    games = list(games_result.scalars())

    total_owned = len(games)
    games_with_playtime = sum(1 for g in games if g.playtime_forever > 30)
    total_playtime_minutes = sum(g.playtime_forever for g in games)
    total_2weeks_minutes = sum(g.playtime_2weeks or 0 for g in games)
    num_sessions_estimate = max(1, total_playtime_minutes // _AVG_SESSION_MINUTES)
    game_app_ids = {g.app_id for g in games}
    playtime_by_app = {g.app_id: g.playtime_forever for g in games}

    # --- unlocks (Steam achievements) ---
    # Filtered to source='steam' for now. When PSN / Xbox / GOG ingestion lands
    # (workstream steps 3-5), aggregate traits below — weekday + hour
    # distributions, session count, binge coefficient — should consume all
    # sources via `compute_behavioural_traits`, while Steam-only paths
    # (difficulty_seeker via game_achievement_pcts, per-game completion
    # curves keyed by Steam app_id) stay scoped to source='steam'.
    ach_result = await session.execute(
        select(PlayerUnlock).where(
            PlayerUnlock.steam_id == steam_id,
            PlayerUnlock.source == "steam",
        )
    )
    achievements = list(ach_result.scalars())
    total_achievements = len(achievements)
    achieved_count = sum(1 for a in achievements if a.achieved)

    # Timestamped unlocks drive behavioural-trait inference (session clustering,
    # completion-curve classification, etc.). Skip rows where achieved=True but
    # unlock_time is null — Steam doesn't stamp achievements unlocked before
    # April 2009, so some legacy rows are timestamp-less.
    unlock_events: list[tuple[int, datetime]] = [
        (int(a.source_game_key), a.unlock_time)
        for a in achievements
        if a.achieved and a.unlock_time is not None
    ]
    last_played_by_app: dict[int, datetime] = {
        g.app_id: g.rtime_last_played
        for g in games
        if g.rtime_last_played is not None
    }
    behavioural = compute_behavioural_traits(unlock_events, last_played_by_app)

    # --- difficulty: avg global pct of achievements the player has unlocked ---
    difficulty_seeker = 0.0
    if achieved_count > 0:
        achieved_names = {
            (int(a.source_game_key), a.api_name) for a in achievements if a.achieved
        }
        pct_result = await session.execute(
            select(GameAchievementPct.percent).where(
                func.row(GameAchievementPct.app_id, GameAchievementPct.api_name).in_(
                    [(app_id, api_name) for app_id, api_name in achieved_names]
                )
            )
        )
        pcts = [row[0] for row in pct_result]
        if pcts:
            avg_pct = sum(pcts) / len(pcts)
            difficulty_seeker = compute_difficulty_seeker(avg_pct)

    # --- catalog embeddings + genre fingerprint ---
    catalog_result = await session.execute(
        select(CatalogGame).where(CatalogGame.app_id.in_(game_app_ids))
    )
    catalog_games = list(catalog_result.scalars())

    game_embeddings: list[tuple[list[float], int]] = []
    tag_playtimes: dict[str, int] = {}

    # Cap to top-10 most-played games so the taste embedding isn't diluted
    # by a large library of unplayed purchases.
    _TOP_N_FOR_EMBEDDING = 10
    for cg in sorted(
        catalog_games,
        key=lambda g: playtime_by_app.get(g.app_id, 0),
        reverse=True,
    )[:_TOP_N_FOR_EMBEDDING]:
        pt = playtime_by_app.get(cg.app_id, 0)
        if cg.embedding is not None and len(cg.embedding) > 0:
            game_embeddings.append((list(cg.embedding), pt))
        if isinstance(cg.tags, dict):
            for tag in cg.tags:
                tag_playtimes[tag] = tag_playtimes.get(tag, 0) + pt

    taste_embedding = compute_taste_embedding(game_embeddings)
    avg_session_hours = compute_avg_session_hours(total_playtime_minutes, num_sessions_estimate)

    # IDF map is used to select distinctive tags for the fingerprint. Cached
    # per-process after first call; cheap on subsequent profile rebuilds.
    tag_idf = await get_tag_idf(session)

    # --- recent context for Mood mode ---
    # "Right now, this week" signal per spec §5. Uses playtime_2weeks as Steam's
    # own definition of recent activity. Empty output when the user hasn't played
    # anything in the last 2 weeks — Mood scorer falls back to lifetime taste.
    recent_weights: dict[int, int] = {
        g.app_id: (g.playtime_2weeks or 0)
        for g in games
        if (g.playtime_2weeks or 0) > 0
    }
    recent_embeddings: list[tuple[list[float], int]] = []
    if recent_weights:
        for cg in catalog_games:
            weight = recent_weights.get(cg.app_id)
            if weight and cg.embedding is not None and len(cg.embedding) > 0:
                recent_embeddings.append((list(cg.embedding), weight))

    recent_taste_embedding = compute_taste_embedding(recent_embeddings)

    recent_session_profile = ""
    if total_2weeks_minutes > 0:
        recent_sessions_estimate = max(1, total_2weeks_minutes // _AVG_SESSION_MINUTES)
        recent_avg_hours = compute_avg_session_hours(
            total_2weeks_minutes, recent_sessions_estimate
        )
        recent_session_profile = compute_session_profile(recent_avg_hours)

    return PlayerProfile(
        steam_id=steam_id,
        computed_at=now,
        taste_embedding=taste_embedding,
        games_owned=total_owned,
        total_playtime_minutes=total_playtime_minutes,
        completionist=compute_completionist(achieved_count, total_achievements),
        avg_session_hours=avg_session_hours,
        stickiness=compute_stickiness(games_with_playtime, total_owned),
        recency_drift=compute_recency_drift(total_2weeks_minutes, total_playtime_minutes),
        difficulty_seeker=difficulty_seeker,
        genre_fingerprint=compute_genre_fingerprint(tag_playtimes, tag_idf=tag_idf),
        session_profile=compute_session_profile(avg_session_hours),
        recent_taste_embedding=recent_taste_embedding,
        recent_session_profile=recent_session_profile,
        inferred_total_sessions=behavioural.total_sessions,
        inferred_median_session_hours=behavioural.median_session_hours,
        inferred_p90_session_hours=behavioural.p90_session_hours,
        binge_coefficient=behavioural.binge_coefficient,
        achievement_velocity=behavioural.achievement_velocity,
        weekday_distribution=behavioural.weekday_distribution,
        hour_distribution=behavioural.hour_distribution,
        dominant_curve_shape=behavioural.dominant_curve_shape,
    )
