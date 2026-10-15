# Hyperion Data and Feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a private Hyperion recommendation trustworthy enough to act on: reliably fresh account data, correctable user inputs, saved recommendation provenance, and outcomes that never confuse intention with observed activity.

**Architecture:** Keep the existing FastAPI application and Postgres/Redis services. Run one small, separately supervised Python worker that claims durable Postgres jobs; Redis only coalesces requests and enforces rate budgets. Version profile inputs, keep bounded immutable run snapshots, and preserve the legacy feedback table unchanged.

**Tech Stack:** Existing Python 3.12+, FastAPI, SQLAlchemy async, Postgres/pgvector, Redis, Alembic, pytest/httpx/fakeredis, uv, and the current host-plus-Docker datastore deployment. No broker or new framework.

**Spec:** `docs/superpowers/specs/2026-10-15-trustworthy-hyperion-design.md` and the root delivery execution plan. Read the central spec first; it resolves any contract conflict between workstream documents.

## Global Constraints

- This document is a plan, not permission to implement, migrate, install, commit, push, or alter live user data.
- Read-only source checkout inspected: `X:\Projects\Hyperion`; this plan is staged in `C:\Users\owner\OneDrive\Documents\ChatGPT\Hyperion`.
- Private release only; the Stage A action gate remains unproven. Public ingress, billing, new providers, automatic preference learning, and public readiness claims are excluded.
- Client requests never supply an authoritative Steam ID, rank, score, verdict, shown reason, observation source, or recommendation time.
- Existing session, CSRF, query masking, and route rate controls apply to every new API. GET routes require session authentication; every mutation requires CSRF.
- D1 is the sole migration/schema lane owner. R5 submits schema needs to D1; no other implementer creates an Alembic revision or modifies ORM schema.
- Migrations are explicit; never run from application startup or worker startup. Preserve all existing data through additive upgrades.
- Root task IDs are canonical: D1 sync/version/profile, D2 preferences/state, D3 saved runs, D4 events/outcomes, D5 export/erasure.
- Q3 is the sole final writer of `docs/SECURITY.md`; each D task supplies exact security-document amendments in its handoff.
- Commit steps below are implementation handoff instructions, not actions authorized during this planning turn.

## Review Focus

1. A private, malformed, or partially failing Steam response must preserve the last good data and must not move that stage's last-success timestamp. D1 tests this.
2. Concurrent retries, process death, and expired leases must not create duplicate snapshots or let an old worker overwrite a replacement worker. D1 tests independent DB sessions and lease fencing.
3. Two browser tabs editing preferences or state must expose revision conflict instead of overwriting one another. D2 tests this with real SQL constraints and conditional updates.
4. Cross-user run access, forged shown facts, duplicate events, and cached reruns must not poison evidence or double-charge quota. D3/D4 test these independently of mocked ORM inserts.
5. Deleting an account during sync or ranking must not allow a late worker or request to recreate its data; exports must include all new and legacy user data. D5 tests both races.

## What the review evidence changes

The dated review supplied to this plan reports schema `0009`, 19,219 catalog embeddings, 11,529 HLTB rows, 121 owned games last updated May 11, two snapshot dates, zero feedback, and zero IGDB mappings. It also distinguishes 831 achieved unlocks from 2,833 stored achievement rows. These are review inputs, not new measurements performed while drafting this plan. Persist coverage/freshness metadata; never use total achievement rows as the number earned.

The inspected code confirms that `ingestion/runner.py` catches individual achievement failures while returning attempted games as processed; `decision/preferences.py` contains one user's hardcoded weights; only the decision report consumes them; legacy feedback trusts client-supplied shown facts; and feedback is write-only. `routes/me.py` contains only `GET /me`, despite `SECURITY.md` describing a deletion skeleton. Required fixes are explicitly assigned below.

## Canonical contracts

### Identity, revisions, and immutable profile inputs

Use UUIDs for jobs, profile snapshots, runs, impressions, request IDs, and event IDs. Internal Python/SQL Steam IDs remain integers/BIGINT. At every HTTP JSON boundary a Steam ID is a decimal string: GET /me returns `{steam_id:"76561198000001001",account_incarnation:"UUID"}`, never a JSON-number Steam ID. The wire account_incarnation is a string serialization of internal User.auth_generation. Public profile/run DTOs omit identity where unnecessary and otherwise serialize provider IDs as strings. The same rule applies to provider integer identifiers that exceed JavaScript's safe integer range; never pass through a float or browser Number. Normal small catalog app IDs and bounded revision counters remain numbers. Clients never submit identity/incarnation as authoritative input. Use UTC-aware timestamps. All Pydantic mutation DTOs use `ConfigDict(extra="forbid")`.

`User.auth_generation:UUID` identifies an account incarnation. Generate it on first User insertion and generate a different UUID if the same Steam account logs in after erasure. Capture it in CurrentUser and Redis session payloads, every queued job and saved run, and R RankingInputs. A session lacking/mismatching the current generation fails401 even if its Redis record survived cleanup. Every route passes its authenticated generation to user-data services as a required `expected_auth_generation` keyword; service signatures below include this common keyword even where omitted for readability. Every final write locks User and compares that captured generation before writing. Never reload the new generation and attach it to an already authorized old request. Cache/idempotency keys are scoped by generation. Per-user tests expose `account_generations:dict[int,UUID]` alongside db_factory; examples pass it explicitly. This fences erase→Redis-failure→relogin races even when numerical data revisions reset.

`hyperion/profile/contracts.py` is owned by D1:

```python
@dataclass(frozen=True)
class ProfileSnapshot:
    snapshot_id: UUID
    profile_version: str
    profile: PlayerProfile
    builder_version: str
    ingestion_revision: int
    catalog_version: str
```

`profile_version = sha256(canonical_json({auth_generation, builder_version, ingestion_revision, catalog_version, as_of_day, confirmed_timezone, declared_input_revision}))`. The UTC day participates because recency changes without a new import. A separate declared_input_revision increments only when timezone or a profile-projected declaration changes; facet-only preference edits and game-state corrections rerank without recomputing unchanged observations. Profile storage is immutable and internal, including embeddings where the builder needs them; public profile/run responses omit vectors. Snapshot provenance stores stage success timestamps, achieved/unachieved/usable-timestamp counts, confirmed timezone/declared-input revision, and bounded anchor summaries, not a second raw library export. `builder_version` changes for a material builder semantic change. The public ranking/profile view combines this snapshot with current preferences and explicit state and has its own versioned cache key.

`user_data_versions` has one row per user: `ingestion_revision`, `state_revision`, and `feedback_revision`, initially zero. Preferences have their own optimistic `revision` and `declared_input_revision`; the latter increments only for a changed declared input used in profile projection. Snapshot versions depend on builder inputs; facet/game-state corrections are ranking-view inputs, not invented imported facts.

### Sync

`SyncStatus`: `never_synced | queued | running | succeeded | partial | blocked | failed`.

`SyncStage`: `library | recent | achievements | profile`.

`StageStatus`: `not_started | running | succeeded | partial | blocked | failed`.

`SyncError`: `private_or_unavailable | malformed_response | provider_rate_limited | provider_unavailable | credentials_unavailable | worker_lease_expired | profile_build_failed`. Public errors contain one safe code and a corrective sentence, never raw URLs, provider payloads, keys, or stack traces.

`POST /sync` body is `{request_id: UUID}`. Return `202 {job_id, status, coalesced}`; same request ID returns the same job, simultaneous requests for the same user's active job coalesce, and a complete request replay does not start a second job. No user ID input and no recommender daily-quota consumption. Redis/API rate limiting still applies.

`GET /sync/status` returns `{status, job_id|null, requested_at|null, started_at|null, finished_at|null, next_retry_at|null, last_success_at|null, stages, profile_version|null, versions, freshness}`. `stages` maps the four stage names to `{status,last_attempt_at,last_success_at,error_code|null,completed_count,total_count}`. `versions` contains ingestion/preferences/declared-input/state/catalog/profile versions. `freshness` is `missing|fresh|stale|partial`; fresh means successful library import within24hours and a profile matching current builder/catalog/ingestion/timezone/declared inputs. The current ranking view independently respects all preference/state changes. Achievement success/coverage is reported separately and cannot be implied by fresh library data. Data older than seven days cannot support present-tense Mood claims; the ranking seam receives the timestamps to enforce that rule.

An authenticated user with no imported rows is a normal first-sync state, not a 500. Failed recent/achievement stages retain last-good values and disclose partial coverage. Ambiguous absent library data is blocked, not an empty library; only an explicit valid `game_count=0` is accepted as a genuinely empty result. Never infer deletion of owned games from omission during a partial or ambiguous response.

### Preferences and game state

D2 owns immutable contracts in `hyperion/preferences/contracts.py`:

```python
@dataclass(frozen=True)
class PreferencesOut:
    revision: int
    declared_input_revision: int
    facet_weights: dict[str, float]
    timezone: str | None
    typical_available_minutes: int | None

@dataclass(frozen=True)
class UserGameState:
    app_id: int
    revision: int
    status: str
    excluded: bool
    enjoyment: str | None
    platform: str | None
    note: str | None
    source: str = "user_report"
```

