# Hyperion producer contracts index

Status: D1a/R2a producer foundation accepted after one fix round; implemented contracts/fixtures are indexed below, while explicitly pending services remain future work. Binding authority: [approved design](../../specs/2026-10-15-trustworthy-hyperion-design.md) as amended by [coordinator rulings A1–A9](execution-amendments.md), which prevail over conflicting older packet text. Recovery/state: [ledger](ledger.md).

| Contract | Sole producer / file | Shared JSON fixture | Consuming checks/tasks |
|---|---|---|---|
| Identity, sync status/freshness, profile projection | D1a/D1b: auth/deps.py CurrentUser; profile/contracts.py ProfileSnapshot; D-owned HTTP DTOs | docs/contracts/fixtures/private-api-v1.json (.identity/.sync_status/.profile) | D producer serialization and fencing tests; U1 api-contract/auth/sync tests; U2 profile; Q1 two-user/erasure scenarios |
| Preferences/game states with optimistic revisions | D2: preferences/contracts.py PreferencesOut, UserGameState | private-api-v1.json (.preferences/.game_state) | D2 revision/state tests; R3 policy; U2/U4 correction tests; Q1 |
| Ranking generation request/inputs/output | R2a: recommender/contracts.py RunRequest, RunContext, RankingInputs, EvidenceRef, Candidate, CandidateTrace, GeneratedItem, GeneratedRun, ContextAssessment | Schema-generated examples into private-api-v1.json (D serializer owner, R supplies ranking projection) | R2a contract tests; D3 persistence/stub generator tests; U3 transport/render tests |
| Ranking adapter | R3: recommender/run_adapter.py generate_ranked_run(session, steam_id, request, inputs) -> GeneratedRun | Shared generated run example in private-api-v1.json | D3 final integration; R3 pipeline parity; Q1 |
| Evidence observation and interest schema | R1: profile/evidence.py, projection via D1-owned routes/profile.py | docs/contracts/fixtures/evidence-v1.json; identical profile.evidence schema in private-api-v1.json | backend/tests/profile/test_evidence.py; U2 evidence/profile tests |
| Run persistence, current/history, live entitlement/freshness | D3: recommendation_runs service/repositories + run HTTP DTOs/routes | private-api-v1.json (.run = RunEnvelope with run/quota/freshness) | D3 idempotency/quota/current tests; U3 run/history/cross-tab/reload tests; Q1 |
| Attributed events, scoped dismissal, outcome readback | D4: event service/routes and DTOs | D-owned private-api-v1.json event examples | D4 idempotency/auth tests; U4 action/outcome tests; Q1 |
| Privacy export/erasure | D5: privacy service/routes and DTOs | D-owned synthetic export/status examples | D5 erase/relogin/in-flight fencing; U2 privacy controls; Q1 |
| Shared disposable DB guard | D0 accepted D1a prefix: backend/tests/db_guard.py and db_fixtures.py; scripts/test-data-up.sh, test-data-down.sh; Q1 later orchestration | Implemented synthetic guard/fixture/helper regression cases | Reject unsafe URL before engine/destructive connection; verify Docker and database identity before migration/truncation; checked cleanup; R6a schema0009 harness; all required SQL/Q1 |

Frontend adapter: U1 owns frontend/src/test-fixtures/private-api.ts importing the checked-in docs/contracts/fixtures/private-api-v1.json (resolve relative to the actual adapter location). It clones producer fixtures with typed explicit overrides. The exact early identity producer test is backend/tests/data/test_identity_contract.py. Fixture roots frozen by D1a/D3 are .identity/.sync_status/.preferences/.game_state/.run/.event_receipt/.errors/.event_examples. Backend producer contract tests must reject incompatible fixture keys/types; frontend tests consume the same fixture. Exact new backend test filenames are frozen by producer tasks, then appended here before consumers diverge; no independently invented schema.

Review closures to preserve: H1 incarnation fence; H2 shared safe DB guard; M1 schema0009 standalone baseline; M2 live quota outside immutable content; M3 current-input freshness and deduplicated regeneration; M4 nonstarving achievement continuation. Pressure-test amendments A1–A9 are now binding. D1a/R2a must freeze scope and ownership certainty, limited-evidence profile/fallback, catalog input/encoder provenance, state-dependent affinity sources, current membership, shared immutable feature references, generation claims and streaming export with their consumers; D5/Q2 own erasure-journal recovery. These are additions to the sole producer contracts above, not a second schema. A9 first-value/background collection applies to D1/U1/R1.

D0 is complete with [independent PASS closure](d0-review.md) after one fix round; [runbook](../../../runbooks/disposable-test-data.md) documents the guarded interface. Integrated D0 head is 74cfa3eae43b8522ef33e7c5c6117666be976f78. Downstream worktrees may independently adopt exact reviewed commits d2cf3b494a4090236cb322aceb331282c743ef2c, b092486a45aab1139ed0b3c0903e497e2116f696, then 06bdffbfbcf98ac50daaafbe8cf14198febc464f, preserving local work. R6a is now complete after independent review, completed-manifest provenance checks and [restricted transfer verification](r6a-integration.md); no source DB change occurred. Its baseline barrier is CLEARED for authorized isolated development/migrations; live migration/sync remains explicit, deliberate and target-bound. Combined D1a/R2a code 792e41e + f8de51d + fix 4a35e5e, base 101ddd8, is accepted after one scoped fix round and integrated through 5748e80; service implementations remain pending. The zero-Steam-ID baseline test remains D1b-owned; verified task-local Gitleaks 8.30.1 resolves tool availability, while a fresh final-head scan remains Q3-owned.

R6a baseline: 19,219 catalog / 121 owned; 111/121 supported titles (91.7355%), playtime-weighted support 96.8767%; 10 missing owned identities/support remain unknown (A6). Private baseline manifest 1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f; 21 payload hashes/bytes and 22 private ACLs verified after transfer, ignored/untracked. M0 baseline/producer foundation is now accepted with known baseline concerns; this approves the reviewed producer contracts/fixture, not future consumer services. The two known baseline failures remain D1b/Q1-owned; a fresh final-head Gitleaks scan and two documentation EOF warnings remain Q3-owned.

