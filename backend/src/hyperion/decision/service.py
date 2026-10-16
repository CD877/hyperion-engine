"""Trusted local compatibility projection; classification stays in the saved run."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.decision.schemas import DecisionItem, DecisionSection
from hyperion.decision.verdicts import SourceMode
from hyperion.recommendation_runs.compatibility import decision_report, saved_selection
from hyperion.recommender.contracts import Scope


async def build_decision_report(
    session: AsyncSession,
    steam_id: int,
    mode: str = "playstyle",
    limit_per_section: int = 5,
    *,
    expected_auth_generation: UUID,
    run_id: UUID,
    scope: Scope = "library",
) -> tuple[list[DecisionSection], list[DecisionItem], list[str], SourceMode]:
    """Keep the legacy local tuple shape without rescoring/reclassifying history."""
    if not 1 <= limit_per_section <= 20:
        raise ValueError("Legacy section limit must be between 1 and 20")
    stored = await saved_selection(
        session,
        steam_id,
        run_id,
        expected_auth_generation=expected_auth_generation,
        mode=mode,
        scope=scope,
    )
    report = await decision_report(session, steam_id, stored, limit_per_section=limit_per_section)
    by_id = {item.app_id: DecisionItem(**item.model_dump()) for item in report.items}
    sections = [
        DecisionSection(s.verdict, s.label, s.description, [by_id[i.app_id] for i in s.items])
        for s in report.sections
    ]
    return sections, [by_id[i.app_id] for i in report.items], report.notes, report.source_mode
