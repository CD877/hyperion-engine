# Hyperion d3 implementation brief

Prepared only: dispatch supplies the actual reviewed base SHA, worktree and cleared dependencies. Do not choose another checkout or start dependent work prematurely. User authorized full delegated private-release development and routine reversible checks without approval stops. Read approved design and execution-amendments.md; A1-A9 override conflicting older section text.

Implement saved run persistence/current/history/idempotency/quota using frozen RankingInputs and generate_ranked_run seam. A1 scope is mandatory in normalization, hard filtering and run keys. A2 limited/no-observation profiles are usable for explicit either exploration; no hard successful-import gate. A7 generation claims precede expensive work, single-flight across independent sessions/account generations and bounded lease recovery. Preserve live quota/freshness outside immutable saved content. Correction-driven regeneration is free and deduplicated. Develop persistence with frozen stub if R3/R4 still active, then final integrated generator proof. D owns run and legacy HTTP adapters; R owns actual policy/generator. No separate scorer or auth bypass.

Consume actual sole-producer typed contracts and docs/contracts/fixtures/private-api-v1.json; no divergent DTOs. No helpers/subagents, unrelated refactors, raw-data commits, public publication, provider provisioning, or live-data tests. Use meaningful focused tests and one self-review; commit only owned changes. Write full report with commands/results/exact base/head/contract changes/limitations at docs/superpowers/execution/2026-10-15-hyperion/d3-report.md. Parent supplies independent scoped review and integration.

## Binding global constraints

- Source checkout is `X:\Projects\Hyperion`, baseline `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Reconcile a newer selected head before execution; never silently switch to another checkout.
- Preserve the existing untracked `validation-log.md` and any later user changes. No implicit resets, force pushes or production-data cleanup.
- Private Steam-first release; public ingress, payments, marketing email and B2B export remain separately gated.
- Keep the existing application/database stack and lockfiles. No additional broker, service split or frontend state framework.
- Identity comes from the server session. Mutations require CSRF. Steam IDs are strings over HTTP; `/me.account_incarnation` projects the internal `User.auth_generation` UUID. Fence sessions, jobs, in-flight runs and frontend caches by that account lifetime. Client score, rank, reason, user ID and observation source are never authoritative.
- Unknown values remain unknown. No invented session duration, inactivity-as-dislike, half-HLTB-as-completion, or score-as-confidence.
- All recommendation surfaces share candidate policy, preference/state inputs, ranking and evidence generation.
- First implementation work freezes contracts and baseline evidence. Production migrations have one owner and run only through an explicit command.
- Test databases are isolated and disposable. Required SQL tests must fail on infrastructure/setup/assertion errors; they must never silently skip.
- No private library, credential, raw personal export or model secret is committed to Git or sent to a reviewer unnecessarily.
- Product code and code fixes are delegated to subagents. Parent owns task readiness, contract decisions, integration and verification records.
- Four total agent slots: parent plus at most three children. Use focused briefs and bounded review; no worker spawns helpers or duplicate reviewers.


## Full HTTP integration reminder

CORE acceptance does not establish an appropriate empty-scope HTTP experience. During the real generator/route follow-on, distinguish a valid empty library/discovery selection and unavailable evidence/catalog from malformed GeneratedRun or infrastructure failure. A1 requires an explicit scope switch, never silent shopping fallback; A2 requires sparse-user exploration. No successful forced quota is spent for unusable/empty output. Freeze the concrete typed domain error/empty presentation seam with U3 when real R3/R4 outputs are available; do not surface a normal empty scope as an unexplained502 contract failure. Preserve immutable replay and current live envelope rules.

## Exact approved task section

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



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.

A10 is binding: read C execution/account-context-contract.md and account-context-review.md. D1b owns expected-incarnation/CSRF helpers, D2-D5 use strict new private dependencies, U1 transport captures originating-view scope, U2-U4 pass it, Q1 verifies two-page account switching, and Q2/Q3 document the limited legacy compatibility. New privacy endpoints never permit missing account context. Do not auto-rebind an old action after re-bootstrap.


Ruling: R2b retains frozen retrieve_candidates(session,inputs,request)->tuple[Candidate,...] as compatibility wrapper and adds an immutable detailed-result helper for R3 carrying candidates, notes, effective quotas/coverage and observed query/rejection/latency diagnostics — read-only preparation showed the tuple cannot represent required no_usable_evidence or coverage notes when empty — cost if wrong: one small internal value/helper, no new HTTP/identity DTO or mutable global. Observed diagnostics never enter seeds or scores. R2b owns a tiny recommender/version.py single-producer EVIDENCE_POLICY_VERSION="evidence-v1" (existing deployment allowlist value); wrapper/seed and future R3/D3 reuse it rather than importing an unimplemented policy module or duplicating version constants. Detailed helper may accept an explicit trusted policy_version. R3 owns eventual algorithm activation/version governance; clients never select policy flags.

R2b must consume reviewed D1b catalog.encoder.verified_encoder_version()->str|None and existing public-feature read/ensure/current-row conversion seam, not trust ENCODER_VERSION constant alone or duplicate canonicalization. Parent requested D1b expose narrow existing repository functions/aliases for source hash loading, immutable ensure, CatalogGame->CatalogFeatureData conversion. This is a dependency handoff, not permission to consume uncommitted D1b implementation.

Genuine-use activity handoff: D1b owns data_versions.record_app_activity(session,steam_id,now,*,expected_auth_generation)->None; it generation-locks existing user and advances last_active_at. Auth callback/login and explicit sync are recorded; canonical profile view is being added during D1b integration. GET/me bootstrap, sync-status polling, generic auth dependency and scheduler must remain inactive. D3/D4 record genuine run/view/actions through the existing helper in their generation-fenced transaction; no browser heartbeat or new app-entry service. Internal preference/state/profile SQL readers must not themselves count activity. Client focus/visibility bootstrap is identity validation, not reported play/use outcome.

Ruling: Execute D3 in its already-described persistence/stub-test seam as an independently reviewed CORE prefix, then complete HTTP/real-generator integration when R2b/R3/R4 and reviewed D1b helpers arrive — D1b fix/review temporarily gates retrieval's trusted feature/encoder seam while accepted D2/R2a ORM/DTO contracts already permit durable run/claim/quota work — cost if wrong: one explicit later integration checkpoint, no production synthetic scorer or stub route activation. D3 CORE owns repository/service/schemas/DB-success quota and focused real-transaction tests, with trusted explicit input/generate injection in tests. Legacy HTTP adapters/main and producer fixture remain untouched during CORE. Core acceptance cannot mark full D3/M1/M2 complete. Original implementer completes real input loader/routes/generator later. This preserves two production lanes and existing task requirement to develop persistence with frozen stub while ranking is active.

Ruling: D3 successful generator-session exit may commit immutable shared public CatalogFeature writes before private run finalization; R2b ensure_public_features is caller-transaction-owned and never commits internally — R2b candidates can introduce public feature hashes whose rows must exist before final run FK references — cost if wrong: harmless unreferenced public blobs may survive a later private generation/quota conflict and are eligible for shared retention. Validate GeneratedRun/bounds/feature references before public commit; generation failure rolls back. User-owned run/impression/request/current-pointer/quota/state writes remain exclusively in short generation-fenced final transaction. No private account resurrection/charge from public-cache commit. Add a real SQL new-feature/final-FK success and old-generation/failure private-boundary proof. No new schema/service.