## Accepted producer review and resource preflights

[Scoped D1a/R2a review](d1a-r2a-review.md) records the original Needs fixes verdict at f8de51d3dd5ad97926b79080ee6721fcd94578a5 and the superseding PASS/Approved closure at 4a35e5ec62d1f95d7cde1c4c310b60e8bbb7368a (code 792e41efc281892eb7aef77dd02bb1f914aa75b5 + f8de51d3dd5ad97926b79080ee6721fcd94578a5; report 76249eb52b453b3579b7e2468be84fa9ac03d650; base 101ddd8903e892fef85d93bdd9a4e750118885ca). One original-owner fix round closed the four SQL enum literals and caller-alias/mutable nested producer boundaries, with canonical fixture serialization preserved; no blocking finding remains. Producer implementation is accepted and integrated through 5748e80. R1 (implement_r1) and D1b (implement_d1b) read-only preparation is complete; implementations are ready from the accepted producer base, with evidence-profile/durable-sync worktrees prepared for creation from the finalized bookkeeping commit. R1 owns an immutable profile/build boundary; D1b owns actual encoder provenance and the STEAM_ID=0 baseline expectation. Producer-owned coordinator-seam-decisions.md landed with the reviewed commits and remains authoritative with the complete seam below.

[Secret-scan preflight](secret-scan-preflight.md): official verified Gitleaks 8.30.1, frozen full committed-Git history through 7527a85 scanned exit0/zero findings. Fresh final-head scan still required. [Encoder preflight](encoder-artifact-preflight.md): existing 11-file snapshot c9745ed1d9f207416be6d2e6f8de32d1f16199bf statically verified, canonical manifest 338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d; proposed pin requires D1b adoption, offline runtime proof/license-text packaging remain Q2-owned. No historical vector provenance or runtime compatibility is inferred. Q1 retains anonymous-IP baseline failure and Alembic path_separator warning; Q3 retains two EOF doc warnings. D0/R6a remain accepted; M0 baseline/producer foundation is now accepted with known baseline concerns, while real services remain pending.

## D1a/R2a frozen producer seam (15 October 2026)

Status: producer prefix independently PASS/Approved through 4a35e5e after one fix round and integrated through 5748e80; real services below remain pending. Only GET /me
is implemented among the new fixture routes. `route_status` in the shared fixture
explicitly identifies the pending D1b/D2/D3/D4 contracts. No worker, profile service,
retrieval, ranker, generation orchestration, or deletion service is implemented here.

### Pure contracts and public projections

- `backend/src/hyperion/evidence.py`: sole leaf definitions `EvidenceRef`, `Strength`,
  `Ownership = Literal["owned","unowned","unknown"]`. Reexported by
  `recommender/contracts.py`; profile/recommender must not define competing evidence types.
- `profile/contracts.py`: `ProfileSnapshot(snapshot_id, profile_version, profile,
  builder_version, ingestion_revision, catalog_version, source_contributions=())`;
  `ProfileSourceContribution(app_id, base_weight, tag_contributions,
  facet_contributions, feature_hash, recent_weight=0.0)`. Tag/facet contributions are immutable tuples
  of `(name, float)` pairs. Per-user weights are private; feature references point
  to immutable public metadata. R1 owns the actual builder-version constant and
  PlayerProfile semantics. No new builder-version constant is fabricated here.
- `preferences/contracts.py`: frozen `PreferencesOut` and `UserGameState` with
  neutral revision-zero defaults, `GameStatus`, `Enjoyment`, `AvailableMinutes`.
- `recommender/contracts.py`: frozen `PilotFlags`, `RunContext`, `RunRequest`,
  `ContextAssessment`, `Candidate`, `RankingInputs`, `CandidateTrace`,
  `GeneratedItem`, `GeneratedRun`, `GenerationKey`, `GenerationClaim`; aliases
  `Mode`, `Scope`, `Channel`, `Ownership`, `Strength`, and `EvidenceRef` reexport.
- `RunRequest.scope` defaults `library`. `RankingInputs.current_owned_app_ids` is
  `frozenset[int] | None`: None is no complete authoritative import, while an empty
  frozenset is a known complete empty imported library. `Candidate.ownership`,
  `CandidateTrace.pool` and `GeneratedItem.pool` retain all three ownership values.
  `GeneratedRun.unknown_app_ids` complements `owned_app_ids`/`discovery_app_ids`.
  Public `RunOut` groups are `owned`, `discovery`, `unknown`, with identical
  impression IDs wherever the same item appears in items/lead/alternatives/groups.
- Labels: owned = “In imported library”; unowned = “Not in imported library”;
  unknown = “Library membership unknown”. Unowned means absence from the latest
  complete **unfiltered imported library**, not proof of absent Steam access/license.
  Complete membership provenance requires `request_app_ids IS NULL` and
  `include_played_free_games=true`. D1b still validates provider completeness and
  reconciles atomically; a partial/private/filtered response cannot establish absence.
- `Candidate` may carry a transient vector. `CandidateTrace` carries scalar private
  `features` and `feature_hash`, replacing the old vector-bearing catalog_snapshot.
  Store public blobs only when referenced by a profile/run, never a full-catalog
  copy per metadata write. The canonical content hash must cover schema version,
  app ID, every stored public feature, canonical/embedding input hashes, encoder
  version, vector, and encoder input. Personal weights/scores/state never enter it.
- GenerationKey hashes canonical sorted JSON of incarnation, profile/catalog/builder/
  policy versions, preference/state revisions, dismissal digest, UTC day, mode,
  scope, context and optional forced_request_id. Feedback revision is audit-only.
  D3 claims before expensive work; renew/finalize by token and captured incarnation
  in short transactions, with expiry/recovery. GenerationBusy is retryable and free.

### Schema ownership and lifecycle

Linear revisions are `0009 -> 0010_sync_profile_versions ->
0011_preferences_game_states -> 0012_recommendation_runs_events`. Migration head
is `0012`. Migration SQL and compatibility weights are frozen in migration files,
with no imports of mutable ORM/policy/preferences definitions. Each pre-existing
user receives a separately generated UUID through parameterized updates.

