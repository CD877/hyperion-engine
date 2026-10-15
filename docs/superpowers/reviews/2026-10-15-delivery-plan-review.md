# Hyperion delivery packet — independent plan review

Reviewed 15 October 2026. Scope: design, master delivery plan, execution board and the three implementation workstreams. Product source was inspected read-only only to verify the existing destructive ingestion test fixture. This is a review of proposed work, not evidence that implementation or product verification has happened.

Final verdict: **ready for owner review and subsequent delegated implementation; zero unresolved high/medium plan findings**. A targeted reread verified all six corrections in the producer contracts, central design and frontend/test consumers. This does not assert product readiness or authorize implementation during the planning turn.

Initial review found six actionable gaps: two high and four medium, all now closed in the plan. The architecture, conservative recommendation claims, single ranker, attributed feedback, conditional pilots and private/public release distinction are otherwise coherent. Findings below preserve the original review record and their concrete resolutions. Their original passage line numbers may have moved during consolidation; the closure table identifies the revised contracts.

## H1 — Fence an account lifetime, not just the Steam ID

**Location:** `plans/2026-10-15-01-data-feedback.md`, D5 Step 3 and lock/check ordering (original lines 513–519); D3 finalization (398).

The proposed SQL User-existence check makes stale Redis sessions fail after erasure only until that Steam ID deliberately signs in again. If Redis cleanup failed, the old session can then authorize the recreated account. Likewise an in-flight rank operation is fenced by identity and revisions that can repeat in a new account lifetime. The old-job UUID protects workers but does not protect those other paths.

**Resolution:** Give every User creation a fresh immutable incarnation UUID. Bind sessions, in-flight authenticated requests and sync/run generation to it; compare it with the locked User during finalization. Fail closed for pre-incarnation sessions during migration. Expose only the non-secret account incarnation needed for client scope isolation. Cleanup must not revoke newly created sessions under a reused Steam ID. Add erase → cleanup failure → same-ID login tests proving old sessions, delayed ranking and old jobs cannot read/write the new lifetime while new sessions work.

## H2 — Unify the disposable database guard and replace the existing destructive fixture

**Location:** data plan D1 Step 1 (original 204), D1 file ownership (184), and checks (287); experience plan Q1 interfaces (269–273). Existing source: `X:\Projects\Hyperion\backend\tests\ingestion\conftest.py:23–38`.

D1 accepts only a DSN ending `/hyperion_data_test`, while Q1 creates `hyperion_test_<runid>` and requires that same guard. This makes the stated E2E setup impossible without weakening a safety boundary. More seriously, creating the new `tests/data/conftest.py` does not replace the old ingestion fixture's `Base.metadata.drop_all()` and broad skip behavior, yet D1 and Q1 run that suite. The old fixture is absent from the explicit D1 modify list.

**Resolution:** Assign D1 the existing ingestion fixture and one shared parsed-DSN guard used before every destructive connection, Alembic invocation and test-app startup. Freeze compatible names/host or isolated-project identity and the explicit test sentinel for both data and E2E suites. Reject live/fallback configuration. Route ingestion tests through this guard, remove the broad skip, and test rejection before connection. Do not solve the naming mismatch by dropping the guard.

## M1 — R6a needs a baseline exporter that exists before D5

**Location:** recommendation plan R6 inputs and baseline prerequisite (original 418–420), freeze CLI (441), and sequence (453); master required predecessors (71–73).

R6a must freeze the untouched baseline before R1 and real ingestion, but the only concrete freeze input is the D export implemented much later by D5. That export also contains per-user data, not necessarily every catalog row required to replay retrieval. Waiting for it creates a dependency cycle; capturing only top candidates cannot support the promised same-corpus new-channel comparison.

**Resolution:** R6a owns a standalone read-only exporter for the existing schema 0009 and a preserved baseline executable/adapter. Capture the necessary source library/unlocks/history, relevant configuration/legacy explicit preferences and catalog scoring/retrieval corpus in a consistent snapshot, with source SHA, hashes and version manifest. Store it in the single ignored, access-restricted private evidence directory. No new route, migration, run model or D5 export may be a prerequisite. Later D5 exports can feed outcome analysis separately.

## M2 — Define live refresh entitlement outside immutable saved run content

**Location:** data RunOut and quota contracts (original 125–131); experience U3 interfaces and display requirements (178, 214); Q1 assertion (304).

