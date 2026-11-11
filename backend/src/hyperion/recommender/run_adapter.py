"""Canonical generator and immutable projections shared by SQL and frozen evaluation.

D3 alone owns captured inputs, account fences, persistence and successful quota.
R4 owns reason/classification facts. No profile loader or rebuilding lives here.
"""

from collections import Counter
from collections.abc import Mapping

from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.decision.evidence_rules import (
    DecisionEvidence,
    classify_evidence,
    native_citations,
    render_reason,
    resolve_reason_refs,
)
from hyperion.evidence import EvidenceRef
from hyperion.recommender.channels import (
    CandidateRepository,
    ChannelCoverage,
    RetrievalDiagnostics,
    RetrievalResult,
    retrieve_candidates_detailed,
    retrieve_from_repository,
)
from hyperion.recommender.contracts import (
    Candidate,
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
    trace: CandidateTrace,
    rank: int,
    inputs: RankingInputs,
    request: RunRequest,
    candidate: Candidate | None,
    tag_idf: Mapping[str, float] | None = None,
) -> GeneratedItem:
    refs = resolve_reason_refs(trace, inputs, candidate, tag_idf=tag_idf)
    state = inputs.game_states.get(trace.app_id)
    assessment = classify_evidence(
        DecisionEvidence(
            trace.pool,
            state.status if state else None,
            bool(refs),
            refs,
            None,
            state.excluded if state else False,
            state.enjoyment if state else None,
        )
    )
    reason = render_reason(refs)
    reasons: tuple[str, ...] = (reason,)
    if state and state.status in {"playing", "paused", "dropped"}:
        reasons += (f"You reported this game as {state.status}; it remains available to resume.",)
    selected_refs = refs + tuple(e for e in trace.evidence_refs if e.kind == "catalog_capability")
    if state and state.status in {"playing", "paused", "dropped"}:
        selected_refs += (
            EvidenceRef(
                f"state:{trace.app_id}:{state.revision}",
                "user_report",
                "user_report",
                (trace.app_id,),
                None,
                1,
                None,
                "limited",
                {"status": state.status, "revision": state.revision},
            ),
        )
    native_count = len({str(s["source_id"]) for e in refs for s in native_citations(e)})
    explanation: dict[str, object] = {
        "schema_version": EVIDENCE_POLICY_VERSION,
        "strength": assessment.evidence_strength,
        "reason_codes": assessment.reason_codes,
        "evidence_ids": tuple(e.evidence_id for e in selected_refs),
        "facts": tuple(_FACT.dump_python(e, mode="json", warnings="error") for e in selected_refs),
        "sample_size": max((e.sample_size for e in refs), default=0),
        # A declared favourite is a source the owner named, never an observed (played) title.
        "source_count": len({app for e in refs for app in e.app_ids})
        + native_count
        + sum(
            e.kind == "explicit_interest" or (e.kind == "declared_favourite" and not e.app_ids)
            for e in refs
        ),
        "observed_title_count": len(
            {app for e in refs if e.kind != "declared_favourite" for app in e.app_ids}
        )
        + native_count,
        "coverage_numerator": None,
        "coverage_denominator": None,
        "coverage": None,
        "risk": None,
        "best_time_to_play": None,
        "external_action": "View on PlayStation" if trace.app_id < 0 else "Check on Steam",
        "library_sources": tuple(
            platform
            for platform, present in (
                ("steam", trace.app_id in (inputs.current_owned_app_ids or ())),
                ("playstation", trace.app_id in inputs.playstation_app_ids),
                ("xbox", trace.app_id in inputs.xbox_app_ids),
            )
            if present
        ),
        "playstation_basis": "played_history"
        if trace.app_id in inputs.playstation_app_ids
        else None,
        "actionable": assessment.actionable,
        "limitations": (
            "Relative ordering is not confidence or a probability of enjoyment.",
            "Session duration and energy suitability are not assessed.",
            "Price, current access and device suitability are unknown; check the linked store.",
        )
        + (
            (
                "A matching title appears in connected history, but its platform "
                "or release could not be confirmed.",
            )
            if trace.pool == "unknown" and trace.app_id in inputs.uncertain_app_ids
            else ()
        ),
    }
    if state:
        explanation["reported_state"] = {
            "status": state.status,
            "enjoyment": state.enjoyment,
            "source": state.source,
            "revision": state.revision,
        }
    section = "Worth exploring"
    if trace.pool == "owned":
        section = (
            "Play next from your backlog"
            if assessment.evidence_strength == "supported"
            else "Explore your backlog"
        )
    elif trace.pool == "unowned":
        section = "Wishlist for later"
    return GeneratedItem(
        trace.app_id,
        rank,
        trace.adjusted_score,
        assessment.verdict.value,
        reason,
        reasons,
        explanation,
        trace.pool,
        section,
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
    candidates: tuple[Candidate, ...] = (),
    tag_idf: Mapping[str, float] | None = None,
) -> GeneratedRun:
    """Bound canonical presentation without recomputing any scores or evidence.

    `tag_idf` only chooses which shared property a reason names; it never reorders.
    """
    by_id = {candidate.app_id: candidate for candidate in candidates}
    counts: Counter[str] = Counter()
    items: list[GeneratedItem] = []
    for trace in traces:
        if not trace.eligible or counts[trace.pool] >= 12 or len(items) >= 24:
            continue
        item = _item(trace, len(items) + 1, inputs, request, by_id.get(trace.app_id), tag_idf)
        if item.explanation["actionable"] is not True:
            continue
        items.append(item)
        counts[trace.pool] += 1
    exclusions = Counter(code for trace in traces for code in trace.exclusion_codes)
    if request.force_refresh and any(
        item.app_id in inputs.previous_suggested_app_ids for item in items[:3]
    ):
        notes += ("refresh_limited_alternatives",)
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
    return _generate_from_retrieval(detailed, request, inputs)


async def generate_ranked_run_from_repository(
    repository: CandidateRepository,
    steam_id: int,
    request: RunRequest,
    inputs: RankingInputs,
    *,
    expected_encoder_version: str | None,
    tag_idf: Mapping[str, float] | None = None,
) -> GeneratedRun:
    """Offline port into the same retrieval/policy/reason path; no input capture here.

    `tag_idf` is the frozen catalog's IDF; SQL generation reads the live catalog's.
    """
    if inputs.profile_snapshot.profile.steam_id != steam_id:
        raise ValueError("Captured profile owner mismatch")
    detailed = await retrieve_from_repository(
        repository,
        inputs,
        request,
        expected_encoder_version=expected_encoder_version,
        tag_idf=tag_idf,
    )
    return _generate_from_retrieval(detailed, request, inputs)


def _generate_from_retrieval(
    detailed: RetrievalResult,
    request: RunRequest,
    inputs: RankingInputs,
) -> GeneratedRun:
    traces = rank_candidates(
        detailed.candidates, inputs, request, PilotFlags(), affinity=detailed.affinity
    )
    return build_generated_run(
        traces,
        inputs,
        request,
        notes=detailed.notes,
        sampling_seed=detailed.sampling_seed,
        candidates=detailed.candidates,
        tag_idf=detailed.tag_idf,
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