`users.auth_generation` is a nonnull UUID generated by uuid4 for ORM insertion,
unique on its own and as `(steam_id,auth_generation)` for foreign keys.
`users.last_active_at` is nullable and records actual use only when D1b supplies
that behavior. Legacy session records lacking a generation now fail closed.
`CurrentUser` and `create_session(..., *, auth_generation: UUID)` carry the captured
value; `_upsert_user` returns the existing/new generation atomically using RETURNING.
GET /me uses `IdentityOut` and emits string steam_id and account_incarnation.

Every new private table has a generation-scoped account FK with cascade. Run,
profile, impression, observation and claim relationships additionally constrain
owner+generation, and observation links constrain the same app. The active sync
partial unique index is `uq_sync_active_user` (queued/running); coverage due index
is `ix_coverage_due`; claim uniqueness is `uq_claim_generation_key`; claim expiry
index is `ix_claim_expiry`. `ix_run_current` supports current successful aliases.

`catalog_features` is public. Profile and candidate reference tables have RESTRICT
feature FKs and feature-hash indexes `ix_source_feature`/`ix_candidate_feature`, so
referenced blobs cannot be removed by retention. SQL UPDATE triggers prevent
rewriting feature/profile/source/library-snapshot/observation/run/impression/trace/
event/link evidence; DELETE remains available for account erasure/retention.
Mutable user state, preferences, jobs, claims and request-current pointers remain
mutable. Final run linkage on claims includes owner+generation.

Catalog provenance names are `canonical_input_hash`, `embedding_input_hash`,
`embedding_encoder_version`, `metadata_status` (minimal|ready). Legacy vectors keep
NULL provenance; never silently mark them verified. Existing imported owned app IDs
are admitted as minimal catalog identities when absent. D1b/catalog integration
owns subsequent input hashing, tag-preserving updates and bounded enrichment.

0011 preserves legacy exclusions and feedback exactly. It copies known users'
excluded titles into explicit state with status unknown and excluded=true; no
feedback becomes observed activity or state. Overlength legacy notes/platforms
remain exact in the old table and only their bounded prefixes enter the new state.
The known user's frozen facet seed is inserted only if that User exists; timezone
and time declaration stay null. D2 owns subsequent validation and revision updates.

Required service handoff signatures retain mandatory keyword-only
`expected_auth_generation: UUID`: D1b enqueue_sync/get_sync_status/get_profile_snapshot
and all user version writes; D2 preference/state reads and writes; D3 saved-run
creation/read/current services; D4 event writes/reads. D3 passes the captured UUID
in RankingInputs to the pure R adapter. Each final write locks User and compares
the captured expected value; do not reload a replacement generation and attach it
to an old request. These service implementations remain pending in their lanes.

### Producer fixture and verification

Canonical fixture: `docs/contracts/fixtures/private-api-v1.json`, generated by
`backend/src/hyperion/private_api_contract.py` (module CLI --output PATH).
Pydantic DTOs are provisional owning transport definitions for later service
owners to import/extend, not duplicate. Fixture roots remain `.identity`,
`.sync_status`, `.preferences`, `.game_state`, `.run`, `.event_receipt`, `.errors`,
`.event_examples`; additions include `.sync_examples`, `.observation_examples`,
`.ownership_labels`, `.stale_freshness`, `.run_request` and `.route_status`.
The `.profile` stub explicitly says not_built until R1/D1b supplies its public
projection. U must consume this one fixture. D3 later extends its serializers.
Quota/freshness remain outside immutable RunOut. All twelve client event kinds,
two server observation kinds, revision conflict, quota error and retryable busy
responses are represented. Requests forbid client identity/source/shown facts.

Producer checks: `tests/data/test_producer_contracts.py`, `test_schema_contract.py`,
`test_migrations.py`, `test_identity_contract.py`, `test_private_api_fixture.py`.
Real SQL uses adopted D0 `db_factory`/`db_session`; reusable account fixtures are
`tests/auth_helpers.py` (`account_generations`, `account_sessions`, `issue_session`).
They persist real accounts and keep actual session-generation validation enabled.


### Final pure feature/build seam (coordinator clarification)

`catalog/feature_contracts.py` is the sole leaf owner of:

- `FEATURE_SCHEMA_VERSION = "catalog-feature-v1"` and
  `ENCODER_INPUT_VERSION = "name-tags-v1"`; neither is a model/builder semantic version.
- `canonical_json(value: object) -> str`: sorted keys, compact separators,
  ensure_ascii=false, allow_nan=false, encoded as UTF-8 for hashing.
- `embedding_input_hash(encoded_text: str) -> str`: SHA256 of the exact UTF-8
  text actually submitted to the encoder. Encoder identity is separate.
- `make_encoder_input(name: str, tag_names: Iterable[str]) -> EncoderInput`:
  trim outer name whitespace; sort unique exact tag names by Unicode order;
  concatenate with one space and strip the final text. Do not casefold or sort by
  vote count. Callers must encode its `.text`, then store the `.input_hash`.
- Frozen `EncoderInput(text, format_version="name-tags-v1")` with `.input_hash`.
- Frozen `CatalogFeatureData(app_id,name,tags,facets,reviews,positive_ratio,
  hltb_main_hours,embedding=None,canonical_input_hash=None,embedding_input_hash=None,
  embedding_encoder_version=None,encoder_input=None,schema_version="catalog-feature-v1")`.
  Tags are tuples of `(str,int)` public vote counts; facets are a sorted unique tuple;
  embedding is a finite 384-value tuple or None. `.to_payload()` returns a fresh
  public-only mapping matching CatalogFeature columns except feature_hash/created_at;
  `.canonical_json` and `.feature_hash` cover every public payload field. Store
  `feature_hash=feature.feature_hash, **feature.to_payload()` without copying weights.
- `is_embedding_verified(feature: CatalogFeatureData, *, expected_encoder_version: str)
  -> bool`: requires a vector, exact current EncoderInput, matching canonical and
  embedding input hashes, and matching nonempty encoder identity. Missing legacy
  provenance, changed tags/name, or stale encoder identity return false.
