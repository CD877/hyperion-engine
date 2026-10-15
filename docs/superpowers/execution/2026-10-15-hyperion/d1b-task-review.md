# D1b combined spec, concurrency and quality review

Status: **Important findings open; not accepted.** No Critical finding. Initial committed-code review is complete; final integration/fix commits and their focused evidence remain to be reviewed.

## Exact scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/durable-sync`, branch `codex/hyperion-durable-sync`.
- Own-code head: `dde2315c02a98e831040ea4be9b462529d0311a6`; exact parent: `40d98b714bdc46b2f6586250b95807e8b2758509`. Inspected committed `git show`/`git diff` only, across the 46-path own patch. No HEAD/index/source mutation, reset, checkout switch, or product fix.
- Own report inspected at `134d0441644e3b5d5621c57cf315057a70c17ae0`.
- Accepted R1 adopted head `de2fb575bee6149990a539b4a3c8f75a1966a59d` was consulted only to verify the actual persistence consumer's use of public percentage values and observation timestamps. This is not a re-review of accepted R1 algorithms.
- Read the D1b brief, central data-feedback interfaces/task, amendments A1–A9, coordinator seam decisions and A10 account-context contract. Earlier accepted schema/producer/A10 work is a prerequisite, not part of this review range.

All product file/line references below are relative to the selected checkout at **dde2315** unless stated otherwise.

## Important findings

### D1B-R1 — Encoder trust outlives the configured artifact

`backend/src/hyperion/catalog/encoder.py:20` caches `verify_artifact(directory)` by directory string alone. Once a path is verified, deleting or changing its files continues to return the verified identity; once a missing path returns false, installing the artifact there remains invisible. `load_encoder()` shares this stale verification. This breaks the sole verified-local-artifact contract and can retain vector eligibility after the artifact becomes absent/unverified.

Fix: invalidate verification against actual local artifact state at the same configured path, failing closed for unavailable/changed files. Preserve the warm-read budget rather than hashing the entire model on every GET. Prove absent → verified → absent and changed bytes without manual `cache_clear()` or switching directory settings; verify corresponding profile versions and vector fallback. Parent has already relayed this to the implementer.

### D1B-R2 — Freshness can claim fresh without a fresh library or current implementation identity

`backend/src/hyperion/sync/service.py:220–234` assigns `fresh` whenever a snapshot matches day and several revisions. It never requires `library_success`, checks its age, or compares the current builder/verified encoder identity. A never-synced preferences-only profile can be fresh; rebuilding an old library today can also make it fresh. A builder/encoder change is invisible to GET /sync until another operation generates a snapshot.

The central contract explicitly requires a successful library import within 24 hours and matching builder/catalog/ingestion/declarations. Fix status computation to compare the complete current observed-profile input identity and source freshness without generating on a polling read. Test missing/old library, current library, changed builder, and same-path encoder availability transitions. Keep limited-evidence profiles usable while accurately labeling their source status.

### D1B-R3 — Ambiguous empty owned payload can erase current membership

`backend/src/hyperion/ingestion/parsers.py:74–78` accepts `{"response":{"games":[]}}` without `game_count`. The worker treats that result as complete and reconciles every prior member absent. Conversely, explicit `{"response":{"game_count":0}}` is blocked before interpreting the zero. The canonical interface says only explicit valid `game_count=0` proves empty; malformed/ambiguous responses preserve last-good membership.

Fix the complete/empty distinction before returning a library eligible for reconciliation. Reject ambiguous count-less empty responses, support an explicit well-typed zero shape, and retain existing mismatch/duplicate protections. Verify nonempty → ambiguous empty leaves membership/revision/last-success untouched, while valid zero reconciles absence.

### D1B-R4 — Missing achievement fields become successful no-data or false unlocks