U3 must show remaining refreshes and server reset time, but D3's listed response has no entitlement field or separate read endpoint. Attaching the count to the immutable historical result would become incorrect after another tab spends quota or midnight resets it; blindly replaying an old response would reproduce the wrong count.

**Resolution:** Freeze a live entitlement DTO, for example `{limit, used, remaining, resets_at}`, derived from successful forced runs for the server's current UTC day and returned outside immutable run evidence on create/GET/replay, with consistent 429/reset fields. Clarify that idempotency preserves the run/result identity while this live metadata is recomputed. Add producer fixture and same-ID replay, two-tab spend and midnight display tests.

## M3 — Make corrected inputs discoverable when returning to the current view

**Location:** design current-run contract (original 128); data current-run definition (127, 400); experience U2 save behavior (127, 162), U3 mounting (214), and Q1 correction/revisit assertion (307–313).

The design calls current the newest successful run; D3 calls it the most recently requested run including reuse. More importantly, returning from a corrected profile mounts U3 with a free GET and displays the old saved run, while Q1 expects a new run. U2's local save callback cannot reliably communicate a changed revision across navigation, tabs or reloads. Cache invalidation only helps if creation is actually requested.

**Resolution:** Choose most recently requested successful run consistently. Return live current-input match status with reasons/revisions, separate from historical evidence. On the ordinary current view, changed preferences/state/source/day/dismissal inputs trigger one deduplicated nonforced creation using the selected mode/context; historical `?run=` explicitly stays immutable until “Use current profile.” Preserve the old run visibly on regeneration failure. Test profile correction → navigation/reload and cross-tab correction, with no forced charge.

## M4 — Specify how achievement slices finish a library larger than 50 games

**Location:** data D1 job fields (original 202), provider budget (255), and periodic scheduling (257).

The worker caps a job at 50 achievement apps and schedules weekly refreshes, but there is no continuation/fairness rule. With the known 121-game library, selecting the same first 50 each time can permanently starve the remainder while overall freshness becomes misleading. Per-job successful-app checkpoints alone do not define how a later job reaches the next slice.

**Resolution:** Persist a bounded cycle/continuation cursor or per-app due state and use deterministic never-attempted/oldest-due selection. Continue remaining slices under the same global budget until the eligible cycle is exhausted; retain accurate partial/coverage state and last complete success separately from library freshness. Specify how failed apps are retried without blocking untouched apps. Test at least 121 apps, retry/restart, two cycles and no starvation/false full-success.

## Closure record

Targeted final reread completed after the data, ranking, central and experience plan corrections were saved:

| Finding | Disposition | Corrected contract evidence |
|---|---|---|
| H1 | Closed in plan | Data identity contract lines 44–46 binds CurrentUser, sessions, jobs and run inputs to `auth_generation`; D3 finalization and D5 cleanup/race tests compare the captured generation and preserve replacement sessions. U1 account scope also uses the incarnation. |
| H2 | Closed in plan | Data D1 modify list explicitly replaces `tests/ingestion/conftest.py`; D1 Step 1 freezes one parsed-DSN/run/project guard. Early P0/D1a provisioning precedes tests; Q1 consumes it later. Experience Q1 uses the same generated-name contract and guard. |
| M1 | Closed in plan | Recommendation R6a lines 428–461 define the standalone schema0009 read-only exporter, full catalog corpus, source projections, consistent transaction, old engine and dated manifest. No D5/new-schema dependency remains. |
| M2 | Closed in plan | Data run contract lines 128–132 defines live `RunEnvelope`, quota/reset/429 fields and replay semantics outside immutable evidence; D3 tests cover another refresh and midnight. Experience U3 lines 180–183 and its live-envelope tests consume the same envelope, quota and error contract. |
| M3 | Closed in plan | Data current pointer and design agree on most recently successful POST request; experience U3 lines 208–210 and 247 require actual free regeneration after corrected inputs while explicit history stays unchanged. Data lines 130 and 467 plus experience line 210 explicitly keep age-only source warnings out of invalidation and test that they cause zero automatic POSTs. The canonical generator import is also consistently `recommender.run_adapter`. |
| M4 | Closed in plan | Data D1 fields and provider rules define durable per-app due/coverage rows, bounded continuation slices, nonstarving retries and complete-cycle status. Tests exercise 121 apps across a worker restart and erased-account continuation. |

No additional generic process, tooling, new architecture, or production modifications are requested by this review. This closure assesses whether the plan now directs the required behavior; implementation tests remain to be performed.
