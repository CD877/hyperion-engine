"""Real canonical generator and pure saved-run projections, deliberately unactivated.

D3 owns captured inputs, identity/transactions/quota; no loader or profile rebuild
lives here. R4 will enrich this conservative sole reason/classification path
before legacy callers are activated through the saved-run service.
"""

from collections import Counter
from collections.abc import Mapping

from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.evidence import EvidenceRef
from hyperion.recommender.channels import (
    ChannelCoverage,
    RetrievalDiagnostics,
    retrieve_candidates_detailed,
)
from hyperion.recommender.contracts import (
    CandidateTrace,
    ContextAssessment,
    GeneratedItem,
    GeneratedRun,
    PilotFlags,
    RankingInputs,
    RunRequest,
)
from hyperion.recommender.pipeline import rank_candidates
from hyperion.recommender.version import EVIDENCE_POLICY_VERSION

_FACT = TypeAdapter(EvidenceRef)


def context_assessments(
    trace: CandidateTrace | None, request: RunRequest
) -> tuple[ContextAssessment, ...]:
    """No duration/energy proxy. Social conflicts need explicit verified capability."""
    conflicts = (
        tuple(
            e.evidence_id
            for e in trace.evidence_refs
            if e.kind == "catalog_capability"
            and e.source == "catalog"
            and e.strength == "supported"
            and e.app_ids == (trace.app_id,)
            and e.detail.get("verified") is True
            and e.detail.get("capability") == "multiplayer_only"
        )
        if trace and request.context.social == "solo"
        else ()
    )
    return (
        ContextAssessment(
            "available_minutes",
            request.context.available_minutes,
            "not_assessed",
            (
                "Measured session-duration attributes are unavailable; "
                "campaign length does not assess session suitability."
            ),
            (),
        ),
        ContextAssessment(
            "energy",
            request.context.energy,
            "not_assessed",
            "Measured energy-demand attributes are unavailable.",
            (),
        ),
        ContextAssessment(
            "social",
            request.context.social,
            "conflict" if conflicts else "not_assessed",
            "Verified multiplayer-only capability conflicts with the solo request."
            if conflicts
            else "Verified capability evidence is insufficient to assess this request.",
            conflicts,
        ),
        ContextAssessment(
            "discovery",
            request.context.discovery,
            "assessed",
            "Applied versioned retrieval channel quotas.",
            (),
        ),
    )


def _item(
    trace: CandidateTrace, rank: int, inputs: RankingInputs, request: RunRequest
) -> GeneratedItem:
    observed_refs = tuple(e for e in trace.evidence_refs if e.kind == "observed_affinity")
    observed = bool(observed_refs)
    overlap_supported = any(
        isinstance(count, int) and count > 0
        for count in (e.detail.get("overlap_supporting_app_count") for e in observed_refs)
    )
    vector_supported = any(
        e.detail.get("basis") == "aggregate_anchor_support" for e in observed_refs
    )
    declared = any(
        e.kind == "explicit_preferences" and e.detail.get("has_interest") is True
        for e in trace.evidence_refs
    )
    if declared:
        reason = "Matches a declared facet interest."
    elif overlap_supported:
        reason = "Shares catalog tags or facets with retained positive-play evidence."
    elif vector_supported:
        reason = "Catalog similarity to an aggregate of retained positive-play evidence."
    else:
        reason = "Limited evidence: available catalog candidate."
    state = inputs.game_states.get(trace.app_id)
    reasons: tuple[str, ...] = (reason,)
    if state and state.status in {"playing", "paused", "dropped"}:
        reasons += (f"You reported this game as {state.status}; it remains available to resume.",)
    selected_kinds = {
        "explicit_preferences"
        if declared
        else "observed_affinity"
        if observed
        else "catalog_candidate",
        "catalog_capability",
    }
    selected_refs = tuple(e for e in trace.evidence_refs if e.kind in selected_kinds)
    evidence = tuple(_FACT.dump_python(e, mode="json", warnings="error") for e in selected_refs)
    explanation: dict[str, object] = {
        "schema_version": EVIDENCE_POLICY_VERSION,
        "strength": "limited" if observed or declared else "unknown",
        "evidence_ids": tuple(e.evidence_id for e in selected_refs),
        "facts": evidence,
        "limitations": (
            "Relative ordering is not confidence or a probability of enjoyment.",
            "Session duration and energy suitability are not assessed.",
        ),
    }
    if state:
        explanation["reported_state"] = {
            "status": state.status,
            "enjoyment": state.enjoyment,
            "source": state.source,
            "revision": state.revision,
        }
    return GeneratedItem(
        trace.app_id,
        rank,
        trace.adjusted_score,
        None,
        reason,
        reasons,
        explanation,
        trace.pool,
        trace.pool,
        context_assessments(trace, request),
    )