`GameStatus`: `unknown | unplayed | playing | paused | completed | dropped | played_elsewhere`. Unknown means no explicit state; sparse absence returns unknown at revision zero. An intent is an event, not a game status.

`enjoyment`: `enjoyed | not_for_me | null`.

`GET /preferences` returns `{revision,declared_input_revision,facet_weights,timezone,typical_available_minutes}`; default is both revisions0, empty weights and null declarations. `PATCH /preferences` takes `{expected_revision,facet_weights,timezone,typical_available_minutes}` as a full replacement, not a recursive merge. Facet keys must belong to existing `decision/facets.py` vocabulary; values must be finite in `[0.25,2.0]`; at most21 entries. Timezone is null or a confirmed valid IANA zone validated with `zoneinfo.ZoneInfo`; typical_available_minutes is15|30|60|120|null. No geolocation/browser guess becomes a confirmed timezone automatically. Empty map explicitly resets weights to neutral. `409 {code:"revision_conflict",current_revision}` preserves current values. Every changed preference increments revision; only a changed timezone or profile-projected declaration increments declared_input_revision.

`GET /library/games/{app_id}/state` returns the contract above; sparse absence means revision zero/unknown state. `PATCH` takes `{expected_revision,status,excluded,enjoyment,platform,note}` with all state fields present, note nullable and at most500 characters, platform nullable and at most40 characters, app ID a positive catalog game ID. The response includes the new revision. Return404 for an unknown catalog game,409 for stale revision. State is user testimony; it never changes Steam playtime, ownership, unlocks, or last-played timestamps. A permanent game-only exclusion is explicit. Temporary not-tonight dismissal is an event scope, not an inferred permanent genre dislike.

For ranking, prior play is declared by playing/paused/completed/dropped/played_elsewhere, but this is not a blanket eligibility block: playing/paused/dropped may be eligible resume picks; completed/played_elsewhere and enjoyment=not_for_me are review/history-only by R's explicit policy. Excluded is the hard avoidance flag. Dropped is not automatically disliked, and a completion report is not an observed achievement. No implicit learned preference update. Existing exclusions are read through this seam until D2 performs the explicit compatibility backfill, and legacy exclusion APIs delegate to the state service.

### Saved recommendation run

Canonical new request, with no `surface` or output-limit option:

```json
{"request_id":"UUID","mode":"playstyle","context":{"available_minutes":30,"energy":"medium","social":"solo","discovery":"balanced"},"force_refresh":false}
```

Mode is `similar|playstyle|mood`; available minutes is `15|30|60|120|null`; energy is `low|medium|high|any`; social is `solo|coop|competitive|any`; discovery is `familiar|balanced|adventurous`. Missing context uses all unconstrained fields plus balanced discovery. `as_of` is assigned by the server.

R owns `hyperion/recommender/contracts.py` and `generate_ranked_run(session, steam_id, request, inputs) -> GeneratedRun` in `hyperion/recommender/run_adapter.py`. D3 imports `generate_ranked_run` from `hyperion.recommender.run_adapter` and the types from contracts, rather than copying ranking logic. R owns `RunRequest`, `RunContext`, `RankingInputs`, `EvidenceRef`, `Candidate`, `CandidateTrace`, `GeneratedItem`, `GeneratedRun`, and `ContextAssessment`. `RankingInputs` contains the D1 `ProfileSnapshot`, D2 preferences and sparse game states, `catalog_version`, and captured preference/state/feedback revisions. D3 converts API DTO to internal RunRequest with server-assigned as_of, excluded from the client idempotency fingerprint. D stores versioned serializations. Candidate traces are bounded to300, independent of rendered card counts, and contain the features, retrieval-channel IDs, adjustments, evidence references, pre-diversity scores, and policy version required to replay ordering within the captured candidate set. Full-library copies per run or event are excluded. Exact whole-catalog retrieval replay is not promised.

POST /recommend/runs returns201 for new persistence or200 on replay/cache reuse. Both POST and successful GET endpoints return `RunEnvelope = {run:RunOut,quota:QuotaOut,freshness:RunFreshnessOut}`. RunOut is immutable historical content containing `run_id,created_at,as_of,mode,context,versions,items,lead,alternatives,owned,discovery,notes,context_assessments`. GeneratedRun contains at most24 unique displayed items plus optional lead_app_id, at most2 alternative_app_ids, at most12 owned_app_ids and12 discovery_app_ids, all referencing the same items; D3 projects those references into RunOut objects with the same impression IDs. ContextAssessment status is assessed|not_assessed|conflict. Every presented item has an immutable impression_id; API scores remain internal unless a legacy adapter requires them. Evidence strength and coverage are separate from numerical ranking scores. Empty unusable output yields a clear no-candidates response and never consumes quota; failures are not represented as successful recommendations.

QuotaOut is `{limit:int,used:int,remaining:int,resets_at:UTC_timestamp}` computed LIVE from successful forced runs for the current UTC day, with remaining=max(0,limit-used). RunFreshnessOut is `{matches_current_inputs:boolean,stale_reasons:string[]}`, computed LIVE by comparing captured generation/profile/catalog/builder/policy/preference/state/day/context-cache dependencies and active-dismissal digest/expiry against current inputs. Reason codes are account_changed, profile_changed, catalog_changed, policy_changed, preferences_changed, game_state_changed, as_of_day_changed, dismissal_changed. Source age alone never makes matches_current_inputs false: old unchanged imports remain a source warning in run.notes, sync status and sync guidance. A changed source revision invalidates through profile_changed; an explicit versioned policy time bucket or UTC-day change can invalidate once, but repeatedly aging within the same input key cannot trigger another run. The envelope is never copied into immutable run JSON or replayed from a stored HTTP response. A replay preserves the original run but receives current quota/freshness, including after another request consumes quota or midnight/dismissal expiry passes. A quota429 returns `{code:"daily_refresh_quota_exceeded",quota:QuotaOut,retry_after_seconds:int}` and the same integer Retry-After header; it is not a successful envelope.

GET /recommend/runs/current returns the RunEnvelope for the user's most recently successfully POST-requested run, including cached reuse and successful idempotent replay; failed POST requests do not move current. Track a mutable last_requested_at on request aliases or a generation-scoped current-run pointer, independent of immutable run.created_at. GET /recommend/runs/{run_id} returns that original owned historical run inside a live envelope; it never updates current. Another user's ID and nonexistent IDs both return404. No saved current run returns404 `{code:"no_saved_run"}` without requiring a quota envelope. Register /current before /{run_id}. GETs never generate a run or consume quota. If current captured inputs no longer match, U may perform a free force_refresh=false POST to obtain the eligible run; explicit history remains available unchanged. Old source data alone prompts sync guidance, never repeated free POST regeneration of the same inputs.

The request idempotency key is `(steam_id,request_id)` with a hash of the canonical client request including force_refresh but excluding the server as_of timestamp. Same ID/different payload returns409. Cache key includes profile/catalog/builder/policy versions, preference/state revisions, mode, canonical context, and UTC day. Feedback revision is captured for audit but excluded from the cache key until an explicit reviewed policy consumes feedback; opening Why must not invalidate recommendations. D3 adds `docs/contracts/fixtures/private-api-v1.json`, a sanitized shared fixture containing sync states, preference/state defaults/conflicts, saved RunOut and all event sources; U/Q import this exact checked-in JSON for contract tests.

Only successful explicit `force_refresh=true` calls consume daily refresh allowance. A successful persisted forced run is the quota authority; count that user's forced runs for the current UTC day under the per-user database write lock. Failed generation, cache reuse, mode/context/correction changes, request replay, and GET cost zero. Existing Redis quota data is not authoritative for this new path; compatibility endpoints route through the same persistence service so quota cannot be bypassed or double-charged. `429` retry-after is seconds until the next UTC day, not the Redis cleanup TTL.

### Events and outcomes

`POST /recommend/runs/{run_id}/events` takes `{event_id,impression_id,kind,note?,reason?,scope?}`. Optional note max500. Reason/scope are only allowed for dismissed: reason is `not_tonight|not_interested|wrong_subgenre|wrong_combat_style|too_old|already_known|already_played_elsewhere|other|null`; scope is `this_run|until_tomorrow`, default this_run. The server copies run, game, mode, position, shown reason, verdict, and policy references from the persisted impression. Unknown fields including rank/score/source are rejected. Response is `201 {event_id,recorded_at,expires_at|null}` or200 for an identical replay; same event ID/different canonical payload is409. Unique `(steam_id,event_id)` prevents duplication across runs.

This-run dismissal persists as an event but only filters that run's displayed view; U derives the filtered view and replacement lead from already stored items after reading run events, including after reload. Original saved items/reasons remain immutable. Until-tomorrow dismissal expires at the next midnight in confirmed IANA timezone, or UTC when unknown; acceptance increments state_revision. R RankingInputs adds `active_dismissed_app_ids:frozenset[int]` and `active_dismissal_digest:str`. D3 cache includes the digest so natural expiry changes eligibility without relying on a worker revision bump. No permanent game/facet exclusion follows automatically.

