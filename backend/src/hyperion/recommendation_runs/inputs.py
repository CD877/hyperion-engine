"""The trusted real input loader, plus the same metadata identity for live reads."""

from dataclasses import replace
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.favourites.service import load_declared
from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.models.recommendation_run import (
    RecommendationImpression,
    RecommendationRequest,
    RecommendationRun,
)
from hyperion.preferences.service import list_game_states
from hyperion.profile import service as profiles
from hyperion.profile.completion import load_completions
from hyperion.profile.connected import current_recent_sources, load_connected_projection
from hyperion.profile.external import current_external_sources
from hyperion.recommendation_events.service import get_active_dismissals
from hyperion.recommendation_runs.service import CapturedInputs, ProfilePreparationRequired
from hyperion.recommender.contracts import GenerationKey, RankingInputs, RunRequest
from hyperion.recommender.editions import edition_base_key
from hyperion.recommender.version import EVIDENCE_POLICY_VERSION
from hyperion.sync.service import get_sync_status


async def load_identity(
    session: AsyncSession, steam_id: int, request: RunRequest, *, expected_auth_generation: UUID
) -> GenerationKey:
    identity = await profiles.get_current_profile_identity(
        session, steam_id, request.as_of, expected_auth_generation=expected_auth_generation
    )
    dismissed = await get_active_dismissals(
        session,
        steam_id,
        request.as_of,
        expected_auth_generation=expected_auth_generation,
        read=True,
    )
    return GenerationKey(
        expected_auth_generation,
        identity.expected_profile_version,
        identity.catalog_version,
        identity.builder_version,
        EVIDENCE_POLICY_VERSION,
        identity.preferences.revision,
        identity.state_revision,
        dismissed.digest,
        request.as_of.date().isoformat(),
        request.mode,
        request.scope,
        request.context,
    )


async def load_inputs(
    session: AsyncSession, steam_id: int, request: RunRequest, *, expected_auth_generation: UUID
) -> CapturedInputs:
    current = await profiles.get_current_profile_snapshot(
        session, steam_id, request.as_of, expected_auth_generation=expected_auth_generation
    )
    if current.snapshot is None:
        raise ProfilePreparationRequired()
    identity = current.identity
    dismissed = await get_active_dismissals(
        session,
        steam_id,
        request.as_of,
        expected_auth_generation=expected_auth_generation,
        read=True,
    )
    status = await get_sync_status(
        session, steam_id, request.as_of, expected_auth_generation=expected_auth_generation
    )
    projection = await load_connected_projection(session, steam_id, expected_auth_generation)
    connected = projection.history
    completions = await load_completions(session, steam_id, expected_auth_generation, projection)
    steam_games = (
        await session.scalars(select(OwnedGame).where(OwnedGame.steam_id == steam_id))
    ).all()
    # Daily snapshots remain immutable; source freshness is checked at request time.
    snapshot = replace(
        current.snapshot,
        profile=replace(
            current.snapshot.profile,
            external_sources=current_external_sources(
                current.snapshot.profile.external_sources, connected.native_games, request.as_of
            ),
        ),
        source_contributions=current_recent_sources(
            current.snapshot.source_contributions, steam_games, connected, request.as_of
        ),
    )
    previous: frozenset[int] = frozenset()
    if request.force_refresh:
        last_id = await session.scalar(
            select(RecommendationRun.id)
            .join(RecommendationRequest, RecommendationRequest.run_id == RecommendationRun.id)
            .where(
                RecommendationRun.steam_id == steam_id,
                RecommendationRun.auth_generation == expected_auth_generation,
                RecommendationRequest.steam_id == steam_id,
                RecommendationRequest.auth_generation == expected_auth_generation,
                RecommendationRun.mode == request.mode,
                RecommendationRun.scope == request.scope,
            )
            .order_by(RecommendationRequest.last_requested_at.desc())
            .limit(1)
        )
        if last_id is not None:
            previous = frozenset(
                (
                    await session.scalars(
                        select(RecommendationImpression.app_id).where(
                            RecommendationImpression.run_id == last_id,
                            RecommendationImpression.steam_id == steam_id,
                            RecommendationImpression.auth_generation == expected_auth_generation,
                        )
                    )
                ).all()
            )
    membership = await profiles.current_membership(session, steam_id, expected_auth_generation)
    known = (membership or frozenset()) | connected.app_ids
    played_names = (
        await session.scalars(select(CatalogGame.name).where(CatalogGame.app_id.in_(known)))
        if known
        else ()
    )
    played_edition_keys = frozenset(
        edition_base_key(name)
        for name in (*played_names, *(source.name for source in connected.native_games))
    )
    captures = [g.observed_at for g in connected.games if g.recent_weight(request.as_of) > 0]
    captures.extend(
        g.observed_at for g in connected.native_games if g.current_recent_weight(request.as_of) > 0
    )
    steam_capture = status.stages["library"].last_success_at
    if steam_capture is not None:
        captures.append(steam_capture)
    ranking = RankingInputs(
        expected_auth_generation,
        snapshot,
        identity.preferences,
        await list_game_states(
            session, steam_id, expected_auth_generation=expected_auth_generation
        ),
        identity.catalog_version,
        identity.preferences.revision,
        identity.state_revision,
        identity.feedback_revision,
        dismissed.app_ids,
        dismissed.digest,
        max(captures, default=None),
        status.stages["achievements"].last_success_at,
        membership,
        connected.playstation_app_ids,
        previous,
        uncertain_app_ids=connected.uncertain_app_ids,
        xbox_app_ids=connected.xbox_app_ids,
        played_edition_keys=played_edition_keys,
        completions=completions,
        favourites=await load_declared(
            session, steam_id, expected_auth_generation=expected_auth_generation
        ),
    )
    return CapturedInputs(ranking, EVIDENCE_POLICY_VERSION)


async def prepare_inputs(
    factory: async_sessionmaker[AsyncSession],
    steam_id: int,
    now: datetime,
    *,
    expected_auth_generation: UUID,
) -> None:
    # Separate transaction: never build inside a D3 claim/finalization or GET.
    async with factory.begin() as session:
        await profiles.get_profile_snapshot(
            session, steam_id, now, expected_auth_generation=expected_auth_generation
        )
