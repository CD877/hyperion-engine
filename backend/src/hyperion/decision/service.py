"""Decision report orchestrator.

Gathers candidates from two pools (unowned recommendations + owned backlog),
scores both with the requested mode, classifies each via `verdicts.classify`,
templates them via `templates.*`, and groups into per-verdict sections.

Composition over rewrite: this module reuses `recommender.retrieval`,
`recommender.scorers`, `recommender.diversify.normalize_scores`,
`recommender.tag_idf`, and `profile.builder.build_profile`. No scoring
changes; the only new logic is candidate-pool assembly + classification.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.decision.diversity import dedupe_by_franchise
from hyperion.decision.facets import extract_facets
from hyperion.decision.preferences import FacetPreferences, get_preferences
from hyperion.decision.schemas import (
    SECTION_LABELS,
    DecisionItem,
    DecisionSection,
)
from hyperion.decision.templates import (
    LONG_GAME_HOURS,
    best_time_to_play,
    evidence_tags,
    risk,
    source_mode_label,
    why_this_fits,
)
from hyperion.decision.verdicts import Confidence, SourceMode, Verdict, classify
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.profile.builder import build_profile
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.diversify import normalize_scores
from hyperion.recommender.retrieval import fetch_candidates
from hyperion.recommender.scorers import (
    MoodScorer,
    PlaystyleScorer,
    ScoredGame,
    SimilarScorer,
)
from hyperion.recommender.tag_idf import get_tag_idf

log = logging.getLogger(__name__)

# Pool sizes for each candidate source. Unowned matches the existing
# recommender's POOL_SIZE; owned is capped lower because the user's library
# is finite and we want short-feedback iteration on backlog scoring.
_UNOWNED_POOL = 100
_OWNED_POOL = 100

# Backlog filter: owned games not played in the last 90 days AND with >2h
# playtime are "abandoned" and don't get classified as PLAY_NEXT. Mirrors the
# definition in `recommender.retrieval` so the two modules agree on what
# "abandoned" means.
_ABANDONED_PLAYTIME_MINUTES = 120
_ABANDONED_INACTIVE_DAYS = 90

# Played-out filter: owned games above this playtime are removed from the
# PLAY_NEXT candidate pool entirely. Recommending "play CS2 next" when the
# user has 500h of CS2 isn't a useful decision — they don't need our nudge,
# and the slot is better spent on backlog they haven't engaged with.
#
# When HLTB main-story hours are known for a game we use them: if the user's
# playtime exceeds half of main-story hours, treat as played-out. Half is
# conservative — covers "I finished the main game, may or may not engage
# with DLC / side content" without false-positiving on a 10h player of a
# 25h RPG (those are still genuine backlog).
#
# When HLTB is missing (~40% of the catalog) we fall back to a flat 50h
# threshold. 50h is well above casual-trial playtime but below typical
# fully-engaged campaign + replay.
_PLAYED_OUT_FLAT_HOURS = 50.0
_PLAYED_OUT_HLTB_FRACTION = 0.5

_VERDICT_ORDER: tuple[Verdict, ...] = (
    Verdict.PLAY_NEXT,
    Verdict.BUY_OR_WISHLIST,
    Verdict.WAIT_FOR_SALE,
    Verdict.LIKELY_BOUNCE,
    Verdict.ALREADY_PLAYED_RISK,
)


# ---------------------------------------------------------------------------
# Owned-pool fetch + abandoned-set computation
# ---------------------------------------------------------------------------


def _is_played_out(playtime_minutes: int, hltb_main_hours: float | None) -> bool:
    """Return True when a game should be excluded from the PLAY_NEXT pool.

    See `_PLAYED_OUT_*` constants above for the rule. HLTB-aware when the
    main-story hours are known; flat 50h fallback otherwise.
    """
    hours = playtime_minutes / 60.0
    if hltb_main_hours is not None and hltb_main_hours > 0:
        return hours >= hltb_main_hours * _PLAYED_OUT_HLTB_FRACTION
    return hours >= _PLAYED_OUT_FLAT_HOURS


async def _fetch_owned_pool(
    session: AsyncSession, steam_id: int, pool_size: int = _OWNED_POOL
) -> tuple[list[CatalogGame], set[int]]:
    """Return (catalog rows for owned games, set of abandoned app_ids).

    Owned candidates are ordered by `playtime_forever ASC` so the user's
    least-played (most-backlog-feeling) games surface first. Catalog rows
    without embeddings are excluded — the scorers need them. Played-out
    titles (see `_is_played_out`) are removed from the candidate pool
    entirely so "play next" never suggests something the user has clearly
    already engaged with. The abandoned-set is computed BEFORE the
    played-out filter so the classifier still knows abandoned status for
    games that survived (e.g. owned with 2h playtime + 90+ days inactive).
    """
    abandoned_cutoff = datetime.now(UTC) - timedelta(days=_ABANDONED_INACTIVE_DAYS)

    # LEFT JOIN catalog_games so we get hltb_main_hours alongside playtime.
    # Outer join means owned games not in our catalog (private/delisted) still
    # come through with hltb_main_hours = None, hitting the 50h flat fallback.
    owned_rows_q = await session.execute(
        select(
            OwnedGame.app_id,
            OwnedGame.playtime_forever,
            OwnedGame.rtime_last_played,
            CatalogGame.hltb_main_hours,
        )
        .join(CatalogGame, CatalogGame.app_id == OwnedGame.app_id, isouter=True)
        .where(OwnedGame.steam_id == steam_id)
    )
    owned_rows = list(owned_rows_q)
    if not owned_rows:
        return [], set()

    # Abandoned set is computed over the FULL owned library so the classifier
    # downstream sees abandoned status even for games that survive the
    # played-out filter.
    abandoned_ids: set[int] = set()
    for row in owned_rows:
        if row.playtime_forever > _ABANDONED_PLAYTIME_MINUTES and (
            row.rtime_last_played is None or row.rtime_last_played < abandoned_cutoff
        ):
            abandoned_ids.add(int(row.app_id))

    # Drop played-out titles from the candidate pool — they don't belong in
    # PLAY_NEXT. Then cap pool_size by playtime ASC (least-played first).
    backlog_rows = [
        row
        for row in owned_rows
        if not _is_played_out(row.playtime_forever, row.hltb_main_hours)
    ]
    backlog_rows.sort(key=lambda r: int(r.playtime_forever))
    candidate_app_ids = [int(r.app_id) for r in backlog_rows[:pool_size]]
    if not candidate_app_ids:
        return [], abandoned_ids

    cat_q = await session.execute(
        select(CatalogGame).where(
            CatalogGame.app_id.in_(candidate_app_ids),
            CatalogGame.embedding.isnot(None),
        )
    )
    catalog_rows = list(cat_q.scalars())
    return catalog_rows, abandoned_ids


# ---------------------------------------------------------------------------
# Cross-platform unlock evidence
# ---------------------------------------------------------------------------


async def _cross_platform_igdb_ids(
    session: AsyncSession, steam_id: int, candidate_igdb_ids: set[int]
) -> set[int]:
    """Return the subset of candidate IGDB IDs the user has unlocks for from
    a non-Steam source. Empty set on cold start (no PSN/Xbox/GOG ingestion
    has run yet) — `classify()` then never emits ALREADY_PLAYED_RISK."""
    if not candidate_igdb_ids:
        return set()
    q = await session.execute(
        select(PlayerUnlock.igdb_game_id).where(
            PlayerUnlock.steam_id == steam_id,
            PlayerUnlock.source != "steam",
            PlayerUnlock.igdb_game_id.in_(candidate_igdb_ids),
        )
    )
    return {row[0] for row in q if row[0] is not None}


# ---------------------------------------------------------------------------
# Top-3 played games (anchor for Similar mode)
# ---------------------------------------------------------------------------


async def _top3_played_embeddings(
    session: AsyncSession, steam_id: int, fallback_embedding: list[float]
) -> tuple[list[list[float]], list[str]]:
    """Top-3 most-played games' embeddings + display labels for SimilarScorer.

    Duplicates the helper in `recommender.engine._top3_games` deliberately —
    keeping it local lets the decision service evolve independently without
    cross-coupling. Falls back to the user's overall taste embedding when
    there's nothing in the library yet (cold start)."""
    q = await session.execute(
        select(OwnedGame)
        .where(OwnedGame.steam_id == steam_id, OwnedGame.playtime_forever > 0)
        .order_by(OwnedGame.playtime_forever.desc())
        .limit(3)
    )
    top_owned = list(q.scalars())
    if not top_owned:
        return [fallback_embedding], ["your overall taste"]

    app_ids = [g.app_id for g in top_owned]
    cat_q = await session.execute(
        select(CatalogGame).where(CatalogGame.app_id.in_(app_ids))
    )
    cat_by_id = {g.app_id: g for g in cat_q.scalars()}

    embeddings: list[list[float]] = []
    names: list[str] = []
    for owned in top_owned:
        cat = cat_by_id.get(owned.app_id)
        if cat and cat.embedding is not None and len(cat.embedding) > 0:
            hours = owned.playtime_forever // 60
            embeddings.append(list(cat.embedding))
            names.append(f"{hours}hrs in {cat.name}")
    if not embeddings:
        return [fallback_embedding], ["your overall taste"]
    return embeddings, names