`backend/src/hyperion/ingestion/parsers.py:158–175` defaults absent success to true and absent achieved to zero. `{"playerstats":{}}` returns successful no-data, advancing coverage/last-success; a named entry without `achieved` returns false and can overwrite a previously true unlock. This violates the new strict malformed-response/last-good requirement, even though some permissive parsing predates this patch.

Fix by validating the affirmative response and required per-entry result fields, preserving a narrowly recognized explicit no-schema result. Test malformed empty stats and omitted achieved through the worker: no previous unlock change, no successful app coverage or last-success advance, and a typed retry/failure outcome.

### D1B-R5 — New sync routes omit the existing request limiter

`backend/src/hyperion/routes/sync.py:19` and `:35` have no `rate_limit` dependency; the app and strict context/CSRF dependencies provide no global limiter. A valid session can issue unlimited POSTs with fresh UUIDs, creating durable aliases even when jobs coalesce, and unrestricted polling queries. Provider admission limits outbound starts, not these API/SQL writes. The central sync contract explicitly retains Redis/API rate limiting.

Fix by applying the existing account-scoped limiter to reads and mutations with appropriate separate budgets. Keep account-context validation precedence. Verify 429/Retry-After and fail-closed Redis behavior without extra aliases/jobs beyond admitted requests, plus independent users.

### D1B-R6 — Updated achievement values retain their original import timestamps

`backend/src/hyperion/ingestion/store.py:278–280` and `:292–294` remove the old explicit `updated_at` update. Both inherited models have only a server-default timestamp, no update hook. Re-importing a changed unlock or percentage leaves its old insertion timestamp. Accepted R1 uses these fields for `observed_at`, so newly refreshed evidence can be presented with a months-old capture time.

Fix by carrying truthful observation timestamps into successful updates. Public-cache hits must retain the public source capture time rather than pretend a cache read was a new provider observation. Test two distinct successful observations and a cache hit, including actual-builder persistence/readback of observed_at.

### D1B-R7 — Malformed tag counts can publish a destructive empty map

`backend/src/hyperion/catalog/tag_details.py:78–81` suppresses invalid tag counts and returns a partial/empty dict. The new durable metadata path at `backend/src/hyperion/sync/worker.py:575–577` publishes any non-None map, including that empty result, over existing tags. Tag-only enriched identities intentionally remain minimal and are selected again on later cycles, making this reachable after a good prior enrichment. A malformed `{"tags":{"RPG":"invalid"}}` can therefore wipe valid tags and invalidate their embedding.

Fix by treating malformed tag maps as a failed metadata work unit, preserving the last-good complete map and pending retry state. Keep explicit valid empty distinct. Test good enrichment → malformed refresh → unchanged tags/provenance/catalog version; then a legitimate changed map advances publication.

### D1B-R8 — Shared percentage changes do not invalidate other users' profile versions

`backend/src/hyperion/ingestion/store.py:286–297` writes shared `GameAchievementPct` values without changing a shared input revision. The worker only bumps the importing user's ingestion revision. The accepted actual R1 builder reads these shared values for `rare_unlock_exposure`, but the D1b cache key only includes the requesting user's revision plus catalog generation. If B updates a shared app's percentages, A's same-day cached snapshot remains falsely current despite a changed actual input; final publication checks cannot detect this mutation either.

Fix by advancing a shared profile-input/catalog generation transactionally on meaningful percentage changes, with no bump for an identical value replay. Prove A's cached profile changes after B's public update, old snapshots remain immutable, and a rolled-back update does not publish a new version.

## Evidence and reviewed strengths

