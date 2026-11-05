"""HTTP-facing saved-run orchestration; all surfaces use the same trusted inputs."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hyperion.auth.session import CurrentUser
from hyperion.data_versions import AccountChanged
from hyperion.decision.quick_check import load_quick_check
from hyperion.preferences.service import AccountContextChanged
from hyperion.recommendation_runs import repository, service
from hyperion.recommendation_runs.inputs import load_identity, load_inputs, prepare_inputs
from hyperion.recommendation_runs.schemas import RunCreate, RunEnvelope, RunOut
from hyperion.recommender.run_adapter import generate_ranked_run


async def save_run(
    factory: async_sessionmaker[AsyncSession], user: CurrentUser, request: RunCreate
) -> tuple[service.RunResult, RunEnvelope]:
    try:
        result = await service.create_or_reuse_run(
            factory,
            user.steam_id,
            request,
            generate_ranked_run,
            datetime.now(UTC),
            expected_auth_generation=user.auth_generation,
            input_loader=load_inputs,
            input_preparer=prepare_inputs,
        )
        async with factory() as session:
            envelope = await envelope_for(session, user, result.run)
        return result, envelope
    except (AccountChanged, AccountContextChanged):
        raise HTTPException(401, detail={"code": "account_changed"}) from None


async def envelope_for(
    session: AsyncSession, user: CurrentUser, run: RunOut, *, quick_check: bool = True
) -> RunEnvelope:
    """A saved-history read passes quick_check=False: the card is never shown there."""
    return await service.build_run_response(
        session,
        user.steam_id,
        run,
        datetime.now(UTC),
        expected_auth_generation=user.auth_generation,
        identity_loader=load_identity,
        quick_check_loader=load_quick_check if quick_check else None,
    )


async def saved_content(
    session: AsyncSession, user: CurrentUser, run_id: UUID
) -> repository.StoredContent:
    # Validate the same captured identity/journal before accessing private score/provenance.
    await service.get_run(
        session, user.steam_id, run_id, expected_auth_generation=user.auth_generation
    )
    row = await repository.find_run(session, user.steam_id, user.auth_generation, run_id)
    if row is None:
        raise HTTPException(404, detail={"code": "no_saved_run"})
    return await repository.read_saved_content(session, row)
