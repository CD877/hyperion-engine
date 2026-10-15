# D1b durable sync, catalog and profile persistence report

Status: independently reviewable owned implementation committed; R1 adoption/proof is the next separately recorded integration step. This section does not claim full integrated D1b acceptance.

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