- Independently executed a pure, read-only reproduction using parser/error code loaded from the exact git objects at dde2315 (selected X checkout as cwd, known locked Python interpreter, `-B`, no DB/provider calls). Exit 0. Results: missing-count empty owned payload → `[]`; explicit-zero/no-games → `ProviderBlocked`; empty playerstats → `[]`; missing achieved → `AchievementRow(... achieved=False ...)`.
- Read the exact existing tests and control flow for independent-session coalescing, stale-token/generation rejection, hard process exit after fetch, stable snapshot timestamps, 121-app untouched-before-retry continuation, failed-stage due-time protection, library priority, polling inactivity, membership history, catalog no-op/rollback, and immutable profile cache/source persistence.
- User locks plus token/expiry checks guard final worker transactions; provider HTTP happens outside those transactions. Library/recent stages publish first usable profile before achievement/enrichment requests. Complete membership and retained history are separate, initial unknown ownership does not emit acquisition claims, and minimal catalog identities are admitted transactionally.
- Catalog canonical-input changes invalidate old vectors rather than stamping them; missing bulk tags preserve enrichment. Profile persistence consumes the frozen ProfileBuildResult and TypeAdapter, retains immutable public features and private source references, and excludes facet/state-only revisions from observed rebuild keys.
- The implementation report records 250 passing owned checks, mypy 109 sources, Ruff/format 201 files, and a zero-finding 134.52KB staged scan. These are **implementer-reported prior results**, not an independently rerun suite or evidence that the findings above pass.

## Acceptance evidence still required

1. Exact committed fixes for the findings above and focused regression output; no broad speculative rerun required.
2. Final adopted-R1 head and actual-builder service persistence/re-hydration, immutable source/public feature refs, current not_for_me affinity projection, public profile string identity/no-vector projection, and limited zero-observation behavior.
3. Same-directory encoder transition proof described in R1, including profile version invalidation under otherwise unchanged revisions; any CLI nullable-adapter correction committed separately with focused evidence.
4. The requested 121-app **two-cycle** proof, preserving durable retry fairness and truthful success counts. The reviewed own test demonstrates one complete cycle plus continuation/restart; it does not itself establish the requested second-cycle boundary.
5. Final focused static/security scan evidence associated with the exact integration/fix head. Accepted R6 test-isolation adoption and its mixed-boundary proof may be supplied separately.

## Declined-to-judge boundaries

- No live Steam request, real account sync, provider provisioning, production migration, or live/sibling/fallback database access. None is needed to establish these source/contract findings.
- No fresh SQL test environment was started: the concrete parser repro required no database; own guarded D0 targets are reserved for implementer/final focused evidence, and the reported intermittent WinError10055 issue remains Q1's infrastructure boundary.
- No re-review of accepted D0/D1a migrations, frozen producer contracts, or A10 prefix through40d98b7. Their independent acceptance is assumed. No unrelated auth helper redesign.
- No broad backend rerun or exporter fix. The previously reported four R6 schema/source test defects and anonymous-IP Q1 expectation remain explicitly separate; accepted R6 test-only adoption does not authorize exporter changes.
- No review of R1 inference mathematics, R2–R5 ranking policy, D2 future router registration, or unfinished downstream integrations. Only the actual R1 persistence dependencies needed to assess D1b were inspected.
- No browser/UI compatibility, production deployment, throughput/p95, full-model loading performance, completed provider coverage, or private-release readiness claim. No current-affinity acceptance from a stub-only builder test.
- The active worktree was changing during final integration. Uncommitted content and moving HEAD are deliberately not review evidence. All acceptance must name immutable commit IDs.

## Scoped fix-wave review — def3998 and canonical path correction

Reviewed exact delta `c64c67f935a6d38747c9357c2f3444c490f778e0` → `def39987fe55f5127dbc374d7b2dff9ba2e1a6b7` (21 paths, approximately53KB), plus separate canonical-path commit `6a35481fde24687f4f7d39dab4db1a25add72906`. Accepted R1/R6 and subsequent D2 adoption commits remain prerequisites, not silently added review scope. Overall acceptance still **pending one R2 edge and final D2 integration/report**.