- `profile/contracts.py: ProfileBuildResult(profile: PlayerProfile,
  source_contributions: tuple[ProfileSourceContribution,...],
  public_features: tuple[CatalogFeatureData,...])` validates that every private
  contribution references a supplied feature for the same app. R1's primary
  build_evidence_profile returns this value; the legacy build_profile remains a
  PlayerProfile wrapper. R1 owns BUILDER_VERSION. D1b persists only features needed
  by source/run references. No model loading, SQL or provider access occurs here.

`StageOut.completed_count` means successful or successful-no-data app coverage;
`total_count` means distinct eligible apps. Attempt/failure/retry counters stay in
internal job checkpoints. The full clarification is preserved in
[coordinator-seam-decisions.md](coordinator-seam-decisions.md).
Focused pure tests: `tests/data/test_feature_contracts.py`.

### Exact ORM table/field index

Generic ORM display types (PostgreSQL renders UUID and timezone-aware timestamp types); `?` marks nullable.

| Producer class / table | Fields |
|---|---|
| `AchievementSyncCoverage` / `achievement_sync_coverage` | `steam_id:BIGINT`, `auth_generation:CHAR(32)`, `app_id:INTEGER`, `last_attempt_at:DATETIME?`, `last_success_at:DATETIME?`, `next_due_at:DATETIME?`, `last_outcome:TEXT?`, `attempt_count:INTEGER` |
| `ActivityObservation` / `activity_observations` | `id:CHAR(32)`, `source_job_id:CHAR(32)`, `app_id:INTEGER`, `kind:TEXT`, `source:TEXT`, `before_value:BIGINT`, `after_value:BIGINT`, `observed_at:DATETIME`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `CatalogFeature` / `catalog_features` | `feature_hash:TEXT`, `app_id:INTEGER`, `schema_version:TEXT`, `name:TEXT`, `tags:JSONB`, `facets:ARRAY`, `reviews:INTEGER`, `positive_ratio:FLOAT?`, `hltb_main_hours:FLOAT?`, `embedding:ARRAY?`, `canonical_input_hash:TEXT?`, `embedding_input_hash:TEXT?`, `embedding_encoder_version:TEXT?`, `encoder_input:JSONB?`, `created_at:DATETIME` |
| `CatalogVersion` / `catalog_versions` | `id:INTEGER`, `generation:BIGINT`, `updated_at:DATETIME` |
| `CurrentLibraryMembership` / `current_library_memberships` | `steam_id:BIGINT`, `app_id:INTEGER`, `present:BOOLEAN`, `revision:INTEGER`, `last_seen_snapshot_id:CHAR(32)`, `reconciled_snapshot_id:CHAR(32)`, `auth_generation:CHAR(32)` |
| `GenerationClaim` / `generation_claims` | `id:CHAR(32)`, `normalized_key:TEXT`, `lease_token:CHAR(32)`, `lease_until:DATETIME`, `attempt_count:INTEGER`, `status:TEXT`, `run_id:CHAR(32)?`, `created_at:DATETIME`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `LibraryMembershipSnapshot` / `library_membership_snapshots` | `id:CHAR(32)`, `revision:INTEGER`, `complete:BOOLEAN`, `request_app_ids:ARRAY?`, `include_played_free_games:BOOLEAN`, `game_count:INTEGER`, `source_job_id:CHAR(32)`, `observed_at:DATETIME`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `ProfileSnapshotRow` / `profile_snapshots` | `id:CHAR(32)`, `profile_version:TEXT`, `builder_version:TEXT`, `ingestion_revision:INTEGER`, `catalog_version:TEXT`, `declared_input_revision:INTEGER`, `confirmed_timezone:TEXT?`, `as_of:DATETIME`, `profile:JSONB`, `provenance:JSONB`, `created_at:DATETIME`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `ProfileSourceFeature` / `profile_source_features` | `snapshot_id:CHAR(32)`, `app_id:INTEGER`, `feature_hash:TEXT`, `base_weight:FLOAT`, `recent_weight:FLOAT`, `tag_contributions:JSONB`, `facet_contributions:JSONB`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `RecommendationCandidateFeature` / `recommendation_candidate_features` | `run_id:CHAR(32)`, `app_id:INTEGER`, `feature_hash:TEXT`, `position:INTEGER`, `trace:JSONB`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `RecommendationEvent` / `recommendation_events` | `steam_id:BIGINT`, `event_id:CHAR(32)`, `run_id:CHAR(32)`, `impression_id:CHAR(32)`, `kind:TEXT`, `source:TEXT`, `payload_hash:TEXT`, `note:TEXT?`, `reason:TEXT?`, `scope:TEXT?`, `expires_at:DATETIME?`, `recorded_at:DATETIME`, `auth_generation:CHAR(32)` |
| `RecommendationImpression` / `recommendation_impressions` | `id:CHAR(32)`, `run_id:CHAR(32)`, `app_id:INTEGER`, `position:INTEGER`, `ownership:TEXT`, `shown_reason:TEXT`, `verdict:TEXT?`, `content:JSONB`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `RecommendationObservationLink` / `recommendation_observation_links` | `observation_id:CHAR(32)`, `impression_id:CHAR(32)`, `app_id:INTEGER`, `attribution_kind:TEXT`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `RecommendationRequest` / `recommendation_requests` | `steam_id:BIGINT`, `request_id:CHAR(32)`, `run_id:CHAR(32)`, `payload_hash:TEXT`, `last_requested_at:DATETIME`, `auth_generation:CHAR(32)` |
| `RecommendationRun` / `recommendation_runs` | `id:CHAR(32)`, `profile_snapshot_id:CHAR(32)`, `mode:TEXT`, `scope:TEXT`, `context:JSONB`, `as_of:DATETIME`, `created_at:DATETIME`, `cache_key:TEXT`, `versions:JSONB`, `policy_version:TEXT`, `sampling_seed:TEXT`, `force_refresh:BOOLEAN`, `content:JSONB`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `SyncJob` / `sync_jobs` | `id:CHAR(32)`, `status:TEXT`, `requested_at:DATETIME`, `snapshot_at:DATETIME`, `started_at:DATETIME?`, `finished_at:DATETIME?`, `available_at:DATETIME`, `attempt_count:INTEGER`, `lease_until:DATETIME?`, `lease_token:CHAR(32)?`, `stage_checkpoints:JSONB`, `achievement_checkpoint:JSONB`, `error_code:TEXT?`, `steam_id:BIGINT`, `auth_generation:CHAR(32)` |
| `SyncRequest` / `sync_requests` | `steam_id:BIGINT`, `request_id:CHAR(32)`, `job_id:CHAR(32)`, `requested_at:DATETIME`, `auth_generation:CHAR(32)` |
| `UserDataVersion` / `user_data_versions` | `steam_id:BIGINT`, `ingestion_revision:INTEGER`, `state_revision:INTEGER`, `feedback_revision:INTEGER`, `ownership_revision:INTEGER`, `auth_generation:CHAR(32)` |
| `UserGameStateRow` / `user_game_states` | `steam_id:BIGINT`, `app_id:INTEGER`, `revision:INTEGER`, `status:TEXT`, `excluded:BOOLEAN`, `enjoyment:TEXT?`, `platform:TEXT?`, `note:TEXT?`, `source:TEXT`, `updated_at:DATETIME`, `auth_generation:CHAR(32)` |
| `UserPreference` / `user_preferences` | `steam_id:BIGINT`, `revision:INTEGER`, `declared_input_revision:INTEGER`, `facet_weights:JSONB`, `timezone:TEXT?`, `typical_available_minutes:INTEGER?`, `updated_at:DATETIME`, `auth_generation:CHAR(32)` |