Client-submitted event kinds:

- Presentation/interaction: `impression_visible`, `why_opened`, `store_opened`, `dismissed`.
- Intent: `intended_play`, `intended_buy`, `intended_wishlist`.
- Explicit outcomes: `started_reported`, `enjoyed_reported`, `returned_reported`, `bought_reported`, `wishlisted_reported`.

An impression row means the server issued a card; `impression_visible` is the browser's display report, not proof of attention. Opening the store proves a click only. An intent is not a start, purchase, or wishlist. User reports have `source=user_report`; presentation reports have `source=client_interaction`. Enjoyment and return are distinct reports and need not follow a click in the same browser session. Reports can be corrected through game state without rewriting event history.

Server-only observation kinds are `playtime_increased` and `ownership_first_seen`, with `source=steam_sync`, an observed-at timestamp, and a unique `(steam_id,sync_job_id,app_id,kind)`. D1 records bounded activity observations from successful imports; D4 links them to eligible earlier impressions for analysis without claiming causation. `ownership_first_seen` is not a purchase; a first import establishes baseline and emits neither observation. No observed enjoyment, verified wishlist, or verified purchase is manufactured. Observation-to-impression links require an earlier recommendation for the same user/app and preserve the before/after counters.

Legacy `recommendation_feedback` remains readable/exportable unchanged with `provenance=legacy_client_report`, including original `played` and `wishlisted` strings. Do not backfill these into verified actions, events, or game states. Legacy routes stay temporarily available and labelled deprecated; the new UI uses event APIs.

## Execution ownership and ordering

| Task | Owner and independent deliverable | Dependencies | Focused effort range |
|---|---|---|---|
| D1 | Data worker/schema agent: migrations, strict DB fixture, sync worker, profile service/version seam | Central contracts; R1 supplies builder/evidence version changes | 18–30 hours |
| D2 | Corrections agent: preferences/state API and compatibility bridge | D1 schema/contracts | 6–10 hours |
| D3 | Persistence agent: run service and quota-correct APIs | D1/D2 contracts; R generator interface; production wiring after R3/R4 | 10–16 hours |
| D4 | Feedback agent: events, safe observations, read path | D3, D1 observation rows | 6–10 hours |
| D5 | Privacy agent: export/erasure, worker fencing integration | D1–D4 schemas/services | 6–10 hours |

These are focused engineering estimates, not elapsed promises. Contract/schema work is the serial prefix; D2 and D3 adapter tests can proceed alongside the remaining D1 worker implementation, and D4/D5 can develop against frozen ORM contracts before integration. One implementer owns a file at a time. D1 owns `main.py` initial registrations; later D agents supply router registration patches to D1/integration owner, rather than racing on that file. R owns ranking files; D2 supplies call-site requirements but does not edit scorers or decision service concurrently.

The master plan's D1a/D1b split is canonical: D1a is the6–10hour strict-fixture/schema/producer-contract prefix, including exact identity serialization and shared JSON fixtures agreed with R2a; D1b is the12–20hour worker/freshness/profile-invalidation implementation and final R1 integration. D1a owns `routes/me.py` only for GET identity contract; D5 later takes that file serially for export/deletion. R1 consumes D1a contracts without waiting for D1b; D1b only wires the final R1 builder at integration. D3/D4 may prepare against frozen contracts, but their final live integration is ordered; no incomplete D4 import is required to start D3 tests.

### Task D1: Durable sync, profile version seam, and strict schema verification

**Files — create:**

- `backend/src/hyperion/models/data_version.py`: user revisions and catalog generation singleton.
- `backend/src/hyperion/models/sync_job.py`: durable jobs, request aliases, stage checkpoints.
- `backend/src/hyperion/models/achievement_sync_coverage.py`: per-app due times, outcomes and continuation fairness for a sync cycle.
- `backend/src/hyperion/models/profile_snapshot.py`: immutable profile cache rows.
- `backend/src/hyperion/models/user_preference.py`: preference persistence.
- `backend/src/hyperion/models/user_game_state.py`: sparse explicit state.
- `backend/src/hyperion/models/recommendation_run.py`: runs, request aliases, immutable impressions.
- `backend/src/hyperion/models/recommendation_event.py`: events and sync activity observations.
- `backend/src/hyperion/data_versions.py`: version access/bump helpers.
- `backend/src/hyperion/profile/contracts.py`, `backend/src/hyperion/profile/service.py`.
- `backend/src/hyperion/sync/{__init__,__main__,schemas,service,worker}.py`.
- `backend/src/hyperion/routes/sync.py`.
- `backend/migrations/versions/0010_sync_profile_versions.py`.
- `backend/migrations/versions/0011_preferences_game_states.py`.
- `backend/migrations/versions/0012_recommendation_runs_events.py`.
- `backend/tests/data/{__init__,conftest,test_migrations,test_sync_jobs,test_sync_worker,test_profile_cache,test_sync_routes}.py`.
- `docs/runbooks/private-sync-worker.md`.
- `scripts/test-data-up.sh`, `scripts/test-data-down.sh`, `infra/docker-compose.test-data.yml`: early P0/D1a isolated Postgres/Redis provisioning seam, handed to Q1 for later orchestration rather than waiting for Q1.

**Files — modify:** `backend/migrations/env.py`, `backend/src/hyperion/models/__init__.py`, `backend/src/hyperion/{config,main}.py`, `backend/src/hyperion/auth/{models,routes,deps,session}.py` (D1a account generation/session validation/identity contract; D5 later owns lifecycle additions), `backend/src/hyperion/routes/me.py` (D1a GET steam_id string; D5 edits serially afterward), `backend/src/hyperion/routes/{profile,recommend}.py` (profile service/identity serialization seam only, then hand recommend.py to D3), `backend/src/hyperion/ingestion/{client,parsers,runner,store,__main__}.py`, `backend/src/hyperion/profile/builder.py` (only injectable `as_of` and declared-input parameters, coordinated before R1), `backend/src/hyperion/recommender/tag_idf.py`, and catalog writers `catalog/{store,enrich,embedder,tag_details,canonical_ids}.py`. D1a creates `backend/tests/data/test_identity_contract.py`, `backend/tests/db_guard.py`, `backend/tests/db_fixtures.py`, and `docs/contracts/fixtures/private-api-v1.json` with R2a's schema-generated examples; it modifies `backend/tests/conftest.py` to expose guarded fixtures and replaces `backend/tests/ingestion/conftest.py` with their reuse, removing old drop_all/broad-skip behavior. Existing auth/security fixture callers are updated to create the test User, carry auth_generation into create_session, and keep real authentication. Inspect actual transaction boundaries before adding the catalog bump; only writers that mutate scoring inputs increment it. R5 calls the same helper for its additions.

**Interfaces:**

- Consumes existing `SteamApiClient`, `write_ingestion`, `build_profile`, current user/session dependencies, existing Redis client.
- Produces `enqueue_sync(session,steam_id,request_id,now)->SyncJobOut`, `get_sync_status(session,steam_id,now)->SyncStatusOut`.
- Produces `claim_job(session,worker_id,now)->ClaimedJob|None`, `run_claimed_job(job,client_factory,now)->None`, `complete_stage(session,job_id,lease_token,stage,result)->bool`.
- Produces `get_profile_snapshot(session,steam_id,as_of)->ProfileSnapshot`, `bump_ingestion_revision(session,steam_id)->int`, `bump_catalog_version(session)->str`, `get_catalog_version(session)->str`.
- Produces strict `db_factory` pytest fixture returning `async_sessionmaker[AsyncSession]`; fixtures create two users 101 and 202 and clear only the dedicated test database between tests.
- Produces `CurrentUser(steam_id:int,session_id:str,auth_generation:UUID)` and `create_session(steam_id:int,*,auth_generation:UUID)->SessionCookieAttrs`; session validation compares both user ID and generation to the current SQL User. GET /me projects that generation as account_incarnation string.

**Migration contract — all three files have this one owner:**

| Revision | New tables/constraints | Upgrade rule |
|---|---|---|
| 0010, parent0009 | `users.auth_generation` nonnullUUID; `user_data_versions` PK/FK users cascade; `catalog_versions` singleton; `sync_jobs`; `sync_requests`; `achievement_sync_coverage`; `profile_snapshots`; `activity_observations` | Backfill each existing User with a separately generated UUID via parameterized migration updates; new User default is uuid4. Existing generation-less Redis sessions expire401 on rollout. Default counters0, catalog generation1. Jobs/snapshots/coverage capture auth_generation. Coverage PK(user,auth_generation,app_id), next_due index(user,auth_generation,next_due_at,last_attempt_at,app_id). One active job/user via partial unique index statuses queued/running, including a rescheduled continuation of that cycle. Unique request alias/user. Profile unique(user,profile_version), composite unique(user,id) for downstream ownership-safe FK. Observations unique(user,job,app,kind). |
| 0011, parent0010 | `user_preferences` PK/FK users cascade, revision>=1, declared_input_revision>=0; `user_game_states` PK(user,app), FK users cascade/catalog game, status/enjoyment/check constraints | Copy existing excluded rows into explicit state without deleting the old table. Seed the known user's existing facet map only if that user already exists and no preference row exists. Exact weights are copied as constants into the migration, not imported from mutable application code. No confirmed timezone/declaration is invented by the facet seed. Never infer state from legacy feedback. |
| 0012, parent0011 | `recommendation_runs`; `recommendation_requests`; `recommendation_impressions`; `recommendation_events`; `recommendation_observation_links` | Runs and request aliases capture auth_generation. Composite FKs(user,run), (user,impression), and (user,observation) prevent cross-owner references. Observation links contain user/observation/impression/attribution_kind; unique(observation,impression). Unique(user,request_id), unique(user,event_id), unique(run,position). Cascade owned rows; snapshot FK protects referenced snapshots until run removal. Force-refresh metadata is immutable. |

