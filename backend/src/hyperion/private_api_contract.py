"""Private API v1 producer schemas and deterministic sanitized examples.

The identity, profile, sync, saved-run, event and privacy producers are implemented;
consumers must not treat fixture availability as endpoint availability.
Run quota/freshness are live envelopes, never immutable run content.
Generate with python -m hyperion.private_api_contract --output PATH.
Canonical PATH: ../docs/contracts/fixtures/private-api-v1.json.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Self, cast, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from hyperion.catalog.feature_contracts import StoreLink
from hyperion.catalog.identity_contracts import (
    CatalogIdentityOut,
    ProviderReferenceOut,
    ReleaseIdentityOut,
)
from hyperion.evidence import Ownership
from hyperion.preferences.contracts import PreferencesOut, UserGameState
from hyperion.profile.evidence import profile_evidence_out
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.contracts import ContextAssessment, Mode, RunContext, Scope


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


# A legacy compatibility key in decimal form: nonzero, no leading zeros.
CatalogKey = Annotated[str, Field(pattern=r"^-?[1-9][0-9]{0,15}$")]


class PrivacyExportHeader(Contract):
    schema_version: Literal[1] = 1
    steam_id: str = Field(pattern=r"^[0-9]+$")
    exported_at: datetime


class IdentityOut(Contract):
    steam_id: str = Field(pattern=r"^[0-9]+$")
    account_incarnation: UUID


SyncStatus = Literal[
    "never_synced", "queued", "running", "succeeded", "partial", "blocked", "failed"
]
SyncStage = Literal["library", "recent", "achievements", "profile"]
SyncError = Literal[
    "private_or_unavailable",
    "malformed_response",
    "provider_rate_limited",
    "provider_unavailable",
    "credentials_unavailable",
    "worker_lease_expired",
    "profile_build_failed",
]


class VersionsOut(Contract):
    ingestion_revision: int = 0
    preferences_revision: int = 0
    declared_input_revision: int = 0
    state_revision: int = 0
    feedback_revision: int = 0
    catalog_version: str = "1"
    profile_version: str | None = None
    builder_version: str | None = None
    policy_version: str | None = None


class StageOut(Contract):
    status: Literal["not_started", "running", "succeeded", "partial", "blocked", "failed"] = (
        "not_started"
    )
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    error_code: SyncError | None = None
    completed_count: int = Field(default=0, ge=0)
    total_count: int = Field(default=0, ge=0)


class SyncStatusOut(Contract):
    status: SyncStatus
    job_id: UUID | None = None
    requested_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    next_retry_at: datetime | None = None
    last_success_at: datetime | None = None
    stages: dict[SyncStage, StageOut]
    profile_version: str | None = None
    versions: VersionsOut
    freshness: Literal["missing", "fresh", "stale", "partial"]


class ProfileOut(Contract):
    steam_id: str = Field(pattern=r"^[0-9]+$")
    computed_at: datetime
    profile_version: str
    freshness: Literal["missing", "fresh", "stale", "partial"]
    evidence: dict[str, object]


class SyncCreate(Contract):
    request_id: UUID


class SyncAccepted(Contract):
    job_id: UUID
    status: SyncStatus
    coalesced: bool


class PrivateAccessError(Contract):
    code: Literal["account_context_required", "account_context_changed", "csrf_failed"]


class RevisionConflict(Contract):
    code: Literal["revision_conflict"] = "revision_conflict"
    current_revision: int


class RunCreate(Contract):
    request_id: UUID
    mode: Mode
    context: RunContext = Field(default_factory=RunContext)
    scope: Scope = "library"
    force_refresh: bool = False


class ItemOut(Contract):
    catalog_id: str | None = None
    platforms: list[str] = Field(default_factory=list)
    store_links: list[StoreLink] = Field(default_factory=list)
    cover_url: str | None = None
    steam_app_id: int | None = None
    impression_id: UUID
    app_id: int
    name: str
    rank: int
    pool: Ownership
    ownership_label: str
    verdict: str | None
    shown_reason: str
    reasons: list[str]
    explanation: dict[str, object]
    section: str | None
    context_assessments: tuple[ContextAssessment, ...]


class RunOut(Contract):
    run_id: UUID
    created_at: datetime
    as_of: datetime
    mode: Mode
    scope: Scope
    context: RunContext
    versions: VersionsOut
    items: list[ItemOut]
    lead: ItemOut | None
    alternatives: list[ItemOut]
    owned: list[ItemOut]
    discovery: list[ItemOut]
    unknown: list[ItemOut]
    notes: list[str]
    context_assessments: tuple[ContextAssessment, ...]


class QuotaOut(Contract):
    # When true, allowance/reset fields describe the inactive base daily policy.
    unlimited: bool = False
    limit: int = Field(ge=0)
    used: int = Field(ge=0)
    remaining: int = Field(ge=0)
    resets_at: datetime


class RunFreshnessOut(Contract):
    matches_current_inputs: bool
    stale_reasons: list[
        Literal[
            "account_changed",
            "profile_changed",
            "catalog_changed",
            "policy_changed",
            "preferences_changed",
            "game_state_changed",
            "as_of_day_changed",
            "dismissal_changed",
        ]
    ]


class QuickCheckOut(Contract):
    """A game to ask about, never a judgement of it: the answer is the user's testimony."""

    app_id: int
    name: str
    hours: float = Field(gt=0)


