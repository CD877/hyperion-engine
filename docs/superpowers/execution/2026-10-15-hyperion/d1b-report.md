# D1b durable sync, catalog and profile persistence report

Status: final scoped source re-review PASS through a3e68dc; all eight initial findings and the R2 transition follow-up are closed. Owned implementation, reviewed R1/D2 adoption and focused integration proofs are committed. This immutable report and coordinator integration remain the final handoff boundary; no release acceptance is claimed.

## Exact review ranges and selected checkout

Selected checkout: X:/Projects/Hyperion-worktrees/durable-sync, branch codex/hyperion-durable-sync.
Reviewed producer base: 236e6c3339b59a79de40a82456df12bf041b20bf, independently verified clean at dispatch.
Accepted A10 prefix: 01e307275c3aea7804621aa7d6cd92334349b684 and scoped fix 40d98b714bdc46b2f6586250b95807e8b2758509.
D1b own code: dde2315c02a98e831040ea4be9b462529d0311a6.
Its exact parent/review diff base: 40d98b714bdc46b2f6586250b95807e8b2758509.
This owned range is46paths, including tests/runbook, and excludes accepted R1 algorithms.
The containing documentation commit records this immutable code SHA; its own HEAD is reported separately to coordinator.

## Implemented boundaries

- PostgreSQL request aliases/coalescing, account locks, SKIP LOCKED due claims, token/expiry heartbeats and stage checkpoints. New library work sorts before achievement continuations, including missing JSON-stage values. Stable job snapshot timestamps survive hard process death.
- Independent library/recent imports and last-good stage timestamps, strict identity/playtime/timestamp/provider parsing, complete-empty membership reconciliation, retained historical play rows, minimal catalog admission and truthful newly-present observations only after known absence.
- Fifty-app achievement slices, durable eligibility/per-app attempts/success/due dates, untouched-before-retry fairness, bounded30/120/600backoff and4attempts, accurate attempted/failed/success/no-data counts, and continuation status. Independent failed-stage retry times remain enforced even when other slices are immediately due.
- Limited profile publication before achievement/enrichment HTTP; independent profile failure; daily active-account scheduling based on genuine use, with polling unable to reactivate dormant accounts. Login commits and issues session before best-effort enqueue; enqueue failure preserves login.
- Shared Redis request-start admission/cooldown, per-retry admission and fail-closed outage behavior. Public achievement percentage cache is keyed by app/version/freshness across accounts. Metadata enrichment uses bounded pendingIDs/retry state in existing stage_checkpoints, preserving minimal status after tag-only enrichment.
- Optional CLI account with explicit zero rejection, durable legacy ingestion commands, account-specific CLI claims and truthful durable achievement counts/status. HTTP never uses Settings.steam_id.
- Tag-preserving bulk source updates distinguish missing from explicit empty. Meaningful catalog writes and provenance invalidation share transactions; input changes clear obsolete vectors. IDF is catalog-generation keyed and caller-proof, bypassing shared cache for uncommitted local publications.
- Immutable public feature retention through frozen canonical producer, per-app private source references/recent weights, profile cache keys containing captured generation/ingestion/catalog/builder/UTCday/declarations/timezone/encoder identity, final input recheck with catalog publication lock, and previous immutable rows retained on failure.
- Strict sync/canonical-profile routes, captured account context and typed errors, string Steam IDs on legacy recommendation transport, profile-service narration seam and last-good profile read fallback. R1 owns evidence/affinity/projection inference.

No new migrations, database stack, broker, provider provisioning, public ingress, raw exports, model download or source-data commit.

## Verification commands and results before R1 adoption

All runs explicitly resolved hyperion.__file__ to THIS checkout. The existing locked interpreter at X:/Projects/Hyperion/backend/.venv/Scripts/python.exe supplied dependencies only. PYTHONPATH points at the selected backend/src. SQL fixtures verify generated Compose/database identity and fail setup errors rather than skip.

Own final command:

    python -m pytest tests/data tests/ingestion tests/catalog tests/profile tests/recommender/test_tag_idf.py tests/security/test_recommend_skeleton.py -q