`sync_jobs` fields: id/user/auth_generation/status/requested_at/started_at/finished_at/available_at/attempt_count/lease_until/lease_token/stage checkpoints/error_code, plus a stable snapshot_at assigned when enqueued. Store per-stage last-attempt/success and per-app achievement checkpoint; max50 apps per claimed slice. The50 limit is a slice budget, never a permanent top50 eligibility cap. Durable achievement coverage rows store `(steam_id,auth_generation,app_id,last_attempt_at,last_success_at,next_due_at,last_outcome,attempt_count)`; choose eligible due apps in stable `(next_due_at NULLS FIRST,last_attempt_at NULLS FIRST,app_id)` order, not lifetime playtime order. A sync cycle retains its eligibility/cursor/slice progress and reschedules continuation slices until every eligible app was attempted; each slice can release its lease for fair worker scheduling. Record attempted versus successful counts across the whole cycle. Failures retry with bounded per-app backoff and cannot indefinitely block unattempted apps. New due apps join later slices without repeatedly selecting the same successful50. `activity_observations` has UUID id/user/source_job_uuid/app_id/kind/before_value/after_value/observed_at; source_job_uuid is immutable provenance without a cascading job FK. Lease120seconds, heartbeat every20seconds, claim polling2seconds, max attempts4 per failed work unit, delayed retries30/120/600seconds. FOR UPDATE SKIP LOCKED claims one due slice; expired running work is reclaimed with a new token. Every write verifies token and captured account generation while locking/checking User. Never hold a SQL transaction open during HTTP calls.

- [ ] **Step 1: Add the strict test fixture and fail migration/concurrency tests.** The small per-run DB/Redis provisioning and guard seam is early P0/D1a infrastructure, reviewed before dependent work; Q1 later owns E2E/CI orchestration using that same seam. D1a must not wait for completed Q1. The early helper provisions a dedicated Compose project per run. Require TEST_DATABASE_URL explicitly; parse its database name and require `^hyperion_test_[0-9a-f]{12}$`, matching the HYPERION_TEST_RUN_ID suffix and the dedicated project's metadata. No fallback credentials/URL, no fixed generic test database, and no production hyperion target. All tests, migration subprocesses, API fixtures and test workers receive the exact same guarded per-run database identity. Query current_database() and compare it before any migration/truncate/drop. No broad `except Exception: pytest.skip`. Apply migrations through Alembic with DATABASE_URL=TEST_DATABASE_URL; fail on connectivity/nonzero exit. Cleanup truncates registered test tables with SQLAlchemy-quoted identifiers only after the guard. Explicitly replace tests/ingestion/conftest.py to reuse this strict guard/fixture before running any full tests/ingestion command; its old yield-inside-broad-except and drop_all must not survive. Register all models in migrations/env.py, which currently imports only auth models explicitly.

```python
# tests/data/test_sync_jobs.py
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from hyperion.sync.service import enqueue_sync, claim_job

async def test_requests_coalesce_and_expired_lease_is_fenced(db_factory, account_generations):
    now = datetime(2026, 10, 15, tzinfo=UTC)
    async with db_factory.begin() as s:
        first = await enqueue_sync(s, 101, uuid4(), now,
            expected_auth_generation=account_generations[101])
    async with db_factory.begin() as s:
        second = await enqueue_sync(s, 101, uuid4(), now,
            expected_auth_generation=account_generations[101])
    assert first.job_id == second.job_id
    async with db_factory.begin() as s:
        claimed = await claim_job(s, "worker-a", now)
    assert claimed is not None
    async with db_factory.begin() as s:
        replacement = await claim_job(s, "worker-b", now + timedelta(seconds=121))
    assert replacement is not None
    assert replacement.job_id == claimed.job_id
    assert replacement.lease_token != claimed.lease_token
```

Also assert independent-session concurrent enqueue yields one active job, another user gets a different job, identical request replay survives Redis flush, and `complete_stage` with the old token returns false and writes nothing.

D1a adds a real HTTP identity contract test using the existing session fixture and a real test User, not a browser-rounded number:

```python
# tests/data/test_identity_contract.py
from hyperion.auth.session import create_session
from hyperion.config import get_settings

async def test_steam_id_transport_preserves_every_digit(api_client, db_factory):
    from hyperion.auth.models import User
    steam_id = 76561198000001001
    async with db_factory.begin() as session:
        user = User(steam_id=steam_id)
        session.add(user)
        await session.flush()
        generation = user.auth_generation
    cookie = await create_session(steam_id, auth_generation=generation)
    api_client.cookies.set(get_settings().session_cookie_name, cookie["value"])
    response = await api_client.get("/me")
    assert response.status_code == 200
    assert response.json() == {
        "steam_id": "76561198000001001",
        "account_incarnation": str(generation),
    }
    assert '"76561198000001001"' in response.text
```

The D1a API fixture uses real auth/session dependencies plus the guarded test DB dependency and fakeredis; it never installs a production auth bypass. Add matching serializer assertions for public profile/legacy recommendation DTOs and shared fixture identity; exported downloadable JSON also uses exact decimal strings even though UserExport holds internal integers. Run `uv run pytest tests/data/test_identity_contract.py -v` and require a precise string assertion, not numeric equality after a float conversion.

- [ ] **Step 2: Run the tests and capture the expected missing-service/schema failures.** From `X:\Projects\Hyperion\backend`, after the execution checkout is selected:

```powershell
if (-not $env:TEST_DATABASE_URL) { throw 'Start the P0/D1a per-run isolated test environment first' }
uv run pytest tests/data/test_migrations.py tests/data/test_sync_jobs.py -v
```

The dedicated database is provisioned through the early P0/D1a helper using hyperion_test_<12lowerhex> and a unique Compose project; this task never substitutes production credentials when unavailable or waits for final Q1 orchestration. test_migrations.py uses that isolated empty DB and subprocess upgrades0009→head, verifies the single head0012 and all named constraints, inserts retained legacy rows before upgrade, tests downgrade to0009/re-upgrade on that disposable DB, and compares retained rows exactly. Guard tests pass hyperion, hyperion_test, a mismatched run ID, and an otherwise valid name on mismatched project metadata and assert failure before connection-side destructive actions.

- [ ] **Step 3: Implement schema, durable worker and stage outcomes.** Start from these transaction patterns, retaining SQLAlchemy typing and named constraints:

```sql
SELECT id FROM sync_jobs
WHERE (status='queued' AND available_at<=:now)
   OR (status='running' AND lease_until<:now)
ORDER BY available_at, requested_at
FOR UPDATE SKIP LOCKED LIMIT 1;

UPDATE sync_jobs SET lease_until=:new_until
WHERE id=:job_id AND status='running' AND lease_token=:lease_token;
```

Lock the user row in the final stage transaction, confirm job/token, and atomically write stage data, bump ingestion revision, store observations, and checkpoint success. Reuse the job's stable snapshot_at, so crash/retry does not append a second same-run snapshot. Import stages can commit independently; only successful stages advance their own last_success. Recent-stage failure must not clear last-good recent fields. Enforce source Steam IDs match the selected user on every parsed row and on summary identity. Reject negative playtime and impossible/future timestamps before profile inference; quarantine as coverage errors rather than manufacture sessions.

Refactor achievement outcome into attempted/succeeded/failed/achieved-row counts; catch only expected provider/parse exceptions per app, preserve typed blocked/no-schema/transient distinctions, checkpoint per-app outcomes/due dates and continuation cursor durably, and let unexpected programming errors fail the work unit with sanitized external detail. Empty no-schema is a successful no-data case; private/denied is blocked. A cycle remains partial while due slices or unresolved failures remain, even if its first50 apps succeeded; achievement last_success advances only on the documented complete eligible cycle, with individual app timestamps always available. The worker budget is one HTTP request start per second process-wide and max50 apps per claimed slice; continuations share the same generation fencing/retry/rate budget as the first slice. Redis enforces a shared token bucket/cooldown across workers. A provider429 sets cooldown from bounded Retry-After (1..900s). Transport retries are bounded inside the provider client; work-unit retries start after exhausted transport retries. Redis unavailable pauses outbound work with provider_unavailable rather than bypassing budget. Postgres remains the source of truth.

