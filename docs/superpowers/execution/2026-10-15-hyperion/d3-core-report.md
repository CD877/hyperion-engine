# D3 core implementation handoff — 15 October 2026

Status: core ready for independent review. This is not full D3, M2, HTTP activation, ranking-policy acceptance, or a private release claim.

## Exact checkout and commits

- Selected checkout: `X:\Projects\Hyperion-worktrees\saved-runs`.
- Branch: `codex/hyperion-saved-runs`.
- Verified clean accepted base: `77adc0e8a9112c4e8f424704ec1023bc464f7f9b`.
- Implementation head: `0795633391a5b9a84c01173b21786025a36cb91a`.
- This report is a subsequent documentation-only commit. The final handoff message supplies its exact SHA.
- The source checkout, other worktrees, user/private data, migrations/schema, producer fixture, routes/recommend.py, routes/decision.py and main.py were not changed. No reset, push, provider call, production DB access, dependency installation/upgrade, or public operation occurred.
- D1b adoption was authorized after its acceptance; this coherent core intentionally retains its original base and explicit trusted loader. No uncommitted producer code was copied.

## Implemented core

`schemas.py` re-exports the sole frozen public RunCreate/RunOut/RunEnvelope/QuotaOut/RunFreshnessOut types. No alternate wire schema or policy/seed constant was introduced.

`create_or_reuse_run(session_factory, steam_id, request, generate, now, *, expected_auth_generation, input_loader=None)` takes server-authenticated identity and a trusted server loader. The loader must read a consistent already-built profile and current input/dismissal revisions without providers or expensive builds. `CapturedInputs` contains frozen RankingInputs and an explicit trusted policy version. Missing loader fails 503/run_inputs_unavailable. Missing real generator has no synthetic fallback. An actual limited-evidence zero-observation fixture supports explicit either scope with unknown ownership.

GenerationKey.normalized_key is the sole input-key normalizer. Scope participates in claims, cache identity and request payload hashing. Same request/payload replays immutable IDs; changed payload conflicts; ordinary matching-version reuse creates an alias free of charge. Forced IDs bypass ordinary reuse and retain the generator's exact sampling seed. Durable generation claims commit before expensive work, have 120-second renewable leases with 20-second renewal, token fencing, failed/expired recovery and a bounded two-second wait returning the frozen retryable generation_busy response. Independent SQL sessions demonstrate single flight. No User lock spans ranking.

A short final User lock rechecks the authenticated incarnation, claim token/expiry, current inputs and current UTC time. A same-incarnation input conflict gets one regeneration retry, then inputs_changed409. Missing/recreated accounts fail401 and are never recreated by the service. Day/dismissal expiry is rechecked after acquiring the final lock, including a midnight crossed while waiting for that lock.

Only a successful private transaction inserts the run, bounded candidate-reference rows, exact ordered impressions and request alias. That same lock serializes the DB-authoritative successful forced-run count. The configured daily limit defaults to3; concurrent distinct requests cannot exceed it. Empty output returns no_eligible_candidates409, and generator failure, rollback and cancellation do not create a successful charged run. The legacy Redis quota functions remain intact pending D3 HTTP compatibility migration; the new core never calls them.

Current follows successful POST aliases, including replay/cache reuse; failed POST and GET leave it unchanged. Equal supplied timestamps use monotonically ordered alias metadata without modifying immutable creation time. Generation-fenced get_run/get_current_run return owned historical content, and get_owned_impression exposes owned server-authored provenance for D4. Every build_run_response rechecks ownership and computes live quota/freshness separately from persisted content; source age alone stays a warning, not repeated regeneration. Midnight resets live counters without rewriting history.

Persistence uses TypeAdapter serialization plus finite canonical JSON on write/read, and rejects malformed/oversized snapshots with a logged static contract-error event and sanitized502. Bounds include <=300 candidates, <=24 unique presented items, <=10 vector-free anchor summaries, <=20 notes of <=500 characters, reason bounds and <=4MiB encoded private JSON including the duplicated impression/trace representations. Shared immutable CatalogFeature rows are referenced by hash and relational retention-protecting FKs; candidate vectors are not copied into run snapshots. Exact shown reasons, presentation order, seed, profile/builder/catalog/policy/input versions and source/dismissal provenance persist. Read validation checks issued evidence and public/private display-reference consistency. These tests prove persistence/order preservation, not replay of an unimplemented ranking algorithm.