class RunEnvelope(Contract):
    run: RunOut
    quota: QuotaOut
    freshness: RunFreshnessOut
    # Live display lookup for evidence-cited source titles (decimal app_id keys),
    # resolved from immutable catalog features at read time. Like quota/freshness
    # it is never immutable run content; missing entries mean no verified title.
    cited_titles: dict[str, str] = Field(default_factory=dict)
    # Live Hyperion identities of the issued items, keyed by decimal legacy app_id.
    # Resolved at read time like cited_titles and never stored in run content;
    # older responses omit it and a missing entry means no assigned identity.
    catalog_identities: dict[CatalogKey, CatalogIdentityOut] = Field(default_factory=dict)
    # Up to three games to ask the user about (little play, long idle). Chosen at read time
    # from the profile snapshot and the current game states, never stored in run content,
    # and never an input to ranking. Older responses omit it.
    quick_check: list[QuickCheckOut] = Field(default_factory=list)


class QuotaExceeded(Contract):
    code: Literal["daily_refresh_quota_exceeded"] = "daily_refresh_quota_exceeded"
    quota: QuotaOut
    retry_after_seconds: int = Field(ge=0)


class NoEligibleCandidates(Contract):
    code: Literal["no_eligible_candidates"] = "no_eligible_candidates"
    scope: Scope
    reason_code: Literal[
        "membership_unknown", "empty_library", "no_usable_evidence", "no_eligible_in_scope"
    ]
    reason: str
    suggested_scope: Scope | None


class GenerationBusy(Contract):
    code: Literal["generation_busy"] = "generation_busy"
    retryable: Literal[True] = True
    retry_after_seconds: int = Field(ge=1)


EventKind = Literal[
    "impression_visible",
    "why_opened",
    "store_opened",
    "dismissed",
    "intended_play",
    "intended_buy",
    "intended_wishlist",
    "started_reported",
    "enjoyed_reported",
    "returned_reported",
    "bought_reported",
    "wishlisted_reported",
]
DismissalReason = Literal[
    "not_tonight",
    "not_interested",
    "wrong_subgenre",
    "wrong_combat_style",
    "too_old",
    "already_known",
    "already_played_elsewhere",
    "other",
]


class EventCreate(Contract):
    event_id: UUID
    impression_id: UUID
    kind: EventKind
    note: str | None = Field(default=None, max_length=500)
    reason: DismissalReason | None = None
    scope: Literal["this_run", "until_tomorrow"] | None = None

    @model_validator(mode="after")
    def dismissal_fields(self) -> Self:
        if self.kind != "dismissed" and ({"reason", "scope"} & self.model_fields_set):
            raise ValueError("reason/scope are only allowed for dismissed")
        if self.kind == "dismissed" and self.scope is None:
            self.scope = "this_run"
        return self