CLI entrypoint is `uv run python -m hyperion.sync worker`; `--once` claims/processes one due job for tests. Existing `ingestion ingest` and `achievements` commands enqueue/run through this job service for an explicit CLI Steam ID or the existing configured ID; HTTP never reads Settings.steam_id. First-login callback enqueues a job after the user is committed; an enqueue failure preserves login and returns the UI's missing-data/manual-retry state. A worker scheduler tick enqueues one daily sync only for existing active linked users; achievements refresh at most weekly unless requested after a material library change. Weekly snapshot writes occur only when no valid snapshot exists within seven days; current library rows can refresh daily without duplicating historical snapshots. Add a `write_snapshot:bool=True` keyword to write_ingestion for the worker to control this explicitly. DB coalescing prevents competing scheduler ticks. Disable scheduler by config during fixture tests. Retain weekly history365days.

- [ ] **Step 4: Implement profile cache seam and fail the staleness test before wiring callers.**

```python
# tests/data/test_profile_cache.py
from datetime import UTC, datetime
from hyperion.data_versions import bump_ingestion_revision
from hyperion.profile.service import get_profile_snapshot

async def test_revision_invalidates_profile_without_mutating_old_snapshot(db_factory, account_generations):
    at = datetime(2026, 10, 15, 12, tzinfo=UTC)
    async with db_factory.begin() as s:
        before = await get_profile_snapshot(s, 101, at,
            expected_auth_generation=account_generations[101])
    async with db_factory.begin() as s:
        await bump_ingestion_revision(s, 101,
            expected_auth_generation=account_generations[101])
    async with db_factory.begin() as s:
        after = await get_profile_snapshot(s, 101, at,
            expected_auth_generation=account_generations[101])
    assert after.snapshot_id != before.snapshot_id
    assert after.ingestion_revision == before.ingestion_revision + 1
    assert before.profile_version != after.profile_version
```

Build a missing observed-profile version on demand for the first private release, rebuild it at sync completion, and use a UTC-day fallback on reads. No second job type is needed. Read confirmed timezone and projected declarations through D2's preference service once available; the initial schema slice can query the same ORM rows directly before D2 integration, but it must use the same defaults/revisions. A unique version key collapses concurrent builds; recheck ingestion/declared-input/catalog/builder versions and timezone before publishing, retry once on changed inputs, then return409 inputs_changed with a retry hint. Do not rebuild unchanged observations for facet-only or state-only changes; invalidate/rebuild their ranking-view cache instead. Profile build failures retain previous immutable rows and mark profile partial; they do not mark library import failed. R replaces direct builder calls in ranking; D1 replaces them in `/profile` and narration routes through `get_profile_snapshot`. Ensure no response leaks embedding fields. Add tests proving a facet-only/state-only edit preserves the observed snapshot, a timezone/declared-input edit changes it, and the ranking run key changes in both cases.

Key the IDF in-memory cache by catalog version, not process lifetime. Every successful catalog write batch that changes tags/embeddings/scoring metadata bumps catalog generation transactionally; a no-op or rolled-back write does not. Old bounded cache entries may be evicted; no Redis vector storage is introduced.

- [ ] **Step 5: Verify provider failure and worker restart behavior with mock HTTP plus real DB.** Add tests that seed a previous successful import and serve a missing response.games, a valid explicit empty library,429, malformed timestamps, partial achievement failure, and a mismatched summary Steam ID. Assert preserved rows and unchanged failed-stage last_success. Kill a subprocess worker after fetch but before checkpoint via a test-only injected callback, reclaim its expired lease, and assert one snapshot per game/job. Seed121 eligible apps, fail one early app, process50 then restart the worker, process continuation slices, and assert every eligible app attempted, successful apps not starved/repeated ahead of untouched due apps, the failed app retried within its budget, and whole-cycle status/counts remain accurate. Repeat with an erased/re-created account and confirm old-generation continuation cannot write. Inject DB-commit/profile-build failures and assert no partial stage transaction and truthful profile status. Test only achieved/timestamped unlocks contribute to corresponding coverage counters.

```powershell
uv run pytest tests/data/test_sync_jobs.py tests/data/test_sync_worker.py tests/data/test_profile_cache.py tests/data/test_sync_routes.py tests/ingestion -v
uv run ruff check
uv run ruff format --check
uv run mypy
```

**Acceptance/failure handling:** sync works for users101/202 in separate sessions with no Settings ID crossover; restart restores queued/expired work; partial errors retain data; no permanent skip hides DB failures; `/profile` reports stale/partial provenance honestly. Document host service command, restart policy, health query, safe manual retry, backlog/expired-lease counters, and API versus worker lifecycle. Log job ID/stage/attempt/duration/counts/error class without persona/library/event-note contents. If provider credentials are absent, job becomes blocked with a corrective code; private UI remains usable with its saved last-good run.

- [ ] **Step 6: Review and commit this task's cohesive schema/worker/profile slices.** D1 may use separate schema and worker commits for review, keeping the single linear revision chain. Stage only the paths owned above and the reviewed migration additions; commit `feat: add durable private sync and versioned profile inputs`.

### Task D2: User-correctable preferences and library state

**Files — create:** `backend/src/hyperion/preferences/{__init__,contracts,schemas,service}.py`, `backend/src/hyperion/routes/preferences.py`, `backend/src/hyperion/routes/library.py`, `backend/tests/data/test_preferences.py`, `backend/tests/data/test_game_state.py`, `backend/tests/data/test_correction_routes.py`.

**Files — modify:** `backend/src/hyperion/decision/preferences.py` (retain pure `FacetPreferences.adjust_score`, remove runtime hardcoded lookup after seed), `backend/src/hyperion/routes/exclusions.py` (compatibility adapter). D1 owns ORM changes and main.py registration. R owns unified ranking consumption in `decision/service.py` and `recommender/engine.py`.

**Interfaces:**

- Consumes D1 user/version rows and preference/state ORM tables, session/CSRF dependencies, existing facet vocabulary and pure multiplier.
- Produces `get_preferences(session,steam_id)->PreferencesOut`, `replace_preferences(session,steam_id,expected_revision,facet_weights,*,timezone=None,typical_available_minutes=None)->PreferencesOut`; optional keyword defaults support neutral declarations in service tests, while the HTTP DTO requires the full replacement fields.
- Produces `get_game_state(session,steam_id,app_id)->UserGameState`, `replace_game_state(session,steam_id,app_id,expected_revision,state)->UserGameState`, `list_game_states(session,steam_id)->dict[int,UserGameState]`.
- Produces domain exceptions `RevisionConflict(current_revision:int)`, `UnknownFacet`, `UnknownCatalogGame`; routes map them to409/422/404.

- [ ] **Step 1: Write actual revision/tenant tests, then run them red.**

```python
from hyperion.preferences.service import (
    RevisionConflict, get_preferences, replace_preferences,
)
import pytest

async def test_stale_preference_edit_cannot_overwrite_another_tab(db_factory, account_generations):
    async with db_factory.begin() as s:
        updated = await replace_preferences(s, 101, 0, {"jrpg": 1.2},
            expected_auth_generation=account_generations[101])
    assert updated.revision == 1
    with pytest.raises(RevisionConflict):
        async with db_factory.begin() as s:
            await replace_preferences(s, 101, 0, {"jrpg": 0.5},
                expected_auth_generation=account_generations[101])
    async with db_factory() as s:
        own = await get_preferences(s, 101,
            expected_auth_generation=account_generations[101])
        other = await get_preferences(s, 202,
            expected_auth_generation=account_generations[202])
    assert own.facet_weights == {"jrpg": 1.2}
    assert other.facet_weights == {}
```

```powershell
uv run pytest tests/data/test_preferences.py tests/data/test_game_state.py -v
```

- [ ] **Step 2: Implement conditional writes and bounded DTOs.** `expected_revision=0` uses insert-on-conflict-do-nothing then checks rowcount; later revisions use `UPDATE ... WHERE revision=:expected RETURNING ...`, never read-then-unconditional-update. Preference revision increments on a changed preference; declared_input_revision increments only for a changed timezone or declaration used by profile projection. Game-state writes increment state_revision. Counter changes are atomic with their mutation. For unchanged normalized values return the existing row without a new revision; stale expected_revision still409. Reject NaN/infinity, unknown facets, unknown status, overlong note, and unknown fields before SQL. Scope every read/update by authenticated user. Writes check/lock the still-existing user before commit to coordinate D5.

```sql
UPDATE user_preferences
SET facet_weights=:weights, revision=revision+1, updated_at=:now
WHERE steam_id=:steam_id AND revision=:expected_revision
RETURNING revision, facet_weights;
```

Hardcoded Dennie seed in0011 must be exactly: netherrealm_cinematic_fighter0.4, traditional_2d_fighter1.3, anime_fighter1.3, tag_fighter1.3, arena_fighter1.1, jrpg1.2, action_rpg1.2, open_world_rpg1.15, party_based_rpg1.15, tactical_rpg1.15. Preserve an existing saved preference row; other users remain neutral. Copy existing explicit exclusions once, retaining platform/note in compatibility fields if present; exclusion GET/POST/DELETE adapters reflect the same state source afterward. Do not auto-seed interests from playtime or legacy feedback.