## Coordinator ruling: shared-public generation transaction

R2b ensure_public_features remains caller-transaction-owned and must not commit internally. On successful generation D3 validates GeneratedRun, referenced feature rows, full prepared private content and bounds before committing the generator session's immutable public CatalogFeature inserts. ORM flush and SQL DML guards reject private writes and early commits; raw SQL is outside this trusted callable contract. These guards enforce the internal seam, not an adversarial SQL sandbox.

Only public blobs commit at that stage. The private rows are prepared in memory and inserted later under the final incarnation/input/quota lock. Generator errors or empty/malformed output roll back public writes. If finalization subsequently loses an incarnation/input/quota race, harmless unreferenced public blobs may remain for shared retention, but no private row or charge attaches to the erased account. Real SQL tests cover a newly inserted public feature satisfying the final FK, rollback on generator/empty failure, and retained-public/no-private behavior after concurrent erasure. No extra service or schema was added.

## Verification and observed failures

Used only this task's generated D0 target `hyperion-test-a347108611f6` / `hyperion_test_a347108611f6`, with guarded head migrations and independent-session db_factory. Credentials stayed in the generated local env file and were never printed or committed. No 0009 override, setup skip or sibling target was used.

The source root was explicit in every SQL command:

```bash
source /tmp/hyperion-test-a347108611f6.zlsiW1.env
cd /x/Projects/Hyperion-worktrees/saved-runs/backend
export PYTHONPATH="$PWD/src"
/x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest \
  tests/data/test_runs.py tests/data/test_run_quota.py \
  tests/data/test_producer_contracts.py tests/security/test_quota.py -q --tb=short
```

Final result: **57 passed in22.11s, no skips**. The original locked interpreter supplied dependencies only; selected source resolved from this worktree. Checks were bounded as dispatched; full application/HTTP/browser/ranking integration suites were not run or represented as passing.

From this checkout's backend directory:

- Locked interpreter `-m mypy`: **no issues in109 source files**.
- Locked interpreter `-m ruff check src/hyperion/recommendation_runs src/hyperion/entitlements/quota.py tests/data/test_runs.py tests/data/test_run_quota.py`: **passed**.
- Same paths with `-m ruff format --check`: **7 files already formatted** before the final test-only extension; that extension was then checked/formatted and included in the final57-test run.
- `git diff --check` and staged `git diff --cached --check`: **passed**.
- Approved Gitleaks8.30.1 executable hash was rechecked: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Staged redacted scan: **77.19KB, zero findings**, exit0. Commit hook repeated the staged scan successfully. Final commit-range scan is recorded in the final handoff.

Initial RED reached the real migrated DB and failed because the saved-run module did not exist. First implementation produced13 passing SQL tests. The single self-review then added meaningful failing regressions and fixed them: detached read changed issued notes was accepted; expiry during generation used the old as_of; a final User-lock wait across midnight used a pre-lock clock; newly ensured public features rolled back before the final private FK. Each was observed RED and passed in the final run. Initial fixture attempts to UPDATE immutable profile/run rows correctly failed at existing DB triggers; tests were corrected to insert a new profile or validate a detached loaded value, without disabling safeguards. Initial six mypy errors were fixed through narrow return typing/nullable-reference handling; no static suppressions were added. No unresolved observed test/static failure remains in this bounded core scope.

## Remaining gates for the original D3 implementer