Final A5 source completion: `ProfileSourceContribution.recent_weight: float = 0.0`
is separately preserved from lifetime `base_weight`; both are finite/nonnegative.
`profile_source_features.recent_weight` is nonnull FLOAT DEFAULT 0, with the
existing `ck_source_weight` checking both finite/nonnegative values. R1 records the raw
per-app recent contribution so current affinity can remove not_for_me support
from both lifetime and recent centroids without altering the source snapshot.


Frozen R1 implementation signature (implemented by R1 after this producer):
`async build_evidence_profile(session, steam_id, *, as_of,
declared_inputs: PreferencesOut, expected_encoder_version: str | None,
current_owned_app_ids: frozenset[int] | None) -> ProfileBuildResult`.
Confirmed timezone is `declared_inputs.timezone`, never a duplicate parameter.
D1b supplies encoder identity/current membership; no new service DTO is required.


## Immutable mapping boundary and serialization (review round 1)

`hyperion.immutable.ImmutableMapping[K, V]` is a `Mapping` annotation with the
existing Pydantic serializer. `freeze_mapping()` defensively snapshots mappings
as `MappingProxyType` and recursively copies JSON arrays to tuples and nested
objects to read-only mappings. JSON scalar leaves are retained; unsupported
object values raise `TypeError` rather than retaining mutable aliases.
`PreferencesOut.facet_weights`, `EvidenceRef.detail`,
`CandidateTrace.adjustments/features`, `GeneratedItem.explanation`, and
`GeneratedRun.exclusions_summary` use this boundary. `RankingInputs.game_states`
copies its mapping and retains scalar-only frozen `UserGameState` values.

R1/D1b/D3/R6 consumers serialize a producer dataclass through the existing adapter:

```python
from pydantic import TypeAdapter
from hyperion.catalog.feature_contracts import canonical_json
from hyperion.recommender.contracts import GeneratedRun

payload = TypeAdapter(GeneratedRun).dump_python(value, mode="json", warnings="error")
canonical = canonical_json(payload)
```

Use the corresponding declared dataclass type for other producer transports.
This yields fresh ordinary JSON objects/arrays, preserving the shared fixture.
The example canonicalizes an ordered GeneratedRun payload; it does not define a
new ranking-input/cache key. Claims use `GenerationKey.normalized_key`; its domain
fields and versioning remain authoritative (do not hash unsorted set arrays).
For a mapping/tuple subtree only, `hyperion.immutable.plain_containers(value)`
returns fresh dict/list containers; it is not a dataclass or arbitrary-object
serializer. Do not use `dataclasses.asdict()` or `copy.deepcopy()` on these
mapping-proxy-backed producer values, or pass a producer dataclass directly to
`canonical_json()`. `GenerationKey.normalized_key` remains unchanged: its own
fields contain no immutable mappings. Public catalog feature hashes continue to
use `CatalogFeatureData.canonical_json` / `.feature_hash` exactly as specified.

The legacy mutable `PlayerProfile` inside `ProfileSnapshot` / `ProfileBuildResult`
is explicitly R1-owned follow-up; this mapping fix does not certify end-to-end
profile immutability.

## Integration acceptance and next owners

Producer source 792e41e/f8de51d/report 76249eb/fix 4a35e5e integrated as 2f0fa8c/6b6bec5/82d1617/5748e80. Closure [review](d1a-r2a-review.md) accepted SQL 45, pure 27, mypy 99 and staged Gitleaks zero findings; exact reviewed producer content matches 51 owned paths after documentation/ignore-only merge resolution. Prior D0/R6a history, resource preflights and private-capture ignore were preserved, and producer SQL test source inclusion was verified. No passing tests were repeated or live DB command performed by integration. R1/implement_r1 is ready in prepared evidence-profile; D1b/implement_d1b is ready in prepared durable-sync, both to be created from the exact finalized bookkeeping commit recorded in the handoff. R1 still owns deep immutable PlayerProfile/build semantics; D1b/D2/D3/D4 must prove captured-generation service read/final-write fences and owning A1–A9 behavior. Q1 baseline anonymous-IP/Alembic warning, D1b STEAM_ID=0, Q2 runtime/license packaging and Q3 final-head scan/two documentation EOF warnings remain assigned. Foundation acceptance is not end-to-end service/release acceptance.

## A10 account-context producer prefix

[Captured account contract](account-context-contract.md) is binding. Shared helpers:
auth/deps.py require_account_context (strict private reads) and require_private_csrf
(strict mutations). require_session/optional_session validate every supplied
X-Account-Incarnation assertion, including legacy routes and /api/csrf. Missing
legacy headers remain temporary compatibility. The assertion never selects identity.
PrivateAccessError in private_api_contract.py owns codes account_context_required
(400), account_context_changed (409), csrf_failed (403), with canonical .errors
examples in private-api-v1.json. Context checking precedes CSRF and domain work.
See d1b-account-context-report.md for the bounded prefix evidence. D2-D5 consume
these exact helpers; legacy compatibility is not public-ready account-intent fencing.