- [ ] **Step 3: Add route security tests with real session and CSRF.** Follow existing session creation/token helpers, but use D1's real DB session dependency for persistence. Test unauthenticated401, missing/invalid CSRF403, attempted user ID/body extra422, stale revision409, unknown app404, neutral reset200, and two independent users. A game state `playing` with `enjoyment=null` remains user-report data and leaves OwnedGame unchanged. Exercise undo by PATCHing a prior state with the current revision. Assert successful corrections change the next run's input revisions and require no force-refresh quota.

- [ ] **Step 4: Verify and hand off typed contracts to R/U.**

```powershell
uv run pytest tests/data/test_preferences.py tests/data/test_game_state.py tests/data/test_correction_routes.py tests/routes/test_exclusions.py tests/decision/test_preferences.py -v
uv run ruff check
uv run mypy
```

**Acceptance/failure handling:** feedback stops being the only correction channel; preferences and explicit game state can be read after a reload; changes affect both ranking surfaces when R3 integrates them. A failed save leaves the previous version intact. Conflict copy tells the UI to reload current state and reapply the user's edit; never silently retry an overwrite.

- [ ] **Step 5: Commit:** `feat: persist correctable preferences and game state` with only D2-owned paths and D1-reviewed schema changes if any.

### Task D3: Saved runs, impression provenance, and quota-correct replay

**Files — create:** `backend/src/hyperion/recommendation_runs/{__init__,schemas,service,repository}.py`, `backend/src/hyperion/routes/recommendation_runs.py`, `backend/tests/data/test_runs.py`, `backend/tests/data/test_run_routes.py`, `backend/tests/data/test_run_quota.py`.

**Files — modify:** `backend/src/hyperion/routes/recommend.py`, `backend/src/hyperion/routes/decision.py` (compatibility wrappers only; legacy feedback stays), `backend/src/hyperion/entitlements/quota.py`. D1 handles ORM/migration/main registration; R owns `recommender/contracts.py` and `generate_ranked_run`.

**Interfaces:**

- Consumes D1 ProfileSnapshot/version helpers, D2 preference/state services, R `generate_ranked_run(session,steam_id,request,inputs)->GeneratedRun` and serialized contract version. Construct RankingInputs with the route's session-captured `auth_generation:UUID`, `library_synced_at:datetime|None` and `achievement_synced_at:datetime|None` from successful stage timestamps, confirmed timezone from preferences, active dismissals/digest from D4, and R's PilotFlags defaults off. Never substitute attempted sync timestamps or a newly loaded replacement account generation for the request's captured identity.
- Produces internal `create_or_reuse_run(session_factory,steam_id,request,generate,now)->RunResult` (`RunResult.created:bool`, `RunResult.run:RunOut`), `get_run(session,steam_id,run_id)->RunOut|None`, `get_current_run(session,steam_id)->RunOut|None`, and `build_run_response(session,steam_id,run,now)->RunEnvelope`. Every successful POST/GET/replay handler calls build_run_response with current DB quota/current versions/active-dismissal expiry; it never sends internal RunResult or a bare RunOut directly. Response DTOs in schemas.py are RunEnvelope, QuotaOut and RunFreshnessOut with the exact field shapes in the canonical contract above.
- Produces `count_successful_forced_runs(session,steam_id,utc_day)->int` in quota.py; same-user lock serializes quota-affecting writes. No independently mutable Redis success counter decides entitlement.
- Produces persistence rows and get_owned_impression(session,steam_id,run_id,impression_id) for D4. D1a/R2a produce docs/contracts/fixtures/private-api-v1.json as the early producer-contract gate, with roots .identity/.sync_status/.preferences/.game_state/.run/.event_receipt/.errors/.event_examples. The .run fixture is the public RunEnvelope, with the immutable object at .run.run and live quota/freshness siblings; D3 validates/extends that persisted-run example, and D2/D4 supply their examples serially through the integration fixture owner. The identity fixture uses exact decimal strings. Event examples include dismissed_this_run/dismissed_until_tomorrow. Fixture data is fabricated with no personal Steam history. U1 imports this artifact after D1a rather than waiting for D3 implementation.

- [ ] **Step 1: Write idempotency/cache tests against a small real generated-run fixture.** The test module creates a `GeneratedRun` from R's contract with one candidate/item(app730), fixed policy_version `test-policy1`, explicit evidence source/user state versions, no external I/O. The fixture is local to `test_runs.py` and imported by quota tests; do not create another ranking engine in tests.

```python
from datetime import UTC, datetime
from uuid import uuid4
from unittest.mock import AsyncMock
from hyperion.recommendation_runs.schemas import RunCreate
from hyperion.recommendation_runs.service import create_or_reuse_run

async def test_request_replay_reuses_immutable_run(db_factory, generated_run, account_generations):
    request = RunCreate(request_id=uuid4(), mode="playstyle", force_refresh=True)
    generate = AsyncMock(return_value=generated_run)
    at = datetime(2026, 10, 15, 12, tzinfo=UTC)
    first = await create_or_reuse_run(db_factory, 101, request, generate, at,
        expected_auth_generation=account_generations[101])
    again = await create_or_reuse_run(db_factory, 101, request, generate, at,
        expected_auth_generation=account_generations[101])
    assert first.run.run_id == again.run.run_id
    assert again.created is False
    assert generate.await_count == 1
```

```powershell
uv run pytest tests/data/test_runs.py tests/data/test_run_quota.py -v
```

- [ ] **Step 2: Implement two-phase generation with transactional finalization.** First read a consistent input set and derive the generation-scoped cache key; return an existing matching-generation request/cache match before generation. Generate from captured versions without a long-lived user lock or external provider calls. At finalization open a short transaction, lock User, compare expected_auth_generation from the authenticated request to the current User generation, then check captured input versions and recheck request/cache keys. A missing/different generation fails401 without regeneration; never attach old in-flight work to a re-created account. An input-version conflict within the same generation may reload/regenerate once, then409 inputs_changed if contention persists. For explicit force_refresh, check persisted successful forced-run count under this lock and fail429 before persisting if exhausted. Atomically insert run with captured generation, bounded candidate snapshot, impressions, and request alias. This transaction is the success/charge boundary.

Canonical hash serializes sorted JSON with finite numbers and explicit defaults, excluding transport-only formatting. Same request ID with changed mode/context/force flag409. A new nonforced request whose cache key matches adds a request alias and returns the same immutable run and impression IDs inside a newly computed live envelope. Different force-refresh requests can create new runs; same force-refresh request is a replay. Avoid accidental cache reuse for force-refresh. Do not count a failed generation or a transaction rollback. After any successful POST, including cache reuse or replay, update last_requested_at/current pointer under the generation check; failed POST and GET never move it. Current ordering uses this request-success metadata, not immutable run creation time. The pointer and live quota/freshness are not part of the immutable snapshot.

JSONB snapshot limits: <=300 candidates, <=24 unique presented items, <=10 anchor summaries, <=4MiB encoded run snapshot, explanation notes <=500 characters each and <=20 run notes. CandidateTrace includes the bounded catalog snapshot: name/tags/facets/384-dimensional embedding or null/review evidence/HLTB/ownership/verified series or semantics references plus component features before diversity. This preserves deterministic ordering/diversity replay within the captured candidate set, not just a catalog-version label. The repository rejects contract overflows before DB commit with an internal contract-error log and502 sanitized response; never silently truncate winner evidence. Impressions preserve presentation order and shown reason exactly as served, along with schema/policy/catalog/builder/profile/input versions. Snapshot JSONB is validated through R's versioned types on write and read. Historical responses retain original content and expose current staleness separately. active_dismissal_digest joins the cache key and the captured provenance.

Persist GeneratedRun.sampling_seed with the run/config snapshot: R derives ordinary seed from generation/versionkey/ordinary and a forced seed additionally from forced/request_id. A new forced ID bypasses ordinary reuse and may provide a deterministic alternate sample; replaying that forced ID preserves its original seed/run and charges once. Stored seed and bounded vectors/features support ordering/diversity replay without rerunning mutable catalog retrieval.

- [ ] **Step 3: Convert old generation routes to compatibility adapters.** Keep their documented response shapes while obtaining results from a saved run. Legacy requests without request IDs receive a server request ID and preserve old refresh behavior explicitly; they must not call Redis quota plus new DB quota. Do not expand client-supplied narration shown-fact trust: narration can accept a run/impression reference on the new path and load server facts; retain legacy narrator route temporarily with its current bounded validation until U migrates callers. R owns generation semantics and evidence wording; D3 only persists/adapts them.

- [ ] **Step 4: Pin errors, isolation, and quota with real transactions.** Test two concurrent same-ID requests => one run/one charge; different payload/same ID=>409; same inputs/new nonforced ID=>reuse/free; context or correction change=>new/free; third successful forced run allowed and fourth429 using configured limit3; failed generator/commit/empty unusable output=>no charge; UTC midnight resets count; GET current/by-ID=>free; another user's run=>404; user correction between generation/finalization=>retry against new version or409, never stale overwrite. Add live-envelope regressions: create runA(used1), create forced runB(used2), replay A's request and assert A's same immutable run plus live used2/remaining1; GET A has the same live counters, and next-day GET has used0 with unchanged run. An input correction or until-tomorrow expiry sets matches_current_inputs=false and a reason on historical GET, then a new free POST yields a matching current run. Current follows cached/replayed successful POST; failed POST and historical GET leave it unchanged. Assert429 contains the same QuotaOut fields and exact retry_after_seconds/header. Empty unusable output returns409 no_eligible_candidates with a corrective reason and is not a successful forced run; missing profile yields409 sync_required. Schema rejects forged score/rank/reason/user fields. Replay scoring/diversity from the captured candidate snapshot and assert stored order; do not promise retrieval replay against an evolving catalog.

