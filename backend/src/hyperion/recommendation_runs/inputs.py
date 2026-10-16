"""The trusted real input loader, plus the same metadata identity for live reads."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.preferences.service import list_game_states
from hyperion.profile import service as profiles
from hyperion.recommendation_events.service import get_active_dismissals
from hyperion.recommendation_runs.service import CapturedInputs, ProfilePreparationRequired
from hyperion.recommender.contracts import GenerationKey, RankingInputs, RunRequest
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
    ranking = RankingInputs(
        expected_auth_generation,
        current.snapshot,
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
        status.stages["library"].last_success_at,
        status.stages["achievements"].last_success_at,
        await profiles.current_membership(session, steam_id, expected_auth_generation),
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