## D1b implemented service and public feature seams

The canonical GET `/profile` response is the outer `ProfileOut` envelope:
`{steam_id: string, computed_at, profile_version, freshness, evidence}`. Its
`.evidence` value is exactly R1 `profile_evidence_out(..., affinity=current)`:
`{schema_version, profile_version, observations, interests, unavailable}`. No
legacy trait, embedding or private source-weight fields are public. The sanitized
private-api-v1 fixture is generated by this actual producer. Only profile/sync
implementation statuses are advanced in this change; D2 and later routes remain
separately owned until their accepted integrations.

The shared immutable feature repository is `hyperion.catalog.store`:

```python
def catalog_feature_from_game(game: CatalogGame) -> CatalogFeatureData: ...
async def ensure_public_features(session: AsyncSession,
                                 features: Iterable[CatalogFeatureData]) -> None: ...
async def load_public_features(session: AsyncSession,
                               feature_hashes: Iterable[str]) -> dict[str, CatalogFeatureData]: ...
```

The public conversion delegates the sole reviewed R1 conversion; consumers do not
copy it or canonical hashing. Ensure inserts by canonical feature_hash and ignores
existing immutable rows. Load returns validated hashes, omits absent references,
and rejects stored content whose canonical hash disagrees. Old retained features
remain available after a mutable catalog update. R2b/R3 reuse this seam for
candidates/current affinity and `catalog.encoder.verified_encoder_version() ->
str | None` for the sole trusted encoder identity. This accessor performs local
file-stat verification with cached byte hashes and never imports/loads a model or
uses the network. An absent/changed same-path artifact invalidates trust. The
constant ENCODER_VERSION alone does not certify availability.

Sync GET uses its independent account-scoped Redis budget (60/minute); POST uses
10/minute and admits durable aliases only after the existing limiter. Redis failure
is fail-closed. Account-context assertions still precede token/domain work.

Genuine app activity uses existing `data_versions.record_app_activity`: successful
auth callback, explicit POST `/sync`, and canonical GET `/profile` view. GET `/me`,
GET `/sync/status` status polling, generic auth dependencies and scheduler do not update
activity. U1 must not fabricate a heartbeat or make status polling count as use.
No app-entry endpoint was added. Later genuine mutations/actions use the same
captured-generation helper as their owning integrations arrive.

## R3 CORE canonical generation (unactivated)

The internal `channels.RetrievalResult` now retains `affinity: AffinityProjection`,
the exact immutable `profile.affinity.project_affinity` result already computed
from retained public source features and the captured current preferences/states.
No additional feature load, alternate projector, seed input or public DTO exists.

```python
def rank_candidates(
    candidates: tuple[Candidate, ...], inputs: RankingInputs,
    request: RunRequest, flags: PilotFlags, *,
    affinity: AffinityProjection | None = None,
) -> tuple[CandidateTrace, ...]: ...

async def generate_ranked_run(
    session: AsyncSession, steam_id: int,
    request: RunRequest, inputs: RankingInputs,
) -> GeneratedRun: ...
```

Canonical generation always passes the detailed retrieval affinity. The preserved
four-positional-argument ranking call has no trusted source blobs: it invokes the
sole existing projector with empty observed sources/blobs and unverified encoder,
using explicit declarations only. It never reuses stale observed aggregate vectors
or citations. Missing source blobs remain an error in the real projector; this
compatibility fallback does not weaken that invariant.

`GeneratedRun.retrieval_metadata: ImmutableMapping[str, object]` is additive,
default-empty and deeply frozen. It retains bounded effective quotas, channel
coverage and observed query/rejection/latency diagnostics. D3 automatically stores
it in private `StoredContent.generated`; old JSON without the field hydrates to
empty. It is not an evidence fact, public item/RunOut field, seed/score input or
personal evidence-strength signal. No schema migration is needed.

`recommender.version.EVIDENCE_POLICY_VERSION` remains the sole `evidence-v1`
producer. Direct state/exclusion/dismissal and current imported membership/scope
precede scoring. Similar uses maximum supported anchor cosine then supported
overlap; Playstyle uses overlap then cosine; Mood uses fresh recent cosine with
lifetime fallback then overlap. Nonnegative tuple components receive each explicit
facet factor and the aggregate multiplier is capped to [0.25, 4]. Distinct tuple
tiers map to `1/(tier+1)` for union-wide MMR (lambda .7), stable app-ID ties; these
values are internal ordering, never certainty. No pool normalization, duration,
HLTB/difficulty/session/inactivity heuristic or unvalidated series adjustment is
used. Missing vectors produce no MMR penalty. Pilots remain off (enabling one
fails closed). Series/edition identity remains unchanged without validated edges.

The generator preserves captured `RankingInputs.auth_generation` and performs no
private write, preference read, profile rebuild or quota operation. Pure
`project_items(run, *, limit)` and `project_choices(run, *, dismissed_app_ids)`
project immutable issued items without reranking or changing the candidate trace.
Reasons/classification are deliberately conservative pending R4; actual legacy
HTTP/engine/decision activation, duplicate old heuristic/person-registry removal,
D3 real loader/DB-success-only route quota and final preserved-corpus R3/R4/R6
review remain open. CORE is not full R3/D3/M1 acceptance.

Compact `CandidateTrace.evidence_refs` contain at most four candidate-relevant
citations: immutable catalog feature, observed aggregate support, relevant explicit
preferences and one verified capability when present. Observed support cites at
most nine deterministic compatible examples with their immutable source-feature
hashes and profile snapshot reference, retaining the actual total contributing
source count separately. Examples are labeled `cited_examples_only` and
`per_title_similarity_assessed=false`; aggregate support is never presented as a
measured per-title cosine. Full source tag/vector payloads stay with the retained
profile/public features. Public item facts select the compact reason/capability
citations, rather than exposing every private trace reference. This changes
representation only; ranking features, factors, eligibility, scores, canonical
order and diversity are unchanged. The preserved-corpus comparison verifies these
invariants and records exact encoded/persisted sizing in the private R3 audit.