| Original item | Scoped outcome | Evidence in committed fix |
|---|---|---|
| R1 artifact trust | Closed | Every read stamps the11-file tree; byte-hash reuse is keyed by file identity/size/mtime/ctime and expected digest. Missing/changed/removal and OSError fail closed. Same-directory transition tests do not clear the cache; warm reads count only11 initial file hashes. Profile final checks re-read encoder identity. |
| R2 freshness | Original age/builder checks fixed; remaining cache-return edge below | Missing library is partial, old library stale, current builder and verified encoder compared. Focused fresh/old/limited/builder/encoder assertions added. |
| R3 ambiguous owned empty | Closed | Mandatory well-typed matching count; explicit count0 accepts missing/empty games. Worker regression preserves prior membership/revision/success before valid-zero retry reconciles absence. |
| R4 malformed achievements | Closed | Explicit result and achieved fields required; malformed worker responses preserve unlock values/date and successful coverage timestamp/count. |
| R5 API admission | Closed | Separate existing limiter scopes bound POST10/min and GET60/min. HTTP regressions cover alias count, one coalesced job, independent account, Retry-After and Redis-failure no-write behavior. Canonical GET correction retains guards. |
| R6 observation timestamps | Closed | User unlock upsert stamps successful observation; public cache v2 carries original capture timestamp. Public upserts reject older captures, preserve cached source age, and real R1 evidence/readback tests check dates. |
| R7 malformed tags | Closed | Invalid count/entry fails parsing rather than publishing a partial map. Regression preserves tags/vector/hash/catalog version through malformed refresh and proves valid subsequent change publishes/invalidate. |
| R8 shared percentages | Closed | Shared publication locks catalog generation, bumps on insertion/value change, and does not bump identical replay. Actual-builder cache invalidation, immutable earlier values/dates, and rollback tests cover the shared dependency. |

### Remaining Important R2 edge — status selects an ineligible newer historical snapshot

At `def3998`, `sync/service.py:210` still selects snapshots only by newest `created_at`. The exact committed `test_same_configured_encoder_path_transitions_version_and_vector_fallback` demonstrates that absent → verified → absent correctly reuses the **original older** no-encoder snapshot. After that transition, status selects the later verified snapshot, reports its wrong profile_version, and permanently labels it stale even after GET /profile has returned the valid current fallback. A recent library success makes this a profile selection error, independent of missing-data freshness.

Fix: a common deterministic current-input key/read lookup should select an already-existing snapshot for the current builder/encoder/revisions/day/declarations. Status must remain read-only and must not build or mutate immutable creation/history fields. Add assertions for status profile_version/freshness after the full same-path transition under a recent successful library. Parent relayed this exact bounded follow-up to the implementer.

### Integration behaviors reviewed

- Actual R1 build/persist/re-hydrate uses the accepted producer. Concurrent requests reuse the immutable snapshot. Current not_for_me filtering delegates to R1 `project_affinity`, verifies owned snapshot/account, loads retained public features and current states/preferences, and preserves observed history.
- `catalog_feature_from_game` delegates the accepted R1 conversion; `ensure_public_features` uses immutable hash-key insertion; `load_public_features` reconstructs the frozen value, validates its hash, omits missing refs and preserves old blobs. No duplicate inference/encoding policy was introduced.
- Canonical profile response uses a strict outer DTO and R1's nested public allowlist: string Steam ID, computed_at, profile_version, freshness, evidence. It does not serialize private profile fields then remove a short denylist. Tests cover limited zero history, no vectors/weights/legacy guessed traits, and current affinity.
- Genuine profile view records generation-fenced activity; status polling does not. The canonical path commit exposes GET `/sync/status` and POST `/sync`, with no GET `/sync` alias. Its route assertion and actual HTTP callers match the frozen transport.
- The two-cycle test runs121 initial apps and a material122-app next cycle; each early failure retries only after untouched work, totals are121/122 successful versus122/123 attempted, and public cache reuse yields122 distinct provider calls overall. The extra second-cycle62-second deadline reflects its actual due time; no fairness algorithm change is hidden in this wave.

### Verification attribution and remaining gate