Result:250passed,1known Alembic path_separator deprecation warning,82.19seconds.
Final static commands: ruff check PASS; ruff format --check PASS,201files; mypy PASS,109sourcefiles.
Staged verified Gitleaks8.30.1 scan:134.52KB,zero findings,exit0. Binary hash rechecked against secret-scan-preflight.md. Commit hook's missing-PATH warning did not replace this explicit scan.

Observed RED/GREEN boundaries:
- Missing sync/reconciliation/cache modules failed collection before implementation.
- Strict /sync missing route returned404 before wiring; A10 raw non-ASCII HTTP header reproduced TypeError before byte-comparison fix, then typed403 with28bounded checks passing.
- Failed recent-stage backoff regression initially observed two calls at seconds0/1; after durable stage due-times, observed one.
- SQL library-priority regression selected background continuation before a new library due to NULL ordering; coalesced priority now passes.
- Real guarded worker subprocess exits93 after fetch, before data checkpoint; replacement lease writes one stable snapshot per game/job.
-121apps with an early failure: first profile exists after initial slice; every eligible app attempted, failed app retried, successful apps not repeated before untouched apps.
- Partial/blocked recent/library paths preserve prior state; erased/recreated generation rejects old work; profile failure remains independent of library import.
- Immutable cache invalidation, facet/state preservation, declaration/timezone changes, catalog-change retry, retained old snapshots, actual embedding rewrite/invalidation, distributed admission/cooldown and empty public cache sharing are tested.

Exploratory complete pre-R1 backend run:592passed/11failed in105.10seconds. Four failures are the independently assigned R6 schema0009/current-source baseline boundary, one is the pre-existing Q1 anonymous-IP expectation. Four IDF mocks and two numeric legacy Steam-ID assertions belonged to this seam and were corrected; their bounded14check rerun passed, and they are included in the250passing owned checks. No exporter/source guard or unrelated rate limiter was changed.

That mixed baseline/head run left the disposable target's version metadata at0009 while0010columns remained. The next guarded fixture FAILED with DuplicateColumnError, as required. Only own project hyperion-test-bedd90c3154b was removed through the reviewed teardown helper; a fresh own project hyperion-test-e4272d338ac1 supplied the final250checks. No live DB was touched. Reviewed R6 test-only dependency may be adopted separately and checked through its bounded mixed-boundary tests.

## Pinned local encoder proof

Sole runtime identity and accessor:
- catalog.encoder.ENCODER_VERSION: the exact preflight artifact identity.
- verified_encoder_version() -> str | None: missing/unverified configured encoder_directory returnsNone without importing/loading a model or network access.
- verify_artifact(directory: str) -> bool: canonical11file manifest verification.
- load_encoder(): explicit verified local directory, local_files_only=True, CPU. Only the embedding publisher/offline proof loads it.

HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1 were enforced for the actual synthetic runtime proof. The exact11-file artifact passed its338a97af...manifest. Synthetic canonical name/tags text yielded384finite values, norm1.0000000918059966. Loader reported the legacy embeddings.position_ids unexpected buffer; inference completed and normalized shape/finite assertions passed. No historical DB vector was stamped; publication requires actual encoding of canonical input.

R2b/R3 must consume verified_encoder_version(), not use the constant alone to certify an unavailable artifact. None means tag fallback. The profile key already includes that expected encoder identity; an actual-builder toggling regression is reserved for final R1 integration.

## Self-review and deliberate limits

Self-review covered lock order/account identity-map refresh, final publication catalog locking, lease expiry, transaction/HTTP separation, retry budgets versus continuation counts, initial unknown versus known-empty ownership, absence reconciliation, cache rollback poisoning and privacy of logs/public projection. Concrete priority/backoff findings received failing regressions and fixes. No helper agents were spawned.

The generic metadata continuation enriches tags through the existing adapter and deliberately keeps imported identities minimal until full public metadata is actually available. It does not fabricate reviews/completion/platform suitability. Public percentage sharing is implemented; no new public schema-fetching feature was introduced.

Legacy header absence remains only the coordinator's temporary compatibility boundary. New private routes require captured context. D2-D5 must use the same strict dependencies; main router registration remains serially coordinated.