### R3 CORE review correction: selected vector provenance

`profile.evidence.TasteAnchor` adds immutable default-empty
`vector_app_ids: tuple[int, ...] = ()`. The sole current `project_affinity`
producer derives these identities from the exact same verified-embedding,
positive-lifetime/recent-weight member list passed to each centroid. Existing
`app_ids` and `evidence_ids` still describe all retained observations; they must
not be interpreted as vector membership. Old payloads hydrate with empty vector
metadata and cannot supply positive vector-contributor citations until the
current trusted projection is recomputed. No second load/projector, public DTO,
version constant, migration or seed field is introduced.

Ranking evidence selects actual positive recent contributors for fresh Mood,
actual lifetime/interest-anchor contributors when lifetime is selected (including
real recent-unavailable fallback), plus positive contributors to the selected
candidate overlap component. This filtering happens before compact examples and
totals. Private compact citation detail records separate
`vector_supporting_app_count` / `overlap_supporting_app_count`; public conservative
copy uses that effective support/basis, never an unused diagnostic lifetime
cosine. A present recent cosine of zero is not unavailable and cannot manufacture
lifetime support. Numeric ranking/order, preference factors and seeds are unchanged.

### R4 typed deterministic evidence and presentation

`decision.evidence_rules` is the sole new R4 producer. Its frozen
`DecisionEvidence(ownership: Ownership, explicit_state: GameStatus | None,
has_affinity: bool, affinity_refs: tuple[EvidenceRef, ...],
catalog_coverage: float | None, excluded: bool = False,
enjoyment: Enjoyment | None = None)` uses the authoritative three-valued ownership
contract. The older Boolean ownership example is superseded. Neither score,
rank, review ratio, free prose nor profile trait is an assessment input.
`classify_evidence(...) -> DecisionAssessment` returns the existing wire verdict,
`evidence_strength: Strength`, typed stable `reason_codes`, and `actionable`.
History classifications for played_elsewhere, excluded/not_for_me and completed
are nonactionable; dropped alone is not dislike/bounce evidence.

`resolve_reason_refs(trace, inputs, candidate) -> tuple[EvidenceRef, ...]` resolves
only compact cited examples from the actual canonical pipeline. Candidate ID and
immutable feature hash, profile snapshot ID, retained per-source feature links,
positive contributions and current rejection state must agree. Explicit interest
requires a current positive relevant candidate facet declaration. Observed
supported wording requires at least two distinct cited titles sharing the same
actual selected catalog tag/facet; vector contributors and aggregate sample size
cannot supply that threshold. Aggregate vector similarity remains limited and
never claims measured per-title similarity. Missing facts fail closed. Source
vectors/full tag payloads are not copied into candidate or item facts.

`render_reason(refs)` renders only explicit_interest, played_tag_overlap or
aggregate_similarity; otherwise it supplies honest exploration copy. Observed
citations use stable Steam app identities linked to retained immutable public
features; title-name resolution can use those references. Resume wording also
cites direct user_report status/revision. No inferred risk, preferred playing time,
session suitability, difficulty, completion, price certainty or online-play trait
is generated.

The canonical `build_generated_run` gains optional keyword-only
`candidates: tuple[Candidate, ...] = ()`; `generate_ranked_run` passes the actual
retrieved candidates, without another query/projector. Compatibility calls that
omit candidates receive unknown affinity wording. `GeneratedItem.verdict` now
contains the compatibility verdict; section copy distinguishes owned backlog,
known-absent wishlist and unknown-ownership exploration. Unknown ownership never
produces BUY_OR_WISHLIST. The existing immutable `explanation` mapping adds
reason_codes, sample_size, source_count (distinct cited observed titles plus a
relevant declaration), observed_title_count, coverage_numerator,
coverage_denominator, coverage, risk, best_time_to_play, external_action and
actionable. Unknown coverage/risk/best-time remain null; a declaration counts as
one source and zero observed titles. Strength thresholds describe support only.
The external action is Check on Steam. Existing public DTO/fixture shapes remain
unchanged: the sole RunItem producer already transports verdict/section and the
explanation mapping. Historical issued runs are not rewritten.

`narrator.evidence.canonical_narrator_evidence(item)` drops caller prose, scores,
profile traits and unsupported fields. `narrate_saved_item(item)` is disabled and
raises NarratorUnavailableError before provider work. D3 still must replace or
disable the legacy caller-supplied HTTP narration path and authenticate the
persisted run/item lookup before enabling any narration. This R4 boundary does
not activate or guard the unchanged legacy route by itself.

R3 score/order/seed/retrieval/policy source and the <=300 traces/<=24 items,
<=12 per ownership group/<=9 cited observed examples/4MiB stored-content bounds
are preserved. Full D3/R3 activation and final activated corpus checks remain
separate gates.

## D5 owner lifecycle implementation

Strict GET /me/export and DELETE /me use the existing account-context dependencies.
PrivacyExportHeader in hyperion.private_api_contract is the actual streamed header producer;
private-api-v1.json preserves all earlier roots and marks privacy implemented. Export sections
are the explicit all-owned-table inventory in privacy/tables.py; original legacy text and
retained highwater anchors are included, provider/session/lease capabilities are omitted.
The stream has no25MiB truncation, uses a stable repeatable-read snapshot and bounded chunks.
Both durable generation-only journal copies and SQL commit precede204. The journal is outside
the SQL backup set; missing/partial/divergent histories quarantine rather than initialize.
Logout/DELETE revoke server state without delayed fixed-name cookie clearing.

See ../../../runbooks/private-data-lifecycle.md for exact config, CLI, retention,
legacy writer/operational TTL inventory, crash boundaries and the Q2 restore qualification.
This implementation is not Q2 physical restore/independent-storage proof, D3/R3/R4 final
activation, or full M2/private-release acceptance.

## D3 real activation and checked trace storage (2026-10-16)

