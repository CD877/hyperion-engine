"""Separate issuance, interactions, intentions, reports and temporal observations."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.recommendation_event import ActivityObservation, RecommendationObservationLink
from hyperion.models.recommendation_feedback import RecommendationFeedback
from hyperion.models.recommendation_run import RecommendationImpression
from hyperion.private_api_contract import (
    LegacyFeedbackOut,
    LinkedObservationOut,
    ObservationOut,
    RunOutcomeSummary,
)
from hyperion.recommendation_events.service import list_run_events


async def summarize_outcomes(
    session: AsyncSession, steam_id: int, run_id: UUID, *, expected_auth_generation: UUID
) -> RunOutcomeSummary:
    events = await list_run_events(
        session, steam_id, run_id, expected_auth_generation=expected_auth_generation
    )
    impressions = list(
        (
            await session.scalars(
                select(RecommendationImpression).where(
                    RecommendationImpression.steam_id == steam_id,
                    RecommendationImpression.auth_generation == expected_auth_generation,
                    RecommendationImpression.run_id == run_id,
                )
            )
        ).all()
    )
    apps = {impression.app_id for impression in impressions}
    rows = await session.execute(
        select(ActivityObservation, RecommendationObservationLink)
        .join(
            RecommendationObservationLink,
            RecommendationObservationLink.observation_id == ActivityObservation.id,
        )
        .where(
            RecommendationObservationLink.steam_id == steam_id,
            RecommendationObservationLink.auth_generation == expected_auth_generation,
            RecommendationObservationLink.impression_id.in_([i.id for i in impressions]),
        )
        .order_by(ActivityObservation.observed_at, ActivityObservation.id)
    )
    observations = [
        LinkedObservationOut(
            observation=ObservationOut.model_validate(
                {
                    "observation_id": row.id,
                    **{
                        key: getattr(row, key)
                        for key in ObservationOut.model_fields
                        if key != "observation_id"
                    },
                }
            ),
            source_job_id=row.source_job_id,
            impression_id=link.impression_id,
        )
        for row, link in rows
    ]
    legacy_rows = (
        await session.scalars(
            select(RecommendationFeedback)
            .where(
                RecommendationFeedback.user_steam_id == steam_id,
                RecommendationFeedback.app_id.in_(apps),
            )
            .order_by(RecommendationFeedback.created_at, RecommendationFeedback.id)
        )
    ).all()
    legacy = [
        LegacyFeedbackOut.model_validate(
            {
                key: getattr(row, key)
                for key in LegacyFeedbackOut.model_fields
                if key not in {"provenance", "verified"}
            }
        )
        for row in legacy_rows
    ]
    return RunOutcomeSummary(
        run_id=run_id,
        issued_count=len(impressions),
        visible_count=len({e.impression_id for e in events if e.kind == "impression_visible"}),
        events=events,
        intents=[e for e in events if e.kind.startswith("intended_")],
        reports=[e for e in events if e.kind.endswith("_reported")],
        interactions=[e for e in events if e.source == "client_interaction"],
        observations=observations,
        this_run_dismissed_app_ids=sorted({e.app_id for e in events if e.scope == "this_run"}),
        legacy=legacy,
    )