```powershell
uv run pytest tests/data/test_runs.py tests/data/test_run_routes.py tests/data/test_run_quota.py tests/security/test_quota.py tests/security/test_recommend_skeleton.py tests/decision/test_routes.py -v
uv run ruff check
uv run mypy
```

Update old quota tests to assert the agreed successful-refresh contract rather than preserving precharge defects. Explain the behavior change to Q3 for SECURITY.md.

Add `test_old_unchanged_source_does_not_regenerate_current_day_run`: seed a successful library import older than seven days; generate one run for today's UTC input bucket with source-warning notes; GET current repeatedly and assert matches_current_inputs=true, stale_reasons empty, warning remains, and no generator call occurs. POST a new force_refresh=false request with the same unchanged versions/day and assert the same run ID, no new persisted run, and no quota charge. The UI shows sync guidance for this state. Then bump the ingestion revision through a successful sync and assert profile_changed invalidates the old run once and one subsequent free POST yields a matching run. An age-only warning must never produce a POST→same run→still mismatched→POST loop.

**Acceptance/failure handling:** a saved decision survives browser/process restart and scorer changes; every feedback target has a server-authored immutable impression. A failed save returns an error so the UI cannot display an unpersisted actionable run as saved. Redis cache loss does not lose runs/idempotency or grant extra DB-authoritative forced refreshes. A run contains enough captured evidence to audit why it appeared, with explicit limits on exact ranking replay.

- [ ] **Step 5: Commit:** `feat: save recommendation runs with provenance and safe refresh accounting`.

### Task D4: Distinct intentions, reports, observations, and feedback read path

**Files — create:** `backend/src/hyperion/recommendation_events/{__init__,schemas,service,read_model}.py`, `backend/src/hyperion/routes/recommendation_events.py`, `backend/tests/data/test_events.py`, `backend/tests/data/test_observation_links.py`, `backend/tests/data/test_event_routes.py`.

**Files — modify:** `backend/src/hyperion/routes/decision.py` only to document/deprecate legacy feedback and keep it separate; D1's sync service calls `record_sync_observations` at a successful stage transaction. D1 owns ORM/schema changes. Do not edit UI or ranking policy from this task.

**Interfaces:**

- Consumes D3 owned-impression lookup, immutable run metadata, D1 activity observations and user feedback revision.
- Produces `record_event(session,steam_id,run_id,event_request,now)->EventReceipt`, `list_run_events(session,steam_id,run_id)->list[EventOut]`.
- Produces `record_sync_observations(session,steam_id,job_id,before,after,observed_at)->int` with only bounded successful-import deltas; first-ever user import is baseline.
- Produces `summarize_outcomes(session,steam_id,run_id)->RunOutcomeSummary`, exposed as authenticated `GET /recommend/runs/{run_id}/events`. Return typed event records (including dismissal reason/scope/expires_at) plus separate intent/report/observation groups; never one synthetic conversion field. Produces `get_active_dismissals(session,steam_id,now)->ActiveDismissals` with app-ID frozenset and SHA256 digest of active(app_id,expiry,event_id) tuples; D3 passes these into R RankingInputs.

- [ ] **Step 1: Write event replay/source/ownership tests, then run them red.**

```python
from datetime import UTC, datetime
from uuid import uuid4
from hyperion.recommendation_events.schemas import EventCreate
from hyperion.recommendation_events.service import record_event, list_run_events

async def test_intended_play_is_not_a_started_outcome(db_factory, saved_run, account_generations):
    event = EventCreate(event_id=uuid4(), impression_id=saved_run.impression_id,
                        kind="intended_play")
    at = datetime(2026, 10, 15, 12, tzinfo=UTC)
    async with db_factory.begin() as s:
        await record_event(s, 101, saved_run.run_id, event, at,
            expected_auth_generation=account_generations[101])
    async with db_factory.begin() as s:
        replay = await record_event(s, 101, saved_run.run_id, event, at,
            expected_auth_generation=account_generations[101])
    async with db_factory() as s:
        events = await list_run_events(s, 101, saved_run.run_id,
            expected_auth_generation=account_generations[101])
    assert replay.replayed is True
    assert len(events) == 1
    assert events[0].kind == "intended_play"
    assert events[0].source == "user_report"
    assert all(e.kind != "started_reported" for e in events)
```

`saved_run` is the D3 fixture creating one persisted owned run/impression under user101; it is not a MagicMock with `added_rows`. Add the fixture in `tests/data/conftest.py` through D1 fixture owner using D3 service.

- [ ] **Step 2: Implement event ledger validation/idempotency.** Source is mapped server-side from the enum; observed kinds are excluded from client DTO. Derive all shown facts from owned impression; store only the immutable impression/run reference and minimal event facts rather than duplicating full snapshots. Same event ID compares canonical kind/impression/note/reason/scope; equal=>replay200, changed=>409. Conditional unique insert handles races. Atomically bump feedback_revision for a newly accepted user report; client visibility/Why/store interactions do not alter ranking input versions. Until-tomorrow dismissal also bumps state_revision and captures the server-calculated expiration. This-run dismissal is a view filter returned by events GET. Event receipt never changes imported playtime or automatically turns intentions into game state. D2 explicit PATCH is the persistent correction mechanism.

- [ ] **Step 3: Add truthful observation join and feedback read path.** An observation includes baseline and resulting playtime or ownership membership plus import job ID; its observed_at is import time, not fabricated session start. Select earlier impressions for that user/app within30days, linking the latest eligible one for presentation with an attribution label `temporal_association`; retain independent event rows. No first-import observations, no negative-playtime delta observation, no purchase inference from first ownership, and no enjoyment inference from repeated play. Legacy rows appear in a separate legacy list with original values and provenance; no promotion to the new ledger. The run events GET allows UI outcome confirmation/reload and QA inspection of what was actually saved.

- [ ] **Step 4: Verify misuse and denominator correctness.** Route tests cover401/403, own run/foreign impression mismatch404, extra forged facts422, server observation kind422, unknown kind422, note length422, duplicate replay200, changed replay409, independent-user equal event UUID allowed, transactional failure leaves feedback revision unchanged. Test this-run dismissal survives event GET/reload without mutating saved run, until-tomorrow is excluded from a new free run, expiry changes active digest even without worker ticks, timezone DST boundaries use ZoneInfo, and unknown timezone uses UTC. Observation tests cover baseline, positive playtime delta, stale provider values, rollback, duplicate job processing, and attribution time ordering. Analytics distinguish cards issued, client visible reports, intended action, started report, enjoyed report, returned report, and imported activity; they never call every issued card a viewed impression.

```powershell
uv run pytest tests/data/test_events.py tests/data/test_event_routes.py tests/data/test_observation_links.py tests/decision/test_routes.py -v
uv run ruff check
uv run mypy
```

**Acceptance/failure handling:** the current Playing tonight mistake becomes intended_play only through U4; later actual-start/enjoyed/returned reports are distinct and inspectable after reload. A failed event save remains retryable with its original event ID. Legacy played/wishlisted is preserved and explicitly unverified; event history is not rewritten when a user changes current state.

- [ ] **Step 5: Commit:** `feat: record distinct recommendation intentions and outcomes`.

### Task D5: Export, erasure, retention, and no-resurrection integration

**Files — create:** `backend/src/hyperion/privacy/{__init__,service,retention}.py`, `backend/tests/data/test_privacy.py`, `backend/tests/data/test_erasure_races.py`, `backend/tests/data/test_retention.py`, `docs/runbooks/private-data-lifecycle.md`.

**Files — modify:** `backend/src/hyperion/routes/me.py`, `backend/src/hyperion/auth/{deps,session}.py`, `backend/src/hyperion/sync/worker.py` (retention tick and finalization call), `backend/src/hyperion/recommendation_runs/service.py` (finalization guard). These finalization changes are narrow integration patches after their original owners hand over. D1 owns schema changes; Q3 owns final SECURITY.md edits.

**Interfaces:**

- Consumes all D schemas, authenticated CurrentUser, Redis session lifecycle, D1/D3 finalization locks.
- Produces `export_user_data(session,steam_id)->UserExport`, `erase_user_data(session_factory,redis,steam_id)->ErasureReceipt`, `prune_expired_data(session,now)->RetentionCounts`.
- Produces `destroy_user_sessions(steam_id,*,expected_auth_generation:UUID)->None`; new sessions maintain a Redis set `user_sessions:{steam_id}:{auth_generation}` of opaque session IDs. Transitional deletion scans only the existing session namespace and checks payload user/generation to revoke old-generation sessions lacking the index; use SCAN, never KEYS, and never log session values. Existing generation-less sessions are invalid after the D1a rollout and may be cleaned without creating a replacement generation.