def build_generated_run(
    traces: tuple[CandidateTrace, ...],
    inputs: RankingInputs,
    request: RunRequest,
    *,
    notes: tuple[str, ...],
    sampling_seed: str,
    retrieval_metadata: Mapping[str, object] | None = None,
) -> GeneratedRun:
    """Bound canonical presentation without recomputing any scores or evidence."""
    counts: Counter[str] = Counter()
    items: list[GeneratedItem] = []
    for trace in traces:
        if not trace.eligible or counts[trace.pool] >= 12 or len(items) >= 24:
            continue
        items.append(_item(trace, len(items) + 1, inputs, request))
        counts[trace.pool] += 1
    exclusions = Counter(code for trace in traces for code in trace.exclusion_codes)
    assessments = list(context_assessments(None, request))
    conflicts = tuple(
        a
        for item in items
        for a in item.context_assessments
        if a.field == "social" and a.status == "conflict"
    )
    if conflicts:
        assessments[2] = ContextAssessment(
            "social",
            request.context.social,
            "conflict",
            "At least one retained item conflicts with the requested social context.",
            tuple(sorted({e for a in conflicts for e in a.evidence_ids})),
        )
    return GeneratedRun(
        tuple(items),
        traces,
        EVIDENCE_POLICY_VERSION,
        dict(exclusions),
        notes,
        items[0].app_id if items else None,
        tuple(i.app_id for i in items[1:3]),
        tuple(i.app_id for i in items if i.pool == "owned"),
        tuple(i.app_id for i in items if i.pool == "unowned"),
        tuple(assessments),
        sampling_seed,
        tuple(i.app_id for i in items if i.pool == "unknown"),
        retrieval_metadata or {},
    )


def project_items(run: GeneratedRun, *, limit: int) -> tuple[GeneratedItem, ...]:
    """Compatibility surfaces share issued facts; their display limit is local."""
    if not 0 <= limit <= 24:
        raise ValueError("Display limit must be between 0 and 24")
    return run.items[:limit]


def project_choices(
    run: GeneratedRun, *, dismissed_app_ids: frozenset[int] = frozenset()
) -> tuple[int | None, tuple[int, ...]]:
    """this_run hides choices from retained items without rewriting issued evidence."""
    available = [item.app_id for item in run.items if item.app_id not in dismissed_app_ids]
    return (available[0] if available else None, tuple(available[1:3]))


async def generate_ranked_run(
    session: AsyncSession, steam_id: int, request: RunRequest, inputs: RankingInputs
) -> GeneratedRun:
    """Consume the captured incarnation unchanged; all private writes belong to D3."""
    if inputs.profile_snapshot.profile.steam_id != steam_id:
        raise ValueError("Captured profile owner mismatch")
    detailed = await retrieve_candidates_detailed(session, inputs, request)
    traces = rank_candidates(
        detailed.candidates, inputs, request, PilotFlags(), affinity=detailed.affinity
    )
    return build_generated_run(
        traces,
        inputs,
        request,
        notes=detailed.notes,
        sampling_seed=detailed.sampling_seed,
        retrieval_metadata={
            "effective_quotas": dict(detailed.effective_quotas),
            "coverage": {
                channel: TypeAdapter(ChannelCoverage).dump_python(value, mode="json")
                for channel, value in detailed.coverage.items()
            },
            "diagnostics": TypeAdapter(RetrievalDiagnostics).dump_python(
                detailed.diagnostics, mode="json"
            ),
        },
    )
