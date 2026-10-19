"""Legacy wire projections of issued content; never rank or classify here."""

from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.session import CurrentUser
from hyperion.catalog.store import load_public_features
from hyperion.decision.schemas import DecisionItemOut, DecisionReport, DecisionSectionOut
from hyperion.decision.verdicts import Confidence, Verdict
from hyperion.recommendation_runs.repository import StoredContent
from hyperion.recommender.contracts import Scope
from hyperion.recommender.run_adapter import project_items


async def recommendations(
    session: AsyncSession, stored: StoredContent, *, limit: int
) -> list[dict[str, object]]:
    issued = project_items(stored.generated, limit=limit)
    traces = {trace.app_id: trace for trace in stored.generated.candidate_snapshot}
    features = await load_public_features(
        session, [traces[item.app_id].feature_hash for item in issued]
    )
    public = {item.app_id: item for item in stored.run.items}
    return [
        dict(
            app_id=item.app_id,
            name=public[item.app_id].name,
            cover_url=public[item.app_id].cover_url
            or (
                f"https://cdn.akamai.steamstatic.com/steam/apps/{item.app_id}/header.jpg"
                if item.app_id > 0
                else None
            ),
            catalog_id=public[item.app_id].catalog_id,
            platforms=public[item.app_id].platforms,
            store_links=public[item.app_id].store_links,
            steam_app_id=public[item.app_id].steam_app_id,
            score=item.score,
            reasons=list(item.reasons),
            hltb_main_hours=features[traces[item.app_id].feature_hash].hltb_main_hours,
            tags=[tag for tag, _ in features[traces[item.app_id].feature_hash].tags][:5],
            explanation=TypeAdapter(type(item)).dump_python(item, mode="json")["explanation"],
        )
        for item in issued
    ]


async def decision_report(
    session: AsyncSession, steam_id: int, stored: StoredContent, *, limit_per_section: int
) -> DecisionReport:
    issued = project_items(stored.generated, limit=24)
    public = {item.app_id: item for item in stored.run.items}
    grouped: dict[Verdict, list[DecisionItemOut]] = {}
    # Legacy confidence is an evidence-strength compatibility label, never score-derived.
    strength = {
        "supported": Confidence.HIGH,
        "limited": Confidence.MEDIUM,
        "unknown": Confidence.LOW,
    }
    for item in issued:
        if item.verdict is None:
            from hyperion.recommendation_runs.repository import ContractError

            raise ContractError("issued verdict missing")
        verdict = Verdict(item.verdict)
        group = grouped.setdefault(verdict, [])
        if len(group) >= limit_per_section:
            continue
        group.append(
            DecisionItemOut(
                app_id=item.app_id,
                name=public[item.app_id].name,
                cover_url=public[item.app_id].cover_url
                or (
                    f"https://cdn.akamai.steamstatic.com/steam/apps/{item.app_id}/header.jpg"
                    if item.app_id > 0
                    else None
                ),
                catalog_id=public[item.app_id].catalog_id,
                platforms=public[item.app_id].platforms,
                store_links=public[item.app_id].store_links,
                steam_app_id=public[item.app_id].steam_app_id,
                score=item.score,
                verdict=verdict,
                confidence=strength.get(str(item.explanation.get("strength")), Confidence.LOW),
                why_this_fits=item.shown_reason,
                risk=None,
                best_time_to_play=None,
                evidence_tags=list(item.reasons),
                source_mode=stored.run.mode,
                rank=item.rank,
            )
        )
    return DecisionReport(
        steam_id=steam_id,
        source_mode=stored.run.mode,
        sections=[
            DecisionSectionOut(
                verdict=verdict,
                label="Saved evidence-based choices",
                description=(
                    "Read the saved reasons. Price and availability are unknown; "
                    "check the linked store."
                ),
                items=items,
            )
            for verdict, items in grouped.items()
        ],
        items=[item for items in grouped.values() for item in items],
        notes=stored.run.notes,
    )


async def saved_selection(
    session: AsyncSession,
    steam_id: int,
    run_id: UUID,
    *,
    expected_auth_generation: UUID,
    mode: str,
    scope: Scope,
) -> StoredContent:
    """Trusted local read; the caller must capture incarnation before asynchronous work.

    Session IDs are irrelevant here: saved_content validates SQL incarnation and
    the erasure journal. HTTP callers continue to obtain CurrentUser from auth.
    """
    from hyperion.recommendation_runs.application import saved_content

    stored = await saved_content(
        session, CurrentUser(steam_id, "trusted-local", expected_auth_generation), run_id
    )
    if stored.run.mode != mode or stored.run.scope != scope:
        raise ValueError("Requested mode/scope differs from saved selection")
    return stored