`recommendation_runs.inputs.load_inputs(session, steam_id, request, *,
expected_auth_generation) -> CapturedInputs` is the sole production capture. It uses
producer-owned current profile, declared preferences/game state, reconciled current
membership (None means unknown), successful library/achievement stage clocks and D4
active dismissals. Existing R3/R4 generator, verified encoder, affinity projector,
scoring, evidence and policy constants remain the only producers.

`profile.service.get_current_profile_identity(session, steam_id, as_of, *,
expected_auth_generation) -> CurrentProfileIdentity` reads metadata without building,
hydrating private source arrays or creating initial private rows. Its existing shared
`profile_cache_identity` includes auth generation, ingestion revision, catalog,
builder, UTC day, declared-input revision, confirmed timezone/minutes and verified
encoder identity. `get_current_profile_snapshot(...) -> CurrentProfileSnapshot`
returns optional exact-matching snapshot plus identity and convenience
`expected_profile_version`/`builder_version` properties. No latest fallback exists.
Production `load_identity` derives the same GenerationKey for live envelopes.

Missing-current POST preparation invokes the existing builder in its own fenced
transaction outside the short D3 claim/finalize transactions. Same-ID replay precedes
capture/preparation. Preparation is bounded to two attempts; generation-key conflicts
remain bounded to two. The original captured auth generation and monotonic elapsed
clock survive retries. Unusable generation never creates successful charge rows.

The internal `data_versions.lock_account(..., read=False)` and
`recommendation_events.service.get_active_dismissals(..., read=False)` accept
keyword-only `read=True` for SHARE readers; writer defaults remain unchanged. Every
path still checks captured generation and the D5 journal. Read order is User SHARE
then version/preferences/dismissal metadata, with no upgrade. D3 writers hold User
UPDATE first. Two concurrent actual current/envelope readers are regression-tested.

Strict POST `/recommend/runs` returns 201 for creation and 200 for reuse/replay;
GET `/recommend/runs/current` (registered before the UUID route) and GET
`/recommend/runs/{run_id}` return 200 or owner-scoped 404. All success responses are
live RunEnvelope (persisted immutable run plus current freshness and quota). GET never
builds or records activity. Successful genuine POST records activity. Standard strict
account-context/CSRF and generation fences remain authoritative.

`NoEligibleCandidates` is the published producer DTO: HTTP 409 with code
`no_eligible_candidates`, scope, reason_code, reason and nullable suggested_scope.
Priority is restricted scope with unknown membership (`membership_unknown`), known
empty library (`empty_library`), generator's actual `no_usable_evidence`, then
`no_eligible_in_scope`. Suggested Either is an explicit corrective UI choice only;
there is no silent fallback, invented outage, or successful-import gate. Explicit
Either works for zero-history/unknown ownership. Invalid generated output stays 502;
failed/empty outputs never charge. Quota exhaustion stays 429 with Retry-After.

Legacy recommend and decision-report retain their wire shapes and project the same
saved canonical result through `recommendation_runs.compatibility`. They create a
server request UUID and explicit forced refresh, using SQL successful-run quota only;
Redis refresh precharge and legacy engine calls are absent. Client identity is ignored,
session generation and optional present assertions remain checked. The original D5
legacy feedback writer fence is unchanged. HTTP narration returns 503
`narration_unavailable` before provider work until trusted persisted lookup exists.

The internal JSON stored in `recommendation_candidate_features.trace` is now
`candidate-trace-ref-v1`: strict schema_version/run_id/app_id/position/feature_hash/
trace_sha256. SHA-256 covers the exact canonical CandidateTrace JSON. The complete
GeneratedRun remains once in saved-run-v1. Relational owner, generation, app, position
and restrictive immutable public-feature FK remain unchanged. Checked readers verify
all fields/digest/count/order against canonical content and refuse corruption. Old
full traces remain readable only on exact canonical equality, with no coercion or
unknown-field loss. No migration or historical rewrite is needed.

D5 complete export expands both formats to full trace rows and includes every owner
field and referenced public feature. It handles one bounded run at a time with
SQL size preflight before JSON hydration, exact canonical 4 MiB validation and <=16 KiB
output chunks. There is no growing run bundle/dedup set. Original oversized legacy
rows still use D5's chunked SQL export; 128 MiB complete-export proof is retained.

Physical improvement is preliminary: the actual 100-run sample used 25,001,984 B
(23.84375 MiB) private increment versus 50.28125 MiB before dedup. Final R6b/Q2 owns
one actual activated-head 900-run/90-day storage and daily-profile/event fixture plus
HTTP p95 gate; no budget acceptance is inferred from this sample.


## R3 final — local saved selections and offline repository generator

- `recommender.engine.run_recommendation(session, steam_id, mode, limit=10, *,
  expected_auth_generation: UUID, run_id: UUID, scope: Scope="library")` projects
  an owned saved canonical result; limit1..20 affects only display.
- `decision.service.build_decision_report(session, steam_id, mode="playstyle",
  limit_per_section=5, *, expected_auth_generation: UUID, run_id: UUID,
  scope: Scope="library")` keeps the existing sections/items/notes/source-mode
  tuple and supported DTOs; section limit1..20. Both require the original captured
  incarnation, validate SQL/journal through accepted `application.saved_content`,
  and reject a mode/scope mismatch rather than relabel issued history. They neither
  generate nor charge. Trusted CLI creation uses existing `application.save_run`.
- `run_adapter.generate_ranked_run_from_repository(repository: CandidateRepository,
  steam_id: int, request: RunRequest, inputs: RankingInputs, *,
  expected_encoder_version: str | None) -> GeneratedRun` is the explicit offline
  repository port approved by the coordinator. Existing SQL `generate_ranked_run`
  signature and `retrieve_candidates_detailed` path are unchanged. Both enforce
  the captured profile owner and share retrieval-result ranking/reason/metadata
  assembly, fixed evidence-v1/PilotFlags and seed rules. None is unverified; there
  is no loader, second algorithm or caller-selected production policy.
- Retired unsupported old scorer/template/classifier/min-max/legacy retrieval
  definitions and neutral preference adapter. Keep `SQLCandidateRepository`,
  shared Verdict/Confidence/SourceMode, current preference/profile producers and
  the original baseline export/import boundary. No DTO, schema or migration change.
