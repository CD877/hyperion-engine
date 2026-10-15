"""Recommendation engine orchestrator.

Stages:
  1. Load PlayerProfile from DB — returns None if missing or no embedding.
  2. Fetch candidate pool via pgvector kNN (retrieval.py).
  3. Score candidates with the requested mode scorer.
  4. Normalize scores + MMR re-rank.
  5. Return formatted response dicts.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.diversify import mmr_rerank, normalize_scores
from hyperion.recommender.retrieval import fetch_candidates
from hyperion.recommender.scorers import MoodScorer, PlaystyleScorer, ScoredGame, SimilarScorer
from hyperion.recommender.tag_idf import get_tag_idf

log = logging.getLogger(__name__)

_MMR_LAMBDA = 0.7
_MMR_POOL = 20

_NAME_NORMALIZE_RE = re.compile(r"[^a-z0-9]+")


def _normalize_name(name: str) -> str:
    """Collapse Steam store duplicates: 'Civ IV', 'Sid Meier's Civilization IV (Complete)' etc.

    Lowercases, strips punctuation/whitespace, and drops common edition suffixes.
    """
    lowered = name.lower()
    lowered = re.sub(
        r"\b(goty|game of the year|complete|deluxe|gold|definitive|enhanced|"
        r"ultimate|special|anniversary|remastered|hd|edition)\b",
        "",
        lowered,
    )
    return _NAME_NORMALIZE_RE.sub("", lowered)


def _dedupe_by_name(scored: list[ScoredGame]) -> list[ScoredGame]:
    """Remove duplicate titles, keeping the first (highest-scoring) occurrence.

    Steam has multiple store entries per game (base + Complete + GOTY) that share
    embeddings, so MMR's diversity penalty doesn't separate them. Dedupe by
    normalized display name before re-ranking.
    """
    seen: set[str] = set()
    out: list[ScoredGame] = []
    for s in scored:
        key = _normalize_name(s.game.name)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


async def _load_profile(session: AsyncSession, steam_id: int) -> PlayerProfile | None:
    from hyperion.profile.builder import build_profile

    profile = await build_profile(session, steam_id)
    if not profile.taste_embedding:
        return None
    return profile


async def _top3_games(
    session: AsyncSession,
    steam_id: int,
    profile: PlayerProfile,  # noqa: ARG001
) -> tuple[list[list[float]], list[str]]:
    """Return embeddings and display names of the user's top-3 most-played catalog games."""
    owned_result = await session.execute(
        select(OwnedGame)
        .where(OwnedGame.steam_id == steam_id, OwnedGame.playtime_forever > 0)
        .order_by(OwnedGame.playtime_forever.desc())
        .limit(3)
    )
    top_owned = list(owned_result.scalars())
    if not top_owned:
        return [], []

    app_ids = [g.app_id for g in top_owned]
    cat_result = await session.execute(select(CatalogGame).where(CatalogGame.app_id.in_(app_ids)))
    cat_by_id = {g.app_id: g for g in cat_result.scalars()}

    embeddings: list[list[float]] = []
    names: list[str] = []
    for owned in top_owned:
        cat = cat_by_id.get(owned.app_id)
        if cat and cat.embedding is not None and len(cat.embedding) > 0:
            playtime_h = owned.playtime_forever // 60
            embeddings.append(list(cat.embedding))
            names.append(f"{playtime_h}hrs in {cat.name}")

    return embeddings, names


def _format_response(scored: list[ScoredGame]) -> list[dict[str, object]]:
    out = []
    for s in scored:
        g = s.game
        tags = list(g.tags.keys())[:5] if isinstance(g.tags, dict) else []
        item: dict[str, object] = {
            "app_id": g.app_id,
            "name": g.name,
            "cover_url": g.cover_url,
            "score": round(s.raw_score, 4),
            "reasons": s.reasons,
            "hltb_main_hours": g.hltb_main_hours,
            "tags": tags,
        }
        # Structured trace — omitted entirely when the scorer didn't populate
        # one (legacy paths). Clients that ignore the field keep working.
        if s.explanation is not None:
            item["explanation"] = s.explanation.to_dict()
        out.append(item)
    return out


async def run_recommendation(
    session: AsyncSession,
    steam_id: int,
    mode: str,
    limit: int = 10,
    now: datetime | None = None,
) -> list[dict[str, object]] | None:
    """Run the full recommendation pipeline. Returns None if profile is missing.

    `now` is used by Mood mode for hour-of-day / weekday timing affinity.
    Defaults to datetime.now(UTC) when None — callers can pin a specific
    timestamp for deterministic tests or for "planning tomorrow morning" UX.
    """
    if now is None:
        now = datetime.now(UTC)
    profile = await _load_profile(session, steam_id)
    if profile is None:
        return None

    candidates = await fetch_candidates(session, steam_id, list(profile.taste_embedding))
    if not candidates:
        return []

    if mode == "similar":
        top3_embeds, top3_names = await _top3_games(session, steam_id, profile)
        if not top3_embeds:
            top3_embeds = [list(profile.taste_embedding)]
            top3_names = ["your top game"]
        scorer = SimilarScorer(top3_embeddings=top3_embeds, top3_names=top3_names)
        scored = scorer.score(candidates, taste_embedding=list(profile.taste_embedding))
    elif mode == "playstyle":
        # IDF is cached after the first call; adds no measurable latency after warmup.
        tag_idf = await get_tag_idf(session)
        scorer_ps = PlaystyleScorer()
        scored = scorer_ps.score(
            candidates,
            taste_embedding=list(profile.taste_embedding),
            profile=profile,
            tag_idf=tag_idf,
        )
    elif mode == "mood":
        scorer_mood = MoodScorer()
        scored = scorer_mood.score(candidates, profile=profile, now=now)
    else:
        raise ValueError(f"Unknown mode: {mode!r}")

    scored = normalize_scores(scored)
    scored = _dedupe_by_name(scored)
    diverse = mmr_rerank(scored[:_MMR_POOL], k=limit, lam=_MMR_LAMBDA)

    log.info(
        "recommendation.complete",
        extra={"steam_id": steam_id, "mode": mode, "returned": len(diverse)},
    )
    return _format_response(diverse)
