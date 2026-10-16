"""Trusted local compatibility projection of an already-issued canonical run.

Generation belongs to recommendation_runs.application.save_run. Explicit owner,
incarnation and run selection prevent late local callers rebinding to a new account.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.recommendation_runs.compatibility import recommendations, saved_selection
from hyperion.recommender.contracts import Scope


async def run_recommendation(
    session: AsyncSession,
    steam_id: int,
    mode: str,
    limit: int = 10,
    *,
    expected_auth_generation: UUID,
    run_id: UUID,
    scope: Scope = "library",
) -> list[dict[str, object]]:
    """Read saved facts; limit affects presentation only and never generates/charges."""
    if not 1 <= limit <= 20:
        raise ValueError("Legacy recommendation limit must be between 1 and 20")
    stored = await saved_selection(
        session,
        steam_id,
        run_id,
        expected_auth_generation=expected_auth_generation,
        mode=mode,
        scope=scope,
    )
    return await recommendations(session, stored, limit=limit)