The profile CLI has one intentional D1b-owned compatibility exception to reviewed R1 paths: STEAM_ID ==0 becomes isNone to support the new optional setting. Any additional confirmed CLI JSON adapter issue will be a separate integration fix preserving unknown as null.

No live Steam call/sync, production migration, final provider coverage claim, UI/browser acceptance, performance budget or private release completion is asserted here. R1 reviewed adoption with actual-builder persistence/readback and final current-view projection is still required before full D1b completion.


## Final adopted dependencies and bounded integration ranges

Final product code HEAD: `a3e68dc87af07ec2058e85d60d1a3c76fe0eeae9`.
The documentation commit containing this appendix is reported separately.
The original independently reviewable own-code range remains
`40d98b714bdc46b2f6586250b95807e8b2758509..dde2315c02a98e831040ea4be9b462529d0311a6`.
Original report commit: `134d0441644e3b5d5621c57cf315057a70c17ae0`.

Accepted R1 commits were cherry-picked in order without copying files:

| Reviewed source | Local adoption |
|---|---|
| aaf24f631698cd15fe4b74873e7df5af8b673119 | 6e75541 |
| a381892a664ae87880d7725aa5d9a95b6c1d5d04 | 290a178 |
| dacdc131fe93d28c8d8948ed9e72063966fa78d2 | 3a8fcbd |
| 9c22c08fff9c6719028f2a6f212b2440a52513d3 | de2fb575bee6149990a539b4a3c8f75a1966a59d |

Exact comparison across every R1-owned path finds only the authorized one-line
CLI `STEAM_ID == 0` to `is None` compatibility exception. Builder, evidence,
affinity, immutable models, traits/session analysis, R1 tests, tzdata pin and
lockfile equal the reviewed R1 head. No inference algorithm was changed.
Pinned tzdata was installed offline task-locally; the original shared environment
was not changed.

Accepted R6 test-only sequence 5f6b363,7d5ad71,3f4de19,6d7a00d maps to local
d293286,3e96cdf,63796f1,c64c67f935a6d38747c9357c2f3444c490f778e0.
No exporter source was changed.

Bounded own fixes and later integrations:

| Commit | Scope |
|---|---|
| def39987fe55f5127dbc374d7b2dff9ba2e1a6b7 (parent c64c67f935a6d38747c9357c2f3444c490f778e0) | Eight initial Important findings, real R1/public nested profile producer, immutable feature seam, activity proof, two-cycle worker proof |
| a5d13b27a5703c096fde308419c59fe915c513d7 | Exact reviewed D2 code d11f8d9678b5cd8a3e9215afac443bb67f208579 |
| f087a26236600e9ba0f59d3811bfa0fdb559a98a | Exact reviewed D2 report 68f89fc8ffdc2508599e5a2794d3b70cb1cce6c4 |
| 6a35481fde24687f4f7d39dab4db1a25add72906 | Canonical GET /sync/status transport correction; POST /sync retained |
| cce275a9f54141eaf3c82876b4563dfd71c17573 | Register accepted D2 routers, consume accepted get_preferences/list_game_states, real HTTP current-profile integration, test import formatting |
| a3e68dc87af07ec2058e85d60d1a3c76fe0eeae9 | Shared deterministic profile identity for status/build lookup; choose an older currently eligible snapshot after encoder removal without rebuilding/history mutation |

D2-owned source paths remain byte-for-byte equal to its reviewed head. Main
registration and profile persistence/current-view adaptation are D1b-owned.
The fixture marks only profile/sync implemented in this range; D2 fixture
readiness remains the separately coordinated downstream publication boundary.

## Initial finding to regression mapping

All tests below are under backend/tests/data. The initial eight-item wave is
committed in def3998, with the separately identified R2 transition closure in
a3e68dc.