class EventReceipt(Contract):
    event_id: UUID
    recorded_at: datetime
    expires_at: datetime | None


class ObservationOut(Contract):
    observation_id: UUID
    kind: Literal["playtime_increased", "ownership_first_seen"]
    source: Literal["steam_sync"] = "steam_sync"
    app_id: int
    before_value: int
    after_value: int
    observed_at: datetime


class EventOut(Contract):
    event_id: UUID
    run_id: UUID
    impression_id: UUID
    app_id: int
    kind: EventKind
    source: Literal["client_interaction", "user_report"]
    note: str | None
    reason: DismissalReason | None
    scope: Literal["this_run", "until_tomorrow"] | None
    recorded_at: datetime
    expires_at: datetime | None


class LinkedObservationOut(Contract):
    observation: ObservationOut
    source_job_id: UUID
    impression_id: UUID
    attribution_kind: Literal["temporal_association"] = "temporal_association"


class LegacyFeedbackOut(Contract):
    """Owner/app history only: no run or impression attribution exists."""

    id: int
    app_id: int | None
    igdb_game_id: int | None
    mode: str
    rank: int
    score: float
    verdict: str
    shown_reason: str
    user_action: str
    feedback_note: str | None
    feedback_reason: str | None
    created_at: datetime
    provenance: Literal["legacy_client_report"] = "legacy_client_report"
    verified: Literal[False] = False


class RunOutcomeSummary(Contract):
    run_id: UUID
    issued_count: int
    visible_count: int
    events: list[EventOut]
    intents: list[EventOut]
    reports: list[EventOut]
    interactions: list[EventOut]
    observations: list[LinkedObservationOut]
    this_run_dismissed_app_ids: list[int]
    legacy: list[LegacyFeedbackOut]


OWNERSHIP_LABELS = {
    "owned": "In imported library",
    "unowned": "Not in imported library",
    "unknown": "Library membership unknown",
}


def issued_ownership_label(pool: Ownership, explanation: Mapping[str, object]) -> str:
    """Historical items retain their issued labels; new items identify their source."""
    if "library_sources" not in explanation:
        return OWNERSHIP_LABELS[pool]
    sources = explanation.get("library_sources")
    sources = sources if isinstance(sources, (list, tuple)) else ()
    if pool == "owned":
        consoles = [
            name
            for key, name in (("playstation", "PlayStation"), ("xbox", "Xbox"))
            if key in sources
        ]
        if consoles:
            played = "Played on " + " and ".join(consoles)
            return f"Steam library · {played}" if "steam" in sources else played
        return "In Steam library" if "steam" in sources else "In connected library or history"
    if pool == "unowned":
        return "Not found in connected library or history"
    return OWNERSHIP_LABELS[pool]