# ---------------------------------------------------------------------------
# Per-candidate evidence helpers
# ---------------------------------------------------------------------------


def _has_dropped_evidence(game: CatalogGame, profile: PlayerProfile) -> bool:
    """LIKELY_BOUNCE signal: long game + user's dominant curve is 'dropped'.

    Mirrors `recommender.scorers._dropped_curve_penalty` — same threshold
    means the score penalty and the verdict agree."""
    if profile.dominant_curve_shape != "dropped":
        return False
    if game.hltb_main_hours is None:
        return False
    return game.hltb_main_hours >= LONG_GAME_HOURS


# ---------------------------------------------------------------------------
# Scoring (mode dispatch)
# ---------------------------------------------------------------------------


async def _score_pool(
    candidates: list[CatalogGame],
    mode: str,
    profile: PlayerProfile,
    session: AsyncSession,
    top3_embeds: list[list[float]],
    top3_names: list[str],
    now: datetime,
) -> list[ScoredGame]:
    if not candidates:
        return []

    if mode == "similar":
        scorer = SimilarScorer(top3_embeddings=top3_embeds, top3_names=top3_names)
        return scorer.score(candidates, taste_embedding=profile.taste_embedding)

    if mode == "playstyle":
        tag_idf = await get_tag_idf(session)
        return PlaystyleScorer().score(
            candidates,
            taste_embedding=profile.taste_embedding,
            profile=profile,
            tag_idf=tag_idf,
        )

    if mode == "mood":
        return MoodScorer().score(candidates, profile=profile, now=now)

    raise ValueError(f"Unknown mode: {mode!r}")


