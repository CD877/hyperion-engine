"""Build versioned evidence from captured rows; persistence belongs to profile.service."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from math import isfinite, log1p

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.catalog.feature_contracts import CatalogFeatureData, StoreLink, make_encoder_input
from hyperion.decision.facets import extract_facets
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.game_achievement_pct import GameAchievementPct
from hyperion.models.owned_game import OwnedGame
from hyperion.models.player_unlock import PlayerUnlock
from hyperion.preferences.contracts import PreferencesOut
from hyperion.profile.affinity import project_affinity
from hyperion.profile.completion import load_completions
from hyperion.profile.connected import (
    ConnectedGame,
    current_recent_sources,
    load_connected_projection,
)
from hyperion.profile.contracts import ProfileBuildResult, ProfileSourceContribution
from hyperion.profile.evidence import (
    describe_unlock_bursts,
    observation,
    unlock_distribution_evidence,
    valid_unlock_events,
)
from hyperion.profile.external import ExternalGameSource, enrich_external_sources
from hyperion.profile.models import PlayerProfile
from hyperion.profile.trajectory import (
    DefinedAchievement,
    GameFacts,
    MeasuredPlay,
    UnlockEvent,
    game_trajectory,
    play_sequence,
    trajectory_archetype,
    trajectory_observations,
    trajectory_ref,
    valid_events,
)
from hyperion.profile.trajectory_sources import (
    TrajectoryInputs,
    connected_game_facts,
    load_activity_rows,
    load_trophy_rows,
    load_xbox_achievement_rows,
    psn_measured_play,
    psn_unlock_events,
    resolve_generation,
    steam_play_windows,
    steam_unlock_events,
    trophy_game_keys,
    xbox_game_keys,
    xbox_unlock_events,
)
from hyperion.profile.xbox_history import is_xbox_key
from hyperion.recommender.tag_idf import get_tag_idf

BUILDER_VERSION = "evidence-v1.5.4-console-title-metadata"


def connected_on_xbox(game: ConnectedGame) -> bool:
    return any(is_xbox_key(key) for key in game.source_keys)


def _public_feature(game: CatalogGame) -> CatalogFeatureData:
    tags = tuple(sorted((str(tag), int(votes)) for tag, votes in (game.tags or {}).items()))
    encoded = make_encoder_input(game.name, (tag for tag, _ in tags))
    vector = tuple(float(value) for value in game.embedding) if game.embedding is not None else None
    if vector is not None and (len(vector) != 384 or any(not isfinite(v) for v in vector)):
        vector = None
    positive, negative = game.positive or 0, game.negative or 0
    reviews = positive + negative
    return CatalogFeatureData(
        catalog_id=game.catalog_id,
        platforms=tuple(game.platforms or ()),
        store_links=tuple(
            TypeAdapter(StoreLink).validate_python(link) for link in (game.store_links or ())
        ),
        cover_url=(game.cover_url or None) if game.catalog_id else None,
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
    trajectory_inputs: TrajectoryInputs | None = None,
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
            "steam_games_played",
            "Steam games played",
            len(played) if games else None,
            unit="games",
            source="steam_library",
            sample_size=len(games),
            observed_at=library_observed,
        ),
        observation(
            "steam_playtime_hours",
            "Reported Steam playtime",
            round(total_minutes / 60, 1) if games else None,
            unit="hours",
            source="steam_library",
            sample_size=len(games),
            observed_at=library_observed,
        ),
        observation(
            "steam_achievements_unlocked",
            "Steam achievements unlocked",
            len(achieved) if known else None,
            unit="achievements",
            source="steam_achievement",
            sample_size=len(known),
            observed_at=achievement_observed,
        ),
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
    burst_index = next(i for i, ref in enumerate(refs) if ref.evidence_id == "unlock_burst_count")
    refs[burst_index] = replace(
        refs[burst_index],
        detail={
            **refs[burst_index].detail,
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
    # --- play trajectory: merged Steam + connected unlock events and measured play ---
    inputs = trajectory_inputs or TrajectoryInputs()
    steam_events, steam_defined = steam_unlock_events(known, percentages)
    all_events, rejected = valid_events((*steam_events, *inputs.connected_events), as_of)
    refs.extend(
        unlock_distribution_evidence(
            [
                (int(e.game_key[4:]) if e.game_key.startswith("app:") else 0, e.at)
                for e in all_events
            ],
            timezone=declared_inputs.timezone,
            source=(
                "connected_unlock"
                if any(e.source != "steam" for e in all_events)
                else "steam_unlock"
            ),
        )
    )
    catalog_by_app = {game.app_id: game for game in catalog_games}
    feature_by_app = {feature.app_id: feature for feature in features}
    facts_by_key: dict[str, GameFacts] = {}
    event_apps = {int(e.game_key[4:]) for e in steam_events}
    for app in sorted(set(played) | event_apps):
        game = by_app.get(app)
        feature = feature_by_app.get(app)
        if feature is None and app in catalog_by_app:
            feature = _public_feature(catalog_by_app[app])
        facts_by_key[f"app:{app}"] = GameFacts(
            f"app:{app}",
            app,
            feature.name if feature else str(app),
            tuple(feature.facets) if feature else (),
            feature.hltb_main_hours if feature else None,
            {"steam": game.playtime_forever / 60} if game else {},
            game.rtime_last_played if game else None,
            None,
        )
    for fact in inputs.connected_facts:
        existing = facts_by_key.get(fact.game_key)
        if existing is None:
            facts_by_key[fact.game_key] = fact
            continue
        last_played = [t for t in (existing.last_played, fact.last_played) if t is not None]
        facts_by_key[fact.game_key] = GameFacts(
            existing.game_key,
            existing.app_id,
            existing.name,
            existing.facets,
            existing.hltb_main_hours,
            {**existing.hours_by_source, **fact.hours_by_source},
            max(last_played) if last_played else None,
            fact.first_played or existing.first_played,
        )
    events_by_key: dict[str, list[UnlockEvent]] = {}
    for event in all_events:
        events_by_key.setdefault(event.game_key, []).append(event)
    defined_by_key: dict[str, list[DefinedAchievement]] = {}
    for entry in (*steam_defined, *inputs.connected_defined):
        defined_by_key.setdefault(entry.game_key, []).append(entry)
    measured_by_key: dict[str, list[MeasuredPlay]] = {}
    for play in inputs.connected_measured:
        measured_by_key.setdefault(play.game_key, []).append(play)
    trajectories = tuple(
        replace(
            trajectory,
            has_completion_record=trajectory.app_id in inputs.completion_app_ids,
            uncertain_join=trajectory.app_id in inputs.uncertain_app_ids,
        )
        for trajectory in (
            game_trajectory(
                fact,
                events_by_key.get(key, ()),
                defined_by_key.get(key, ()),
                measured_by_key.get(key, ()),
                as_of=as_of,
            )
            for key, fact in sorted(facts_by_key.items())
        )
    )
    calls = {t.game_key: trajectory_archetype(t) for t in trajectories}
    windows, history_days = steam_play_windows(inputs.activity_rows)
    refs.extend(
        trajectory_observations(
            trajectories,
            calls,
            play_sequence(trajectories),
            as_of=as_of,
            steam_windows=windows,
            window_history_days=history_days,
            rejected_events=rejected,
            unmapped_trophy_events=inputs.unmapped_trophy_events,
            defined_labels=inputs.defined_labels,
            observed_at=inputs.observed_at or achievement_observed,
        )
    )
    refs.extend(trajectory_ref(t, calls[t.game_key]) for t in trajectories)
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
    projection = await load_connected_projection(session, steam_id)
    connected = projection.history
    app_ids = {g.app_id for g in games} | connected.app_ids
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
    tag_idf = await get_tag_idf(session)
    generation = await resolve_generation(session, steam_id)
    activity = await load_activity_rows(session, steam_id, generation) if generation else ()
    trophy_rows = (
        await load_trophy_rows(session, steam_id, generation)
        if generation is not None and connected.source_keys
        else ()
    )
    psn_events, psn_defined, defined_labels, unmapped = psn_unlock_events(
        trophy_rows, trophy_game_keys(projection)
    )
    xbox_rows = (
        await load_xbox_achievement_rows(session, steam_id, generation)
        if generation is not None and connected.source_keys
        else ()
    )
    xbox_events, xbox_defined = xbox_unlock_events(xbox_rows, xbox_game_keys(projection))
    measured = psn_measured_play(projection)
    catalog_by_app = {game.app_id: game for game in catalog}
    connected_features = {
        app: _public_feature(catalog_by_app[app])
        for app in connected.app_ids
        if app in catalog_by_app
    }
    completions = (
        await load_completions(session, steam_id, generation, projection)
        if generation is not None
        else {}
    )
    psn_sources: tuple[ConnectedGame | ExternalGameSource, ...] = (
        *connected.games,
        *connected.native_games,
    )
    inputs = TrajectoryInputs(
        connected_facts=connected_game_facts(projection, measured, connected_features),
        connected_events=(*psn_events, *xbox_events),
        connected_defined=(*psn_defined, *xbox_defined),
        connected_measured=measured,
        defined_labels=defined_labels,
        unmapped_trophy_events=unmapped,
        activity_rows=activity,
        observed_at=max((g.observed_at for g in psn_sources), default=None),
        completion_app_ids=frozenset(app for app, signals in completions.items() if signals),
        uncertain_app_ids=connected.uncertain_app_ids,
    )
    result = build_profile_from_data(
        steam_id,
        games,
        achievements,
        catalog,
        percentages,
        as_of=as_of,
        declared_inputs=declared_inputs,
        expected_encoder_version=expected_encoder_version,
        current_owned_app_ids=current_owned_app_ids,
        tag_idf=tag_idf,
        trajectory_inputs=inputs,
    )
    if not connected.source_keys:
        return result
    sources = {source.app_id: source for source in result.source_contributions}
    features = {feature.app_id: feature for feature in result.public_features}
    catalog_by_id = {game.app_id: game for game in catalog}
    steam_by_id = {game.app_id: game for game in games}
    for game in connected.games:
        feature = _public_feature(catalog_by_id[game.app_id])
        features[game.app_id] = feature
        steam = steam_by_id.get(game.app_id)
        # Max avoids double counting PlayStation PC telemetry with Steam minutes.
        weight = log1p(max(1, game.playtime_minutes, steam.playtime_forever if steam else 0))
        recent = game.recent_weight(as_of)
        if (
            steam
            and steam.updated_at
            and timedelta(0) <= as_of - steam.updated_at <= timedelta(hours=24)
        ):
            recent = max(recent, log1p(max(0, steam.playtime_2weeks or 0)))
        sources[game.app_id] = ProfileSourceContribution(
            game.app_id,
            weight,
            tuple((t, weight) for t, _ in feature.tags),
            tuple((f, weight) for f in feature.facets),
            feature.feature_hash,
            recent,
        )
    ordered = current_recent_sources(
        tuple(sources[app] for app in sorted(sources)), games, connected, as_of
    )
    external = enrich_external_sources(
        connected.native_games, as_of=as_of, expected_encoder_version=expected_encoder_version
    )
    affinity = project_affinity(
        ordered,
        {f.feature_hash: f for f in features.values()},
        external_sources=external,
        game_states={},
        preferences=PreferencesOut(),
        expected_encoder_version=expected_encoder_version,
        tag_idf=tag_idf,
    )
    refs = [r for r in result.profile.evidence if r.kind != "observed_play"]
    by_connected = {g.app_id: g for g in connected.games}
    for ref in affinity.evidence:
        played = by_connected.get(ref.app_ids[0]) if ref.app_ids else None
        on_xbox = bool(played and any(is_xbox_key(k) for k in played.source_keys))
        on_psn = bool(played and any(not is_xbox_key(k) for k in played.source_keys))
        psn = played if on_psn else None
        refs.append(
            replace(
                ref,
                detail={
                    **ref.detail,
                    "platforms": tuple(
                        p
                        for p, present in (
                            ("steam", bool(ref.app_ids and ref.app_ids[0] in steam_by_id)),
                            ("playstation", on_psn),
                            ("xbox", on_xbox),
                        )
                        if present
                    ),
                    "psn_last_played_at": psn.last_played_at.isoformat()
                    if psn and psn.last_played_at
                    else None,
                    "psn_reported_minutes": psn.playtime_minutes if psn else None,
                },
            )
        )
    if connected.xbox_app_ids or any(s.platform == "xbox" for s in connected.native_games):
        xbox_native = sum(s.platform == "xbox" for s in connected.native_games)
        refs.append(
            observation(
                "xbox_catalog_matches",
                "Xbox games matched to the recommendation catalog",
                len(connected.xbox_app_ids),
                unit="games",
                source="xbox_history",
                sample_size=len(connected.xbox_app_ids) + xbox_native,
                eligible_count=len(connected.xbox_app_ids) + xbox_native,
                observed_at=max(
                    (s.observed_at for s in connected.native_games if s.platform == "xbox"),
                    default=None,
                ),
                limitations=(
                    "Titles join on an exact name match to one catalog game, "
                    "or on the Steam release named by a cited IGDB record.",
                    "Minutes come from Xbox's MinutesPlayed stat; missing means unknown.",
                    "Played history does not confirm current ownership or access.",
                ),
            )
        )
        refs.append(
            observation(
                "xbox_igdb_catalog_matches",
                "Xbox games joined through a cited IGDB Steam release",
                connected.xbox_matched_by_igdb,
                unit="games",
                source="xbox_history",
                sample_size=len(connected.xbox_app_ids) + xbox_native,
                observed_at=max(
                    (s.observed_at for s in connected.native_games if s.platform == "xbox"),
                    default=None,
                ),
                limitations=(
                    "A join needs exactly one of the cited record's Steam releases to be in "
                    "the catalog; zero or several never join.",
                ),
            )
        )
        refs.append(
            observation(
                "xbox_tagged_native_titles",
                "Xbox titles carrying IGDB-cited tags without a catalog row",
                connected.xbox_tagged_native,
                unit="games",
                source="xbox_history",
                sample_size=len(connected.xbox_app_ids) + xbox_native,
                observed_at=max(
                    (s.observed_at for s in connected.native_games if s.platform == "xbox"),
                    default=None,
                ),
                limitations=(
                    "Tags are IGDB genres, themes, perspectives and modes mapped to the "
                    "catalog vocabulary; Xbox reports no minutes for Xbox 360 titles, which "
                    "count at the minimum weight.",
                ),
            )
        )
        xbox_observed = max(
            (
                *(g.observed_at for g in connected.games if connected_on_xbox(g)),
                *(n.observed_at for n in connected.native_games if n.platform == "xbox"),
            ),
            default=None,
        )
        for identifier, label, value, unit in (
            (
                "xbox_playtime_hours",
                "Reported Xbox playtime",
                round(
                    (
                        sum(g.xbox_minutes for g in connected.games)
                        + sum(
                            n.playtime_minutes
                            for n in connected.native_games
                            if n.platform == "xbox"
                        )
                    )
                    / 60,
                    1,
                ),
                "hours",
            ),
            (
                "xbox_achievements_earned",
                "Xbox achievements earned",
                len(xbox_events) + sum(d.earned_undated for d in xbox_defined),
                "achievements",
            ),
        ):
            refs.append(
                observation(
                    identifier,
                    label,
                    value,
                    unit=unit,
                    source="xbox_history",
                    sample_size=len(connected.xbox_app_ids) + xbox_native,
                    observed_at=xbox_observed,
                    limitations=("Xbox reports minutes for only some titles.",),
                )
            )
    refs.append(
        observation(
            "playstation_catalog_matches",
            "PlayStation games matched to the recommendation catalog",
            len(connected.playstation_app_ids),
            unit="games",
            source="playstation_history",
            sample_size=connected.matched_records,
            eligible_count=connected.game_records,
            coverage=connected.matched_records / connected.game_records
            if connected.game_records
            else None,
            observed_at=max((g.observed_at for g in connected.games), default=None),
            limitations=(
                "Native PlayStation titles also inform interests. Media apps are excluded.",
                "Played history does not confirm current ownership or access.",
                "Overlapping platform playtime uses the largest reported value, not a sum.",
            ),
        )
    )
    from sqlalchemy import func

    from hyperion.auth.models import User
    from hyperion.models.psn import PsnConnection, PsnEvidence

    earned = await session.scalar(
        select(func.count())
        .select_from(PsnEvidence)
        .join(PsnConnection, PsnConnection.id == PsnEvidence.connection_id)
        .join(User, User.steam_id == PsnConnection.steam_id)
        .where(
            PsnEvidence.steam_id == steam_id,
            PsnConnection.steam_id == steam_id,
            PsnEvidence.auth_generation == User.auth_generation,
            PsnConnection.auth_generation == User.auth_generation,
            PsnEvidence.kind == "earning",
            PsnEvidence.data["earned"].astext == "true",
        )
    )
    psn_games = [g for g in connected.games if any(not is_xbox_key(k) for k in g.source_keys)]
    psn_native = [n for n in connected.native_games if n.platform != "xbox"]
    observed = max(
        (*(g.observed_at for g in psn_games), *(n.observed_at for n in psn_native)), default=None
    )
    for identifier, label, value, unit in (
        (
            "playstation_games_played",
            "PlayStation games played",
            len(psn_games) + len(psn_native),
            "games",
        ),
        (
            "playstation_trophy_only_games",
            "Additional games from trophy history",
            connected.trophy_only_games,
            "games",
        ),
        (
            "playstation_playtime_hours",
            "Reported PlayStation playtime",
            round(
                (
                    sum(g.playtime_minutes - g.xbox_minutes for g in psn_games)
                    + sum(n.playtime_minutes for n in psn_native)
                )
                / 60,
                1,
            ),
            "hours",
        ),
        ("playstation_trophies_earned", "PlayStation trophies earned", earned or 0, "trophies"),
        (
            "playstation_history_used",
            "PlayStation game records used",
            connected.game_records,
            "records",
        ),
    ):
        refs.append(
            observation(
                identifier,
                label,
                value,
                unit=unit,
                source="playstation_history",
                sample_size=connected.game_records,
                observed_at=observed,
                limitations=(
                    "Duplicate platform records use the largest reported playtime.",
                    "Played history does not confirm current access.",
                ),
            )
        )
    native_enriched = sum(bool(g.metadata_source_urls) for g in external)
    refs.append(
        observation(
            "playstation_native_metadata",
            "Native PlayStation games with sourced attributes",
            native_enriched,
            unit="games",
            source="playstation_history",
            sample_size=len(external),
            eligible_count=len(external),
            coverage=native_enriched / len(external) if external else None,
            observed_at=observed,
            limitations=(
                "Titles without sourced attributes may inform local name similarity "
                "when the verified encoder is available.",
            ),
        )
    )
    profile = replace(
        result.profile,
        external_sources=external,
        total_playtime_minutes=round(
            result.profile.total_playtime_minutes
            + sum(g.playtime_minutes for g in external)
            + sum(
                max(
                    0,
                    g.playtime_minutes
                    - (steam_by_id[g.app_id].playtime_forever if g.app_id in steam_by_id else 0),
                )
                for g in connected.games
            )
        ),
        taste_embedding=affinity.taste_embedding,
        recent_taste_embedding=affinity.recent_taste_embedding,
        genre_fingerprint=affinity.genre_fingerprint,
        interest_anchors=affinity.anchors,
        evidence=tuple(refs),
    )
    return ProfileBuildResult(profile, ordered, tuple(features[a] for a in sorted(features)))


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