- [ ] **Step 1: Write coverage and isolation tests, then run them red.** Create user101 with one row in every owned table, including legacy feedback/platform identity/exclusion, an active job, saved profile/run/impression/event, and observation; create equivalent user202 rows and a shared catalog game.

```python
from hyperion.privacy.service import erase_user_data, export_user_data

async def test_export_and_erasure_cover_every_owned_table(
    db_factory, fake_redis, complete_user_data, account_generations,
):
    async with db_factory() as s:
        bundle = await export_user_data(s, 101,
            expected_auth_generation=account_generations[101])
    assert bundle.schema_version == 1
    assert bundle.preferences["facet_weights"] == {"jrpg": 1.2}
    assert len(bundle.recommendation_events) == 1
    assert bundle.legacy_feedback[0]["provenance"] == "legacy_client_report"
    await erase_user_data(db_factory, fake_redis, 101,
        expected_auth_generation=account_generations[101])
    async with db_factory() as s:
        other = await export_user_data(s, 202,
            expected_auth_generation=account_generations[202])
    assert other.steam_id == 202
    assert other.owned_games
```

The fixture `complete_user_data` is defined in this test module with real ORM inserts for the rows above and returns the seeded identifiers; it does not rely on production users. Extend assertions with SQL table counts proving every user101 row removed, every user202 row unchanged, and catalog/shared achievement percentages retained.

- [ ] **Step 2: Implement owner-scoped export.** GET /me/export returns downloadable JSON with schema_version/exported_at and all user-owned raw imports, unlocks, snapshot rows, profile snapshots, preferences, game states, exclusions, linked identities, jobs, per-app achievement coverage/cursors, run requests/runs/impressions/events, activity observations/links, and original legacy feedback. Extend complete_user_data/test_privacy to seed/export/erase coverage rows and unfinished continuations. Include internal profile vectors in this explicit owner's export if retained; omit them in ordinary profile/run responses. Never export provider credentials, application secrets, Redis session identifiers, CSRF/nonce values, or other users' rows. For this private dataset, bounded in-memory JSON is acceptable with a25MiB ceiling; above it return413 with manual export support instruction rather than truncating. Build the bundle in one repeatable-read transaction. Stable ordering and provenance labels support inspection.

- [ ] **Step 3: Implement erasure as one data transaction plus session revocation.** DELETE /me requires CSRF, locks User, checks the session-captured auth_generation, deletes that incarnation's user-owned rows, then User, and clears the cookie. New tables have FK cascades; explicitly delete legacy tables with no FK, particularly recommendation_feedback, in the same transaction. Shared catalog and achievement-percentage tables remain. Revoke indexed and transitional sessions and their nonce/CSRF keys plus that incarnation's user quota/rate/cache/sync-coalescing keys; remove only exact scoped namespaces, never shared/IP counters or a replacement incarnation's new session. Redis failure cannot roll back SQL deletion, so session validation checks User existence AND exact generation equality before accepting Redis state. A later same-Steam-ID login creates a new generation; old Redis sessions remain invalid. Return204 after SQL success and retry safe Redis cleanup through worker scanning of indexed sessions whose user/generation no longer matches; no durable copy of deleted game data is needed. Cleanup captures old-generation session IDs rather than deleting an entire new incarnation's user_sessions index. Do not invent a soft-delete window or email system for this private release.

Lock/check order is User then job/run finalization. D1 worker finalization validates job.auth_generation equals the locked User generation, the job still exists, and the lease token matches; D3 compares session-captured and RankingInputs generation with current User before version checks. If erasure wins first, late work cannot recreate rows; if an import commit wins first, erasure removes its rows afterward. A later login creates a new generation; old sessions/jobs/in-flight rankings cannot target it even if Steam ID and numerical revisions are identical. Do not silently recreate users or substitute the new generation in data services. Session Redis index namespaces include generation, e.g. user_sessions:{steam_id}:{auth_generation}, to keep asynchronous old cleanup from revoking a new login.

- [ ] **Step 4: Add bounded retention without deleting necessary references.** Defaults: sync jobs/request aliases30days after terminal finish; saved recommendation runs/request aliases/impressions/events/linked observations90days; activity observations without retained links90days; weekly playtime snapshots365days; unreferenced old profile snapshots30days. The latest active profile and any referenced profile snapshots survive. Activity observations retain immutable source job UUID as provenance without a cascading job FK, so pruning a30day job cannot delete90day evidence. Snapshot history pruning never alters current owned-game rows. The scheduler tick performs bounded batches of100 oldest records, cascading descendants consistently and reporting counts only. Preference/game state/current source data do not expire automatically. Legacy feedback is preserved until account deletion; it is excluded from automatic evidence conversion. Expired run GET404 is distinct from an available run with stale inputs; never serve orphaned event records. The review/Stage A gate can use user-approved external evidence artifacts, but analytics retention must not silently imply evidence will exist forever.

- [ ] **Step 5: Verify race conditions and security documentation truth.** Use barriers around mock provider fetch and rank generation: begin work, erase101, release barrier, assert old work fails closed and every owned table stays empty. Repeat with erase waiting behind a short import commit; assert imported rows removed. Add the exact erase→Redis-delete-failure→same-Steam-ID-relogin regression: capture session/job/RankingInputs generationA, erase while Redis delete raises, create/login generationB with reset revision counters, assert A!=B, new sessionGET /me200, old session401, old worker finalizefalse/no writes, old rank finalization401/no new run. Run delayed Redis cleanup and prove the new generationB session still works. Test sessions created before/after the new index and another user's session survives. Export includes ledger rows and original legacy values with string-safe HTTP provider IDs; no secret/session/CSRF strings appear. Retention preserves referenced snapshots, removes expired descendants/aliases, and leaves current state/other users untouched.

```powershell
uv run pytest tests/data/test_privacy.py tests/data/test_erasure_races.py tests/data/test_retention.py tests/auth tests/security/test_no_secret_leak.py -v
uv run ruff check
uv run ruff format --check
uv run mypy
```

Deliver to Q3 exact SECURITY.md updates: implemented DELETE versus prior documentation-only claim; export fields/owner authentication/size behavior; full cascade and explicit legacy cleanup map; session invalidation and failure recovery; sync/run finalization fencing; successful forced-run quota semantics; retention periods; vectors restricted to explicit owner export; continued Tailnet/private perimeter. Q3 verifies citations in the final integrated branch.

**Acceptance/failure handling:** owner export is complete and isolated; erasure removes user data even with in-flight work; stale sessions fail closed independently of Redis cleanup; no public-readiness claim follows from this task. Backup retention is documented separately in the runbook: deletion removes active data immediately, backups age out under the existing operator backup policy and must not be restored without replaying erasure records or a documented manual reconciliation. Do not promise immediate erasure from existing offline backups.

- [ ] **Step 6: Commit:** `feat: integrate recommendation data export and account erasure`.

## Integration gates and handoff evidence

- [ ] D1 supplies a single migration chain with a required (not skipped) real-Postgres result; model metadata and Alembic schema match.
- [ ] D2 demonstrates that two users and two concurrent edits remain isolated; both ranking consumers use the same explicit inputs after R3 integration.
- [ ] D3 saves a run generated by R, reloads it unchanged, retries the original request free, and verifies a successful force-refresh is the only quota charge.
- [ ] D4 records intended play, then a separately reported start/enjoyed/returned outcome and a separately labelled import observation; none is conflated in GET output or evaluation input.
- [ ] D5 exports/erases every owned table under an in-flight sync/run and proves no row resurrection.
- [ ] U/Q browser tests cover login→sync→profile correction→run→intent→actual report→reload, plus export/delete in the dedicated test environment. D agents supply API fixtures; Q owns browser orchestration.
- [ ] Q3 reconciles SECURITY.md and claim language with the actual integrated code. Stage A ≥3 acted-on discoveries remains a human evidence gate, independent of these engineering passes.

For task reports include owned commit/diff paths, test command and exact pass/fail/skip counts, real DB identity (test only), contract version changes, schema additions requested of D1, unresolved provider unknowns, and measured sync/run timings on the test fixture. No top-level claim of completion is justified by mock-only persistence tests or a skipped database suite.

## Planning self-review

Coverage: per-user reliable sync/freshness and worker recovery=D1; correction/write-read loop=D2; recommendation provenance/bounded snapshots and successful-refresh semantics=D3; distinct event/outcome meanings/legacy preservation=D4; profile cache seam=D1 with R1 builder integration; deletion/export/no-resurrection=D5. No new broker, data provider, training pipeline, billing, or public ingress is introduced.

Cross-lane contracts were agreed with R and U: D owns profile/preferences persistence contracts, R owns ranking contracts and generation, U owns frontend API functions. Central request fields and root task IDs supersede earlier draft surface/limit proposals. The code's existing broad skip-on-Postgres-errors fixture is deliberately not reused for the new required data tests. Implementation still requires normal branch integration and the central execution plan's review gates.
