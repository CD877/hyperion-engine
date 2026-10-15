"""Build versioned evidence from captured rows; persistence belongs to profile.service."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from math import isfinite, log1p

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.feature_contracts import CatalogFeatureData, make_encoder_input
from hyperion.decision.facets import extract_facets
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.affinity import project_affinity
from hyperion.profile.contracts import ProfileBuildResult, ProfileSourceContribution
from hyperion.profile.evidence import (
    describe_unlock_bursts,
    observation,
    unlock_distribution_evidence,
    valid_unlock_events,
)
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.tag_idf import get_tag_idf

BUILDER_VERSION = "evidence-v1.0.0"


def _public_feature(game: CatalogGame) -> CatalogFeatureData:
    tags = tuple(sorted((str(tag), int(votes)) for tag, votes in (game.tags or {}).items()))
    encoded = make_encoder_input(game.name, (tag for tag, _ in tags))
    vector = tuple(float(value) for value in game.embedding) if game.embedding is not None else None
    if vector is not None and (len(vector) != 384 or any(not isfinite(v) for v in vector)):
        vector = None
    positive, negative = game.positive or 0, game.negative or 0
    reviews = positive + negative
    return CatalogFeatureData(
        app_id=game.app_id,
        name=game.name,
        tags=tags,
        facets=tuple(extract_facets(dict(tags), game.name)),
        reviews=reviews,
        positive_ratio=positive / reviews if reviews > 0 else None,
        hltb_main_hours=game.hltb_main_hours,
        embedding=vector,
        canonical_input_hash=game.canonical_input_hash,
        embedding_input_hash=game.embedding_input_hash,
        embedding_encoder_version=game.embedding_encoder_version,
        encoder_input=encoded if game.canonical_input_hash == encoded.input_hash else None,
    )


def build_profile_from_data(
    steam_id: int,
    games: Sequence[OwnedGame],
    achievements: Sequence[PlayerUnlock],
    catalog_games: Sequence[CatalogGame],
    percentages: Sequence[GameAchievementPct],
    *,
    as_of: datetime,
    declared_inputs: PreferencesOut,
    expected_encoder_version: str | None,
    current_owned_app_ids: frozenset[int] | None,
    tag_idf: Mapping[str, float],
) -> ProfileBuildResult:
    """Pure computation over captured rows. No writes, model calls or wall clock.

    Known imported achievement entries provide a local denominator, not catalog-wide
    coverage. Retained playtime supports interests independently of current ownership.
    """
    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    as_of = as_of.astimezone(UTC)
    by_app = {game.app_id: game for game in games}
    played = {app: game for app, game in by_app.items() if game.playtime_forever > 0}
    features = tuple(
        _public_feature(game)
        for game in sorted(catalog_games, key=lambda g: g.app_id)
        if game.app_id in played
    )
    sources = tuple(
        ProfileSourceContribution(
            app_id=feature.app_id,
            base_weight=log1p(played[feature.app_id].playtime_forever),
            recent_weight=log1p(max(0, played[feature.app_id].playtime_2weeks or 0)),
            tag_contributions=tuple(
                (tag, log1p(played[feature.app_id].playtime_forever)) for tag, _ in feature.tags
            ),
            facet_contributions=tuple(
                (facet, log1p(played[feature.app_id].playtime_forever)) for facet in feature.facets
            ),
            feature_hash=feature.feature_hash,
        )
        for feature in features
    )
    affinity = project_affinity(
        sources,
        {f.feature_hash: f for f in features},
        game_states={},
        preferences=PreferencesOut(),
        expected_encoder_version=expected_encoder_version,
        tag_idf=tag_idf,
    )
    owned_count = len(current_owned_app_ids) if current_owned_app_ids is not None else None
    engaged_count = (
        sum(app in by_app and by_app[app].playtime_forever > 30 for app in current_owned_app_ids)
        if current_owned_app_ids is not None and current_owned_app_ids <= by_app.keys()
        else None
    )
    total_minutes = sum(max(0, g.playtime_forever) for g in games)
    recent_minutes = sum(max(0, g.playtime_2weeks or 0) for g in games)
    steam_rows = {(a.source_game_key, a.api_name): a for a in achievements if a.source == "steam"}
    known = list(steam_rows.values())
    achieved = [a for a in known if a.achieved]
    events = [
        (int(a.source_game_key), a.unlock_time)
        for a in achieved
        if a.unlock_time is not None and a.source_game_key.isdecimal()
    ]
    bursts = describe_unlock_bursts(events, as_of)
    valid = valid_unlock_events(events, as_of)
    first = min((stamp for _, stamp in valid), default=None)
    last = max((stamp for _, stamp in valid), default=None)
    # Provider-row updated_at is observation time; as_of is never invented as capture time.
    captures = [
        g.updated_at
        for g in games
        if g.updated_at is not None and g.updated_at.utcoffset() is not None
    ]
    library_observed = max(captures, default=None)
    achievement_captures = [
        a.updated_at
        for a in known
        if a.updated_at is not None and a.updated_at.utcoffset() is not None
    ]
    achievement_observed = max(achievement_captures, default=None)
    unlocked_keys = {
        (int(a.source_game_key), a.api_name) for a in achieved if a.source_game_key.isdecimal()
    }
    matched_percentages = [
        row
        for row in percentages
        if (row.app_id, row.api_name) in unlocked_keys and 0 <= row.percent <= 100
    ]
    pcts = [row.percent for row in matched_percentages]
    percentage_observed = max(
        (
            row.updated_at
            for row in matched_percentages
            if row.updated_at is not None and row.updated_at.utcoffset() is not None
        ),
        default=None,
    )
    refs = [
        observation(
            "unlock_burst_count",
            "Observed unlock bursts",
            bursts["burst_count"] if valid else None,
            unit="bursts",
            source="steam_unlock",
            sample_size=len(valid),
            from_time=first,
            to_time=last,
            observed_at=achievement_observed,
            limitations=("Unlock bursts do not measure play sessions",),
        ),
        observation(
            "single_unlock_bursts",
            "Bursts containing one unlock",
            bursts["single_unlock_bursts"] if valid else None,
            unit="bursts",
            source="steam_unlock",
            sample_size=len(valid),
            from_time=first,
            to_time=last,
            observed_at=achievement_observed,
        ),
        observation(
            "rejected_unlock_events",
            "Rejected or duplicate unlock timestamps",
            bursts["rejected_event_count"],
            unit="events",
            source="steam_unlock",
            sample_size=len(events),
        ),
        observation(
            "measured_session_duration",
            "Session duration",
            None,
            unit="hours",
            source="none",
            sample_size=0,
            limitations=("Measured session boundaries are unavailable",),
        ),
        observation(
            "achievement_unlock_ratio",
            "Unlocked share of known imported achievements",
            len(achieved) / len(known) if known else None,
            unit="ratio",
            source="steam_achievement",
            sample_size=len(known),
            eligible_count=len(known) or None,
            observed_at=achievement_observed,
            limitations=(
                "Denominator contains known imported entries only; global coverage is unknown",
            ),
        ),
        observation(
            "rare_unlock_exposure",
            "Mean global unlock percentage for matched unlocks",
            sum(pcts) / len(pcts) if pcts else None,
            unit="percent",
            source="steam_global_achievement_percent",
            sample_size=len(pcts),
            eligible_count=len(achieved) or None,
            coverage=len(pcts) / len(achieved) if achieved else None,
            observed_at=percentage_observed,
            limitations=("Global unlock percentages do not establish difficulty preference",),
        ),
        observation(
            "library_engagement_breadth",
            "Current imported games with more than 30 minutes",
            engaged_count / owned_count if owned_count and engaged_count is not None else None,
            unit="ratio",
            source="steam_library",
            sample_size=engaged_count or 0,
            eligible_count=owned_count,
            observed_at=library_observed,
            limitations=("Engagement breadth does not measure retention or enjoyment",),
        ),
        observation(
            "recent_activity_share",
            "Recent reported playtime share of retained lifetime minutes",
            min(1.0, recent_minutes / total_minutes) if total_minutes else None,
            unit="ratio",
            source="steam_library",
            sample_size=len(games),
            observed_at=library_observed,
            limitations=("Steam recent playtime is activity share, not taste drift",),
        ),
        observation(
            "declared_typical_available_minutes",
            "Declared typical available time",
            declared_inputs.typical_available_minutes,
            unit="minutes",
            source="user_report",
            sample_size=1 if declared_inputs.typical_available_minutes is not None else 0,
            source_class="declared",
            limitations=("Recorded declaration; candidate time fit is not assessed",),
        ),
    ]
    refs[0] = replace(
        refs[0],
        detail={
            **refs[0].detail,
            "observed_spans_seconds": bursts["observed_spans_seconds"],
            "grouping_gap_hours": 3,
        },
    )
    refs[-1] = replace(
        refs[-1],
        detail={
            **refs[-1].detail,
            "declared_input_revision": declared_inputs.declared_input_revision,
        },
    )
    refs.extend(unlock_distribution_evidence(valid, timezone=declared_inputs.timezone))
    for ref in affinity.evidence:
        game = played[ref.app_ids[0]]
        refs.append(
            replace(
                ref,
                observed_at=game.updated_at,
                detail={
                    **ref.detail,
                    "playtime_minutes": game.playtime_forever,
                    "recent_minutes": game.playtime_2weeks,
                },
            )
        )
    profile = PlayerProfile(
        steam_id=steam_id,
        computed_at=as_of,
        games_owned=owned_count,
        total_playtime_minutes=total_minutes,
        taste_embedding=affinity.taste_embedding,
        recent_taste_embedding=affinity.recent_taste_embedding,
        genre_fingerprint=affinity.genre_fingerprint,
        evidence=tuple(refs),
        interest_anchors=affinity.anchors,
        profile_schema_version="evidence-v1",
    )
    return ProfileBuildResult(profile, sources, features)


async def build_evidence_profile(
    session: AsyncSession,
    steam_id: int,
    *,
    as_of: datetime,
    declared_inputs: PreferencesOut,
    expected_encoder_version: str | None,
    current_owned_app_ids: frozenset[int] | None,
) -> ProfileBuildResult:
    games = list(
        (await session.execute(select(OwnedGame).where(OwnedGame.steam_id == steam_id))).scalars()
    )
    achievements = list(
        (
            await session.execute(
                select(PlayerUnlock).where(
                    PlayerUnlock.steam_id == steam_id, PlayerUnlock.source == "steam"
                )
            )
        ).scalars()
    )
    app_ids = {g.app_id for g in games}
    catalog = list(
        (
            await session.execute(select(CatalogGame).where(CatalogGame.app_id.in_(app_ids)))
        ).scalars()
    )
    percentage_app_ids = app_ids | {
        int(a.source_game_key) for a in achievements if a.achieved and a.source_game_key.isdecimal()
    }
    percentages = list(
        (
            await session.execute(
                select(GameAchievementPct).where(GameAchievementPct.app_id.in_(percentage_app_ids))
            )
        ).scalars()
    )
    return build_profile_from_data(
        steam_id,
        games,
        achievements,
        catalog,
        percentages,
        as_of=as_of,
        declared_inputs=declared_inputs,
        expected_encoder_version=expected_encoder_version,
        current_owned_app_ids=current_owned_app_ids,
        tag_idf=await get_tag_idf(session),
    )


async def build_profile(session: AsyncSession, steam_id: int) -> PlayerProfile:
    """Compatibility wrapper. Durable/current callers must use the explicit primary seam.

    Ownership and encoder provenance are unknown here, never inferred from retained rows.
    """
    return (
        await build_evidence_profile(
            session,
            steam_id,
            as_of=datetime.now(UTC),
            declared_inputs=PreferencesOut(),
            expected_encoder_version=None,
            current_owned_app_ids=None,
        )
    ).profile