Independently executed exact-commit parser/encoder code from git objects at def3998 with synthetic temporary files only (`python -B`, selected task cwd, no active source imports/DB/network). All five assertions passed: ambiguous-empty rejection, explicit-zero acceptance, empty-stats rejection, missing-flag rejection, same-path absent → verified → absent. This confirms the prior pure reproductions are repaired.

Parent supplied297 focused owned passes in123.78s, mypy111 sources, Ruff/format197 files and a verified53KB zero-finding scan; canonical-path wave14passes in7.54s and744B zero-finding scan; R6 mixed proof11 parent plus4 isolated legacy passes with current0012 preserved. These are supplied execution evidence, not an independent SQL rerun. The committed tests were read against the implemented conditions.

Final acceptance waits only for the committed R2 current-snapshot selection correction/regression, the separately announced D2 router/preference-reader integration delta, and exact final report/static/scan attribution. No broad rerun, new product scope, model/math re-review, live provider work, or database provisioning is requested. All initial declined-to-judge boundaries remain in force.

## Final source closure — cce275a9 and a3e68dc

Reviewed only immutable commits `cce275a9f54141eaf3c82876b4563dfd71c17573` (D2 reader/router integration) and `a3e68dc87af07ec2058e85d60d1a3c76fe0eeae9` (remaining R2 identity-selection fix). **Source review PASS: all eight findings, including the follow-up R2 edge, are closed. No remaining Critical/Important/Minor source finding in this bounded scope.** Final report identity is the remaining administrative evidence gate.

- R2 now uses the same `profile_cache_identity` function for building and status reads. Its identity includes account generation, ingestion/catalog/builder, UTC day, declared revision/timezone/minutes and verified encoder identity. Status prefers an existing exact-identity snapshot, falling back to the latest saved stale snapshot only when none matches. It does not generate a profile or rewrite immutable history/creation time. The recent-success same-path encoder regression now asserts the original fallback profile_version and fresh status after removal, and still requires exactly two builder calls.
- D2 integration registers only the accepted preferences/library routers and replaces temporary direct ORM projections with accepted `get_preferences`/`list_game_states`, carrying the expected account generation. Actual HTTP mutation evidence checks that not_for_me changes current public interests while preserving profile_version and observations; confirmed UTC/60-minute declarations produce a different observed version. No accepted D2 implementation or R1 mathematics was changed/re-reviewed.
- Supplied final focused evidence:22 passed in11.68s; Ruff/format204 files, mypy115 sources, verified staged3.57KB scan with zero findings. This review inspected the committed regression and implementation delta; it did not rerun SQL/broad tests or use moving working-tree content.
- All earlier declined boundaries remain: no live/provider/production work, no new database setup, no broad R6/Q1 investigation, no downstream release/browser/performance claim, no source/index/HEAD mutation. Await only the immutable final implementation report SHA to associate this source PASS with its completed handoff record.

## Immutable final report association

Final D1b review/handoff **PASS** is associated with report HEAD `3a8e9f888c78a0871622d38c9541d36a8a9d5ffc`, retaining reviewed product head `a3e68dc87af07ec2058e85d60d1a3c76fe0eeae9`. Verified `git show --stat` and the exact commit diff: the final commit changes only `docs/superpowers/execution/2026-10-15-hyperion/d1b-report.md` (179 additions,1 deletion), with no product change.

The immutable report accurately attributes the previously reviewed297 focused checks,22 final integration checks, R6 11-parent/4-isolated checks, canonical-path14 checks, Ruff/format204, mypy115, exact R1/D2 source comparisons and scoped zero-finding scans. It records the own disposable target's guarded teardown and clean handoff as implementer evidence. Those operational facts were not independently re-executed for this administrative association. No new test, source edit, dependency review or expanded claim was performed. All eight findings and the R2 follow-up remain closed; all declined-to-judge boundaries remain unchanged. Coordinator integration/private-release acceptance are separate from this bounded task review PASS.