def _apply_preferences(
    scored: list[ScoredGame], prefs: FacetPreferences
) -> dict[int, list[str]]:
    """Mutate `raw_score` in place using facet-based per-user preferences.

    Returns a `{app_id: facets}` map so the caller can attach facets to
    DecisionItem without re-running extraction. Side-channel via the
    return value is cheap and avoids touching ScoredGame's public schema.
    """
    facets_by_app: dict[int, list[str]] = {}
    for s in scored:
        facets = extract_facets(s.game.tags, s.game.name)
        facets_by_app[s.game.app_id] = facets
        if facets:
            s.raw_score = prefs.adjust_score(s.raw_score, facets)
    return facets_by_app


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


async def build_decision_report(
    session: AsyncSession,
    steam_id: int,
    mode: str = "playstyle",
    limit_per_section: int = 5,
    now: datetime | None = None,
) -> tuple[list[DecisionSection], list[DecisionItem], list[str], SourceMode]:
    """Build sections + flat items + degradation notes for the report.

    Returns:
        (sections, items, notes, source_mode_label)

    Returns empty sections + a note when the user's profile is cold-start.
    Never raises on missing optional fields (igdb_game_id, hltb_main_hours,
    weekday_distribution) — those degrade to None or empty in the response.
    """
    if now is None:
        now = datetime.now(UTC)

    notes: list[str] = []
    source_mode = source_mode_label(mode)

    profile = await build_profile(session, steam_id)
    if not profile.taste_embedding:
        notes.append(
            "Profile has no taste embedding yet — sync your Steam library "
            "to populate it."
        )
        return _empty_sections(), [], notes, source_mode

    # Anchor data (Similar mode reuses this; cheap to fetch in advance.)
    top3_embeds, top3_names = await _top3_played_embeddings(
        session, steam_id, profile.taste_embedding
    )

    unowned = await fetch_candidates(
        session, steam_id, profile.taste_embedding, pool_size=_UNOWNED_POOL
    )
    owned, abandoned_ids = await _fetch_owned_pool(session, steam_id)

    if not unowned and not owned:
        notes.append("No candidates available — catalog or library is empty.")
        return _empty_sections(), [], notes, source_mode

    # Score both pools through the same mode for consistent comparison.
    owned_scored = await _score_pool(
        owned, mode, profile, session, top3_embeds, top3_names, now
    )
    unowned_scored = await _score_pool(
        unowned, mode, profile, session, top3_embeds, top3_names, now
    )

    # Apply per-user facet preferences BEFORE normalisation (Taste Model v2).
    # Multiplies raw_score by the user's substyle weights — NetherRealm
    # fighters get dampened for users who don't like that substyle, RPGs
    # get boosted so they can compete with the user's broad-genre dominant
    # taste. Mutates in place. We capture the extracted facets so they
    # land on the DecisionItem without re-extraction.
    user_prefs = get_preferences(steam_id)
    owned_facets = _apply_preferences(owned_scored, user_prefs)
    unowned_facets = _apply_preferences(unowned_scored, user_prefs)
    facets_by_app: dict[int, list[str]] = {**owned_facets, **unowned_facets}

    # Per-pool min-max normalisation (Taste Model v2 fix). Three sub-pools:
    #   - owned + active            → competes for PLAY_NEXT
    #   - owned + abandoned         → classified as LIKELY_BOUNCE regardless
    #                                  of score, but normalised separately so
    #                                  it doesn't drag active-backlog scores
    #                                  down (preference boosts on abandoned
    #                                  games can otherwise dominate the
    #                                  owned-pool max).
    #   - unowned                   → competes for BUY_OR_WISHLIST / WAIT
    # Each sub-pool's top scales to 1.0 within its band so the SCORE_HIGH /
    # SCORE_MEDIUM thresholds apply locally. Score field on items is per-
    # subpool relative, NOT globally comparable.
    owned_active_scored = [
        s for s in owned_scored if s.game.app_id not in abandoned_ids
    ]
    owned_abandoned_scored = [
        s for s in owned_scored if s.game.app_id in abandoned_ids
    ]
    owned_active_normalized = normalize_scores(owned_active_scored)
    owned_abandoned_normalized = normalize_scores(owned_abandoned_scored)
    unowned_normalized = normalize_scores(unowned_scored)
    combined = (
        owned_active_normalized + owned_abandoned_normalized + unowned_normalized
    )

    if not combined:
        notes.append("Scorer produced no ranked candidates this run.")
        return _empty_sections(), [], notes, source_mode

    # Sort by raw_score desc for stable rank assignment. Ties between owned
    # and unowned items (both top of their pool at 1.0) are broken by sort
    # stability — owned items appear first in the combined list, so they
    # get lower rank numbers on ties.
    combined.sort(key=lambda s: s.raw_score, reverse=True)

    owned_app_ids = {g.app_id for g in owned}
    cross_platform_ids: set[int] = await _cross_platform_igdb_ids(
        session,
        steam_id,
        {s.game.igdb_game_id for s in combined if s.game.igdb_game_id is not None},
    )

    # Degradation breadcrumbs — purely informational for the UI.
    if not cross_platform_ids:
        notes.append(
            "Cross-platform play history not available yet — "
            "ALREADY_PLAYED_RISK is dormant until PSN/Xbox/GOG ingest runs."
        )

    items: list[DecisionItem] = []
    for rank, scored in enumerate(combined):
        is_owned = scored.game.app_id in owned_app_ids
        is_abandoned = scored.game.app_id in abandoned_ids
        cross_match = (
            scored.game.igdb_game_id is not None
            and scored.game.igdb_game_id in cross_platform_ids
        )
        dropped = _has_dropped_evidence(scored.game, profile)
        verdict, confidence = classify(
            score=scored.raw_score,
            owned=is_owned,
            abandoned=is_abandoned,
            dropped_evidence=dropped,
            cross_platform_match=cross_match,
        )
        items.append(
            _make_item(
                scored=scored,
                profile=profile,
                verdict=verdict,
                confidence=confidence,
                source_mode=source_mode,
                rank=rank,
                facets=facets_by_app.get(scored.game.app_id, []),
            )
        )

    # Group + per-section franchise dedup + cap (Taste Model v2 diversity).
    # Dedup runs BEFORE the limit cap so a Civ-III/IV/V/VI run can't fill
    # the section by itself; the cap then applies to the diversified list.
    by_verdict: dict[Verdict, list[DecisionItem]] = defaultdict(list)
    for item in items:
        by_verdict[item.verdict].append(item)

    sections: list[DecisionSection] = []
    for v in _VERDICT_ORDER:
        label, description = SECTION_LABELS[v]
        diversified = dedupe_by_franchise(by_verdict[v], max_per_stem=1)
        sections.append(
            DecisionSection(
                verdict=v,
                label=label,
                description=description,
                items=diversified[:limit_per_section],
            )
        )

    flat = [item for section in sections for item in section.items]
    log.info(
        "decision_report.complete",
        extra={
            "steam_id": steam_id,
            "mode": mode,
            "total_items": len(flat),
            "counts": {v.value: len(by_verdict[v]) for v in _VERDICT_ORDER},
        },
    )
    return sections, flat, notes, source_mode


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _make_item(
    scored: ScoredGame,
    profile: PlayerProfile,
    verdict: Verdict,
    confidence: Confidence,
    source_mode: SourceMode,
    rank: int,
    facets: list[str] | None = None,
) -> DecisionItem:
    g = scored.game
    return DecisionItem(
        app_id=g.app_id,
        igdb_game_id=g.igdb_game_id,
        name=g.name,
        cover_url=g.cover_url,
        score=round(scored.raw_score, 4),
        verdict=verdict,
        confidence=confidence,
        why_this_fits=why_this_fits(scored),
        risk=risk(scored, profile, verdict),
        best_time_to_play=best_time_to_play(profile),
        evidence_tags=evidence_tags(scored, profile),
        facets=list(facets) if facets else [],
        source_mode=source_mode,
        rank=rank,
    )


def _empty_sections() -> list[DecisionSection]:
    """Return zero-item sections in the canonical verdict order. Lets the
    frontend always render the four headings even on a cold-start day."""
    out: list[DecisionSection] = []
    for v in _VERDICT_ORDER:
        label, description = SECTION_LABELS[v]
        out.append(DecisionSection(verdict=v, label=label, description=description))
    return out
