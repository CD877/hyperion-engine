"""Private-release narration boundary; no provider calls before trusted lookup.

D3 must resolve the authenticated saved run/item before enabling narration or
replacing the legacy HTTP handler. Neither its caller-supplied prose nor profile
traits are accepted by this projection. This module never enables that handler.
"""

from collections.abc import Mapping

from pydantic import TypeAdapter, ValidationError

from hyperion.decision.evidence_rules import DecisionEvidence, classify_evidence
from hyperion.evidence import EvidenceRef
from hyperion.narrator.caller import NarratorUnavailableError
from hyperion.recommender.contracts import GeneratedItem

_REF = TypeAdapter(EvidenceRef)


def canonical_narrator_evidence(item: GeneratedItem) -> dict[str, object]:
    """Allowlist typed canonical facts; never pass scores, traits or free prose."""
    facts = item.explanation.get("facts", ())
    refs: list[EvidenceRef] = []
    if isinstance(facts, tuple):
        for fact in facts:
            if not isinstance(fact, Mapping):
                continue
            try:
                ref = _REF.validate_python(fact)
            except ValidationError:
                continue
            if ref.kind in {"explicit_interest", "played_tag_overlap", "aggregate_similarity"}:
                refs.append(ref)
    assessment = classify_evidence(DecisionEvidence(item.pool, None, bool(refs), tuple(refs), None))
    return {
        "app_id": item.app_id,
        "ownership": item.pool,
        "strength": assessment.evidence_strength,
        "evidence": tuple(
            {
                "kind": ref.kind,
                "source": ref.source,
                "app_ids": ref.app_ids,
                "facet": ref.detail.get("facet"),
                "evidence_id": ref.evidence_id,
            }
            for ref in refs
            if ref.kind in assessment.reason_codes
        ),
    }


async def narrate_saved_item(item: GeneratedItem) -> str:
    """Fail closed until D3's authenticated persisted-item lookup is wired."""
    raise NarratorUnavailableError("Narration disabled pending trusted saved-item lookup.")