| Finding | Fix and focused evidence |
|---|---|
| D1B-R1 encoder trust | test_encoder_verification: same configured path missing -> installed -> changed bytes; verified -> removed; unchanged reads hash eleven files once and do not hash again. test_profile_integration.same_configured_encoder_path_transitions_version_and_vector_fallback proves None/verified/None changes profile identity/vector eligibility, invokes actual R1 only twice, and reuses immutable tag-only snapshot. No manual cache_clear or alternate settings path. |
| D1B-R2 freshness | test_sync_review_regressions.limited_and_old_library_profiles_are_usable_but_not_fresh and status_compares_current_builder_and_encoder_identity cover absent/old/current library and changed builder/encoder. The same-path actual-R1 test also verifies fresh status and correct profile_version after removal, via shared profile_cache_identity. Polling does not build. |
| D1B-R3 empty library | only_explicit_complete_zero_establishes_empty plus test_sync_worker.ambiguous_empty_library_preserves_membership_before_explicit_zero prove nonempty -> ambiguous empty preserves membership/revision/last-success, followed by explicit game_count zero absence reconciliation. |
| D1B-R4 malformed achievements | incomplete_achievement_result_cannot_clear_or_count_success plus test_sync_worker.malformed_achievements_keep_unlock_and_success_date_through_worker parameterized for empty stats and missing achieved. Both preserve prior true unlock/date, zero successful coverage, last-success and typed malformed_response. |
| D1B-R5 request limits | sync_admission_bounds_new_alias_growth and sync_limits_are_independent_and_redis_failure_adds_no_alias prove ten admitted UUID aliases coalesce one job, eleventh429 with Retry-After, independent users/read budget and Redis503 without extra aliases. Canonical /sync/status route is asserted explicitly. |
| D1B-R6 observation dates | test_sync_observation_dates.two_imports_refresh_unlock_and_percentage_observation_dates, cached_public_rows_keep_original_source_observed_time, and actual-R1 shared-percent test verify two provider dates, cache-source date preservation, and persisted/hydrated public observation timestamps. |
| D1B-R7 malformed tags | malformed_second_tag_map_preserves_published_tags_and_vector proves good -> malformed leaves tags/vector/hash/catalog generation intact, then legitimate changed map publishes a new generation and invalidates obsolete vector provenance. |
| D1B-R8 shared percentages | shared_percent_change_rebuilds_other_account_profile_but_noop_rollback_do_not uses the real R1 builder: a public percentage update rebuilds another user's profile, original snapshot retains original value/date, identical replay and rollback keep version stable. |

Additional accepted integration proofs:

- Actual R1 build/persist/hydrate is concurrency-deduplicated, stores immutable
  public feature blobs/private per-app references, and preserves captured
  observations while current not_for_me projection removes only rejected support.
- The public profile response is the frozen nested envelope with string Steam ID;
  private embeddings/weights and legacy trait certainty are absent. A no-history
  account receives a usable limited profile with no fabricated freshness.
- public_feature_repository_deduplicates_and_preserves_historical_blobs proves
  ensure/load dedup, canonical hash readback, absent-reference omission and retained
  original features after catalog mutation. catalog_feature_from_game delegates
  the sole reviewed R1 conversion; no competing canonicalization was introduced.
- test_two_121_app_cycles_with_material_library_change_reuse_public_cache advances
  a genuine second job one day later with a material121->122 membership change.
  Both cycles attempt every app fairly, fail/retry one app, count only successful
  checks as completed, and share121 cached public observations across cycles:
  122 total distinct public fetches. Durable prior-attempt ordering places the
  formerly retried app later in cycle2, so its retry deadline is62s rather than
  assuming all retries occur by31s. No production fairness change was made for this
  test timing correction.
- Genuine GET/profile updates existing captured-generation activity; GET/me,
  GET/sync/status, generic auth dependencies and scheduler remain inactive.
  There is no new entry endpoint or heartbeat.
- registered_d2_corrections_feed_current_profile_projection uses the actual app,
  real session/CSRF/context and accepted D2 routes/readers: current rejection
  preserves snapshot/observations while declared UTC/60minutes changes the
  observed-input version. D2 required replacement fields and allowed minute
  values were corrected in the new test fixture; accepted D2 validation was
  preserved.

## Final focused verification and scans

