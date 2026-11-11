"""Frozen producer types. No database, HTTP, provider, or policy execution.

Unowned means absent from the latest complete unfiltered imported library,
not proof of no license/access. Public label: "Not in imported library".
Candidate vectors are transient; persisted traces reference catalog_features.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Literal
from uuid import UUID

from hyperion.evidence import CompletionSignal as CompletionSignal
from hyperion.evidence import EvidenceRef as EvidenceRef
from hyperion.evidence import Ownership as Ownership
from hyperion.evidence import Strength as Strength
from hyperion.favourites.contracts import DeclaredFavourite
from hyperion.immutable import ImmutableMapping, freeze_mapping
from hyperion.preferences.contracts import AvailableMinutes, PreferencesOut, UserGameState
from hyperion.profile.contracts import ProfileSnapshot

Mode = Literal["similar", "playstyle", "mood"]
Scope = Literal["library", "discovery", "either"]
Channel = Literal["familiar", "recent", "compatible", "interest", "explore", "backlog"]


@dataclass(frozen=True)
class PilotFlags:
    achievement_semantics: bool = False
    series_intelligence: bool = False


@dataclass(frozen=True)
class RunContext:
    available_minutes: AvailableMinutes | None = None
    energy: Literal["low", "medium", "high", "any"] = "any"
    social: Literal["solo", "coop", "competitive", "any"] = "any"
    discovery: Literal["familiar", "balanced", "adventurous"] = "balanced"
    platform: Literal["all", "playstation", "pc"] = "all"


@dataclass(frozen=True)
class RunRequest:
    request_id: UUID
    mode: Mode
    context: RunContext
    as_of: datetime
    force_refresh: bool = False
    scope: Scope = "library"

    def __post_init__(self) -> None:
        if self.as_of.utcoffset() != timedelta(0):
            raise ValueError("as_of must be timezone-aware UTC")


@dataclass(frozen=True)
class ContextAssessment:
    field: Literal["available_minutes", "energy", "social", "discovery"]
    requested_value: str | int | None
    status: Literal["assessed", "not_assessed", "conflict"]
    reason: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class Candidate:
    app_id: int
    name: str
    embedding: tuple[float, ...]
    tags: tuple[str, ...]
    facets: tuple[str, ...]
    reviews: int
    positive_ratio: float | None
    hltb_main_hours: float | None
    ownership: Ownership
    channels: tuple[Channel, ...]
    feature_hash: str
    evidence: tuple[EvidenceRef, ...] = ()
    catalog_id: str | None = None
    platforms: tuple[str, ...] = ()


@dataclass(frozen=True)
class RankingInputs:
    auth_generation: UUID
    profile_snapshot: ProfileSnapshot
    preferences: PreferencesOut
    game_states: ImmutableMapping[int, UserGameState]
    catalog_version: str
    prefs_revision: int
    state_revision: int
    feedback_revision: int
    active_dismissed_app_ids: frozenset[int]
    active_dismissal_digest: str
    library_synced_at: datetime | None
    achievement_synced_at: datetime | None
    current_owned_app_ids: frozenset[int] | None
    playstation_app_ids: frozenset[int] = frozenset()
    previous_suggested_app_ids: frozenset[int] = frozenset()
    uncertain_app_ids: frozenset[int] = frozenset()
    xbox_app_ids: frozenset[int] = frozenset()
    # Edition-insensitive keys of every owned or played title on any platform.
    played_edition_keys: frozenset[str] = frozenset()
    # Cited completion records per catalog game, strongest first (profile.completion).
    completions: ImmutableMapping[int, tuple[CompletionSignal, ...]] = field(default_factory=dict)
    # Games the owner declared as favourites, earliest declaration first (spec §7.6).
    favourites: tuple[DeclaredFavourite, ...] = ()

    @property
    def library_app_ids(self) -> frozenset[int]:
        """Positive library/history evidence; absence remains independently unknown."""
        return (
            (self.current_owned_app_ids or frozenset())
            | self.playstation_app_ids
            | self.xbox_app_ids
        )

    def __post_init__(self) -> None:
        # UserGameState is frozen and contains scalar values only.
        object.__setattr__(self, "game_states", MappingProxyType(dict(self.game_states)))
        object.__setattr__(self, "completions", MappingProxyType(dict(self.completions)))


@dataclass(frozen=True)
class CandidateTrace:
    app_id: int
    pool: Ownership
    channel_ids: tuple[Channel, ...]
    eligible: bool
    exclusion_codes: tuple[str, ...]
    base_score: float
    adjusted_score: float
    selection_score: float
    adjustments: tuple[ImmutableMapping[str, object], ...]
    evidence_refs: tuple[EvidenceRef, ...]
    features: ImmutableMapping[str, float | None]
    feature_hash: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "adjustments", tuple(freeze_mapping(item) for item in self.adjustments)
        )
        object.__setattr__(self, "features", freeze_mapping(self.features))


@dataclass(frozen=True)
class GeneratedItem:
    app_id: int
    rank: int
    score: float
    verdict: str | None
    shown_reason: str
    reasons: tuple[str, ...]
    explanation: ImmutableMapping[str, object]
    pool: Ownership
    section: str | None
    context_assessments: tuple[ContextAssessment, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "explanation", freeze_mapping(self.explanation))


@dataclass(frozen=True)
class GeneratedRun:
    items: tuple[GeneratedItem, ...]
    candidate_snapshot: tuple[CandidateTrace, ...]
    policy_version: str
    exclusions_summary: ImmutableMapping[str, int]
    notes: tuple[str, ...]
    lead_app_id: int | None
    alternative_app_ids: tuple[int, ...]
    owned_app_ids: tuple[int, ...]
    discovery_app_ids: tuple[int, ...]
    context_assessments: tuple[ContextAssessment, ...]
    sampling_seed: str
    unknown_app_ids: tuple[int, ...] = ()
    retrieval_metadata: ImmutableMapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "exclusions_summary", freeze_mapping(self.exclusions_summary))
        object.__setattr__(self, "retrieval_metadata", freeze_mapping(self.retrieval_metadata))
        ids = {item.app_id for item in self.items}
        if len(ids) != len(self.items) or len(ids) > 24 or len(self.candidate_snapshot) > 300:
            raise ValueError("Run must have <=24 unique items and <=300 candidate traces")
        references = (
            *self.alternative_app_ids,
            *self.owned_app_ids,
            *self.discovery_app_ids,
            *self.unknown_app_ids,
        )
        if self.lead_app_id is not None:
            references += (self.lead_app_id,)
        if not set(references) <= ids:
            raise ValueError("Every display reference must name an item")
        if (
            len(self.alternative_app_ids) > 2
            or max(len(self.owned_app_ids), len(self.discovery_app_ids), len(self.unknown_app_ids))
            > 12
        ):
            raise ValueError("Display group exceeds contract bound")
        by_id = {item.app_id: item.pool for item in self.items}
        for pool, group in (
            ("owned", self.owned_app_ids),
            ("unowned", self.discovery_app_ids),
            ("unknown", self.unknown_app_ids),
        ):
            if len(group) != len(set(group)) or any(by_id[app_id] != pool for app_id in group):
                raise ValueError("Display group ownership mismatch")


@dataclass(frozen=True)
class GenerationKey:
    """D3 claims this key before expensive work; feedback is audit-only.

    Forced calls set forced_request_id. Lease token fences renewal/finalization;
    lease expiry permits recovery. Waiting/busy responses never charge quota.
    """

    auth_generation: UUID
    profile_version: str
    catalog_version: str
    builder_version: str
    policy_version: str
    preferences_revision: int
    state_revision: int
    active_dismissal_digest: str
    as_of_day: str
    mode: Mode
    scope: Scope
    context: RunContext
    forced_request_id: UUID | None = None

    @property
    def normalized_key(self) -> str:
        payload = asdict(self)
        if self.context.platform == "all":
            payload["context"].pop("platform")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class GenerationClaim:
    claim_id: UUID
    auth_generation: UUID
    normalized_key: str
    lease_token: UUID
    lease_until: datetime
    attempt_count: int