1. Adopt exact accepted D1b helpers on the subsequently authorized base: real already-built profile/current-version loader, successful stage timestamps, current membership, confirmed timezone and genuine-use record_app_activity in the existing generation-fenced transaction. This core deliberately does not record activity through a duplicate helper.
2. Adopt R2b's sole EVIDENCE_POLICY_VERSION leaf and detailed retrieval/shared-feature helpers, then R3/R4's actual generate_ranked_run, deterministic ordinary/forced seed derivation, ranking/evidence policy and actual captured-candidate replay proof. Current fixture generators are confined to tests. No ranking quality or scorer replay claim is made.
3. Wire D4 active-dismissal digest/expiry and feedback provenance into the trusted loader; feedback revision remains audit-only and does not invalidate generation keys.
4. Implement strict A10/CSRF new run HTTP routes, live envelopes on all successful responses, current/history routing and exact errors/Retry-After headers, plus actual tests/data/test_run_routes.py. Activate main registration and legacy recommend/decision adapters only after the real generator exists; migrate legacy quota callers without double charging.
5. Serially update the producer-owned shared fixture through its integration owner, validate U consumers, and run the approved full D3 route/legacy/real-generator integration command. Core tests are not M2 evidence.

For Q3 SECURITY.md: the new saved-run service charges committed successful forced generations only, using SQL under the final User lock; replay, ordinary cache/correction generation, GET, busy/error/empty/rollback/cancellation are free. Account-generation fences, strict HTTP intent assertions, rate admission and successful-refresh quota are separate controls. Legacy Redis precharge behavior remains until the HTTP adapter migration and must not be described as fixed globally by this core commit.

## Independent-review correction: prepare/cache timing

The coordinator released a production writer lane after the independent review in `d3-core-task-review.md`. Correction base was verified clean `dbf53eef95ab5ca991c7c81a55b0ccd40825de43`; code correction is **`9024d594b37e5cee3539e050b56242ad546dc9a7`**. Only `recommendation_runs/service.py` and `tests/data/test_runs.py` changed in that code commit. Original accepted base and all deferred integration gates above remain unchanged. No HTTP/main/real-loader/dependency adoption occurred.

The Important finding was valid: ordinary cache hits bypass finalization, so refreshing time only in finalization left cache reuse and repeated claim polling vulnerable to a pre-lock/pre-boundary timestamp. `_prepare` now receives the clock, samples it immediately after acquiring User, and constructs the capture/cache/claim RunRequest from that instant. It returns that exact request with the captured inputs and claim; generation and finalization consume it unchanged. Every polling pass repeats this process. Same-ID historical replay is checked first and intentionally preserves its original immutable content, while successful request metadata uses current post-lock time.

Four new parameterized real-SQL cases use independent sessions and a controlled monotonic clock: existing ordinary cache plus a new ID blocked across midnight or dismissal expiry; and an ordinary waiter polling a durable running claim across each boundary. They assert current input capture, exact generated/persisted as_of alignment, a fresh free result, shared-result recovery by the original worker, and unchanged historical same-ID replay. All four were observed **RED** before the fix: cache cases incorrectly returned created=False for the old run; polling cases captured the old timestamp. The focused command then passed **4 tests, 28 deselected in4.67s**.

A new task-owned D0 target was generated: `hyperion-test-9f6d02f9024b` / `hyperion_test_9f6d02f9024b`, state file `/tmp/hyperion-test-9f6d02f9024b.eO8RKO.env`. The original core target and all sibling/live targets were untouched. Head migrations were used without setup skips or a0009 override. Explicit cwd/PYTHONPATH import proof printed only this checkout's backend and `saved-runs/backend/src/hyperion/recommendation_runs/service.py`; the original interpreter provided dependencies only.

Final bounded command after sourcing that new generated env file:

```bash
cd /x/Projects/Hyperion-worktrees/saved-runs/backend
export PYTHONPATH="$PWD/src"
/x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest \
  tests/data/test_runs.py tests/data/test_run_quota.py \
  tests/data/test_producer_contracts.py tests/security/test_quota.py -q --tb=short
```

Result: **61 passed in25.00s, no skips**. Full configured mypy: **109 source files clean**. Scoped core/quota/test Ruff check: **passed**; scoped format check: **7 files already formatted**. Diff/staged whitespace checks passed. Verified Gitleaks executable hash still matched the preflight; actual staged scan covered **7.63KB with zero findings**, and the commit hook independently repeated that staged scan successfully. The final correction code/report range scan is supplied in the final handoff.

Cleanup completed successfully through the accepted guard helper using the exact generated state file: both `hyperion-test-9f6d02f9024b` containers and its network were removed. No broad prune or production cleanup occurred. This correction is ready for the same reviewer's scoped closure; it does not complete full D3 or M2.