All execution used this selected checkout's source, explicit PYTHONPATH and the
locked shared interpreter only as dependency runtime. hyperion.__file__ was
verified as durable-sync/backend/src/hyperion/__init__.py. No live provider,
production/sibling database or migration was used. SQL used only generated own
D0 project hyperion-test-e4272d338ac1 with guarded identity checks.

Commands/results at the eight-item wave:

    python -m pytest tests/data tests/ingestion tests/catalog tests/profile tests/recommender/test_tag_idf.py tests/security/test_recommend_skeleton.py -q

297 passed,1 existing Alembic path_separator warning,123.78s. This replaces no
reported failures with skips and is a focused owning matrix, not a repeat of
the complete603-test backend exploratory run.

Canonical path correction:

    pytest tests/data/test_sync_routes.py tests/data/test_sync_review_regressions.py tests/data/test_profile_integration.py -q

14passed,7.54s. The canonical route seam first failed because GET/sync/status was
absent; after correction, real HTTP/context/rate/activity proofs use that path.

D2 integration bounded selection (profile/cache, accepted correction/state routes,
exclusions/decision compatibility, sync transport) initially returned87passed and
one newly written fixture error. The invalid partial replacement/45minute fixture
was corrected to the accepted complete replacement/60minute contract. Its final
real-HTTP integration passed1/3.29s; unchanged other seven profile/cache tests had
already passed. No accepted D2 product behavior was modified.

Final R2 closure and integrated current-head selection:

    pytest tests/data/test_profile_integration.py tests/data/test_profile_cache.py tests/data/test_sync_review_regressions.py tests/data/test_sync_routes.py tests/data/test_sync_jobs.py -q

22passed,11.68s. Before the closure, the actual same-path transition regression
failed with status advertising the verified snapshot hash after the real profile
service correctly reused its original tag-only snapshot. Shared lookup identity
resolved this; status remains a read and snapshot history is unchanged.

Accepted R6 mixed-boundary proof:

    pytest tests/test_db_fixtures.py::test_existing_migrations_applied tests/evaluation/test_export_baseline.py -q -s --tb=short

11parent checks passed17.90s plus4isolated legacy SQL checks passed5.17s. Worker
reported current head0012/legacy0009, distinct databases, parent imports/path
unchanged, temporary root/captures cleaned. No old shared-target poisoning.

Final statics: Ruff check PASS; Ruff format --check PASS204files; mypy PASS115
source files. Exact R1-owned path comparison gives only the approved one-line CLI
exception. Exact D2 source comparison is empty. git diff --check PASS.

Verified Gitleaks8.30.1 binary SHA256
17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c.
Redacted staged scans: def3998 ~53.03KB,6a35481 ~744B,cce275a ~3.33KB,a3e68dc
~3.57KB, all zero findings/exit0. Explicit scans ran despite the redundant commit
hook lacking gitleaks on PATH. Documentation scan is recorded in final handoff.

No additional nullable CLI JSON correction was needed or made. No full backend
rerun, provider coverage/performance/browser/release claim is added. Final scoped
source review closed all eight findings and the R2 follow-up at cce275a+a3e68dc.
Coordinator integration and report acceptance remain the final D1b handoff boundary.


## Final housekeeping and closure

The coordinator reports final bounded source re-review PASS through
`a3e68dc87af07ec2058e85d60d1a3c76fe0eeae9`, including cce275a's D2 integration.
All initial eight Important findings plus the R2 encoder-transition status
follow-up are closed; no remaining bounded source finding was reported.

Task-local tzdata support moved from the temporary untracked root directory to
ignored `.cache/d1b-runtime` using checked absolute paths within this checkout.
An actual five-test R1 profile integration run with the relocated PYTHONPATH
passed5/5.99s against the final selected source. This was an environment-path
check, not a new broad backend run.

The reviewed scripts/test-data-down.sh helper verified the generated own identity
and removed only hyperion-test-e4272d338ac1's postgres/Redis containers and network,
then removed its generated credential state file. No prune, shared resource
cleanup, sibling target, live provider or production database operation occurred.
The original shared Python environment remains unchanged. Local runtime/log
artifacts are ignored and excluded from all commits.

The report's containing commit and redacted documentation scan result are sent
to the coordinator as immutable handoff evidence.