def build_fixture() -> dict[str, object]:
    """Examples are synthetic, deterministic and serialized by owning DTOs."""
    now = datetime(2026, 10, 15, 12, tzinfo=UTC)

    def uid(n: int) -> UUID:
        return UUID(int=n)

    def dump(value: BaseModel) -> dict[str, object]:
        return value.model_dump(mode="json")

    stages = {stage: StageOut() for stage in get_args(SyncStage)}
    sync = SyncStatusOut(
        status="never_synced", stages=stages, versions=VersionsOut(), freshness="missing"
    )
    assessment = ContextAssessment(
        "available_minutes", 30, "not_assessed", "Session fit is not currently assessed.", ()
    )
    item = ItemOut(
        impression_id=uid(3),
        app_id=10,
        name="Synthetic Example",
        rank=1,
        pool="owned",
        ownership_label=OWNERSHIP_LABELS["owned"],
        verdict=None,
        shown_reason="Matches your declared RPG interest.",
        reasons=["Declared interest"],
        explanation={"strength": "limited", "evidence_ids": ["preference:jrpg"]},
        section="owned",
        context_assessments=(assessment,),
    )
    run = RunOut(
        run_id=uid(2),
        created_at=now,
        as_of=now,
        mode="similar",
        scope="library",
        context=RunContext(available_minutes=30),
        versions=VersionsOut(
            profile_version="synthetic-profile-v1",
            builder_version="fixture-builder-v1",
            policy_version="fixture-policy-v1",
        ),
        items=[item],
        lead=item,
        alternatives=[],
        owned=[item],
        discovery=[],
        unknown=[],
        notes=["Limited evidence; session length and energy fit are not assessed."],
        context_assessments=(assessment,),
    )
    quota = QuotaOut(limit=3, used=1, remaining=2, resets_at=datetime(2026, 10, 16, tzinfo=UTC))
    receipt = EventReceipt(event_id=uid(4), recorded_at=now, expires_at=None)
    events = []
    for number, kind in enumerate(get_args(EventKind), 10):
        request = EventCreate(event_id=uid(number), impression_id=uid(3), kind=kind)
        source = (
            "client_interaction"
            if kind in {"impression_visible", "why_opened", "store_opened", "dismissed"}
            else "user_report"
        )
        events.append(
            {
                "request": request.model_dump(mode="json", exclude_unset=True),
                "source": source,
                "receipt": dump(receipt.model_copy(update={"event_id": uid(number)})),
            }
        )
    sync_examples = {}
    for status in get_args(SyncStatus):
        if status == "never_synced":
            example = sync
        else:
            stage_status = "not_started" if status == "queued" else status
            changed = StageOut(
                status=cast(
                    Literal["not_started", "running", "succeeded", "partial", "blocked", "failed"],
                    stage_status,
                ),
                last_attempt_at=None if status == "queued" else now,
                last_success_at=now if status == "succeeded" else None,
                error_code="private_or_unavailable" if status == "blocked" else None,
            )
            succeeded = status == "succeeded"
            example = SyncStatusOut(
                status=status,
                job_id=uid(5),
                requested_at=now,
                started_at=None if status == "queued" else now,
                finished_at=now
                if status in {"succeeded", "partial", "blocked", "failed"}
                else None,
                last_success_at=now if succeeded else None,
                profile_version="synthetic-profile-v1" if succeeded else None,
                stages={stage: changed for stage in get_args(SyncStage)}
                if succeeded
                else {**stages, "library": changed},
                versions=VersionsOut(
                    profile_version="synthetic-profile-v1", builder_version="fixture-builder-v1"
                )
                if succeeded
                else VersionsOut(),
                freshness="fresh" if succeeded else "partial" if status == "partial" else "missing",
            )
        sync_examples[status] = dump(example)
    return {
        "contract_version": "private-api-v1",
        "route_status": {
            "identity": "implemented",
            "sync": "implemented",
            "profile": "implemented",
            "preferences": "contract_pending_D2",
            "game_state": "contract_pending_D2",
            "run": "implemented",
            "events": "implemented",
            "privacy": "implemented",
            "catalog_identity": "implemented",
        },
        "identity": dump(IdentityOut(steam_id="76561198000000001", account_incarnation=uid(1))),
        "sync_status": dump(sync),
        "sync_examples": sync_examples,
        "sync_request": dump(SyncCreate(request_id=uid(6))),
        "sync_accepted": dump(SyncAccepted(job_id=uid(5), status="queued", coalesced=False)),
        "profile": dump(
            ProfileOut(
                steam_id="76561198000000001",
                computed_at=now,
                profile_version="synthetic-profile-v1",
                freshness="partial",
                evidence=profile_evidence_out(
                    PlayerProfile(
                        steam_id=76561198000000001,
                        computed_at=now,
                        profile_schema_version="evidence-v1",
                    ),
                    "synthetic-profile-v1",
                ),
            )
        ),
        "preferences": TypeAdapter(PreferencesOut).dump_python(PreferencesOut(), mode="json"),
        "game_state": TypeAdapter(UserGameState).dump_python(UserGameState(10), mode="json"),
        "run_request": dump(RunCreate(request_id=uid(7), mode="similar")),
        "run": dump(
            RunEnvelope(
                run=run,
                quota=quota,
                freshness=RunFreshnessOut(matches_current_inputs=True, stale_reasons=[]),
            )
        ),
        "stale_freshness": dump(
            RunFreshnessOut(matches_current_inputs=False, stale_reasons=["game_state_changed"])
        ),
        "ownership_labels": OWNERSHIP_LABELS,
        "event_summary": dump(
            RunOutcomeSummary(
                run_id=uid(2),
                issued_count=1,
                visible_count=0,
                events=[],
                intents=[],
                reports=[],
                interactions=[],
                observations=[],
                this_run_dismissed_app_ids=[],
                legacy=[],
            )
        ),
        "event_receipt": dump(receipt),
        "event_examples": events,
        "observation_examples": [
            dump(
                ObservationOut(
                    observation_id=uid(50),
                    kind="playtime_increased",
                    app_id=10,
                    before_value=10,
                    after_value=40,
                    observed_at=now,
                )
            ),
            dump(
                ObservationOut(
                    observation_id=uid(51),
                    kind="ownership_first_seen",
                    app_id=20,
                    before_value=0,
                    after_value=1,
                    observed_at=now,
                )
            ),
        ],
        "privacy_export_header": dump(
            PrivacyExportHeader(steam_id="76561198000000001", exported_at=now)
        ),
        # GET /catalog/games/{hyperion_game_id}; also a run envelope's
        # catalog_identities value. Platform releases keep separate IDs.
        "catalog_identity": dump(
            CatalogIdentityOut(
                hyperion_game_id=f"hyp_g_{uid(60)}",
                releases=[
                    ReleaseIdentityOut(
                        hyperion_release_id=f"hyp_r_{uid(61)}",
                        name="Synthetic Example",
                        platforms=["PC"],
                        provider_references=[
                            ProviderReferenceOut(
                                provider="steam", namespace="app_id", external_id="10"
                            )
                        ],
                    ),
                    ReleaseIdentityOut(
                        hyperion_release_id=f"hyp_r_{uid(62)}",
                        name="Synthetic Example",
                        platforms=["PS5"],
                        provider_references=[
                            ProviderReferenceOut(
                                provider="playstation",
                                namespace="hyperion_catalog_alias",
                                external_id="playstation:synthetic-example",
                            )
                        ],
                    ),
                ],
                legacy_app_ids=[10],
            )
        ),
        "errors": {
            "invalid_hyperion_game_id": {"code": "invalid_hyperion_game_id"},
            "unknown_hyperion_game": {"code": "unknown_hyperion_game"},
            "privacy_unavailable": {"code": "privacy_unavailable"},
            "export_busy": {"code": "export_busy"},
            "account_context_required": dump(PrivateAccessError(code="account_context_required")),
            "account_context_changed": dump(PrivateAccessError(code="account_context_changed")),
            "csrf_failed": dump(PrivateAccessError(code="csrf_failed")),
            "revision_conflict": dump(RevisionConflict(current_revision=2)),
            "quota": dump(
                QuotaExceeded(
                    quota=quota.model_copy(update={"used": 3, "remaining": 0}),
                    retry_after_seconds=43200,
                )
            ),
            "generation_busy": dump(GenerationBusy(retry_after_seconds=2)),
            "no_eligible_candidates": dump(
                NoEligibleCandidates(
                    scope="library",
                    reason_code="membership_unknown",
                    reason="Library membership is unknown. Sync or explicitly explore with Either.",
                    suggested_scope="either",
                )
            ),
            "no_saved_run": {"code": "no_saved_run"},
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(build_fixture(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
