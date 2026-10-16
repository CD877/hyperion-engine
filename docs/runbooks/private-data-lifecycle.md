# Private owner data lifecycle

D5 implements strict owner export and erasure on the reviewed D4 schema. Deployment remains private/Tailnet only. Q2 owns the package, storage qualification and physical backup/restore procedure; Q3 owns final SECURITY.md claims. This document does not certify host-loss recovery or public readiness.

## HTTP and data contract

GET /me/export requires the authenticated session and X-Account-Incarnation. It streams schema_version=1, the exact decimal Steam ID string (including the retained profile identity leaf), exported_at, and the fixed sections in privacy/tables.py. All owned SQL tables are included, including full original legacy exclusion/feedback text, linked identity metadata, internal retained profile data, job continuations, run aliases/claims, events/observation links and old playtime anchors. Referenced immutable catalog features appear once by hash. Shared catalog/achievement tables are not copied wholesale. Provider credentials, lease capabilities, Redis sessions, CSRF/nonces and application secrets are omitted.

Export opens one REPEATABLE READ transaction, takes a global PostgreSQL transaction advisory admission lock and the captured User FOR SHARE lock, then checks the journal. It uses primary-key keyset iteration, one database-encoded row and server-cursor byte chunks of at most16KiB; application state does not grow with total rows or deduplication keys. PostgreSQL may materialize the current encoded row. Concurrent export admission returns503 export_busy with Retry-After2. The lifetime is300seconds, each SQL statement30seconds, and idle database transaction60seconds. Cancellation, disconnect or a later SQL failure aborts the download and rolls back; an incomplete JSON download is not an export success. There is no25MiB truncation or artificial413 ceiling.

DELETE /me additionally requires CSRF. It takes User FOR UPDATE, verifies the captured generation, durably appends both journal copies, explicitly removes legacy rows and deletes the matching User in one SQL transaction. Only after both durable copies and SQL commit does it return204. Redis cleanup is best effort after that authoritative boundary; a failure is retried by worker scanning. Logout and DELETE do not send a fixed-name session-cookie deletion: a delayed A response must not erase B's newer browser cookie. The old opaque cookie can remain until replacement/expiry but is server-revoked. Frontend completion must clear only the captured account scope.

Seven legacy tables have no account-generation FK: owned_games, playtime_snapshots, player_unlocks, player_summary, excluded_games, platform_identities and recommendation_feedback. Their owner rows are explicitly deleted while the matching User is locked. Every newer owned table cascades from (steam_id, auth_generation), including restricted profile/current-membership cross-references. Shared catalog games/features/achievement percentages survive. Startup and login refuse legacy rows without a User: a generation-only journal cannot safely attribute those orphans to an incarnation. Repair that restore corruption in quarantine; never create a User merely to attach orphan rows.

## Durable journal and operator ownership

Configuration has no defaults and absence is never an empty log:
- ERASURE_JOURNAL_PATH=/var/lib/hyperion-erasure/journal/intents.jsonl
- ERASURE_JOURNAL_COPY_PATH=/var/lib/hyperion-erasure-recovery/journal/intents.jsonl

These are container-visible locations. Q2 must select and record actual host mounts, an exclusive runtime account, the independently recoverable storage/failure domain for the second path, and the latest-copy provenance. Mount roots exist before initialization; their journal child directories must not exist. Never place either journal inside PostgreSQL backup/restore replacement paths, source/build contexts, downloads or a shared writable directory. Both files and the primary journal.lock must remain under the exclusive runtime identity. Different paths, volumes or filenames alone do not establish independent recoverability.

On POSIX the implementation requires owner-matching directories0700 and files0600, refuses symlinks/junctions/nonregular files and aliases, and fsyncs created directory entries. Initialization creates exactly one journal child per existing mount root (parents=False), fsyncs that existing root before creating its journal file, then fsyncs the file and its containing directory; the copy uses the same order, and the lock file and its containing primary directory are flushed afterward. A containing-root fsync failure leaves initialization/admission unavailable without removing or reinitializing the partial store. On Windows controlled initialization creates an exclusive current-SID ACL; a new Journal instance validates owner and every Allow ACE for both directories/files/lock. The process caches successful Windows ACL qualification, so ACL changes require stopping the runtime and requalification. Windows file fsync is exercised; directory-entry/power-loss and actual host ACL/storage behavior require Q2 qualification. Do not broaden the ACL to make a check pass.

Each append-only JSONL record contains only generation UUID and UTC requested_at. No Steam ID, gameplay, credential, request payload or session identifier is written. A process-shared primary lock serializes validation and both appends. Short writes loop; primary and copy each fsync before success. Both complete histories must match for normal reads, auth, writes or readiness. Even duplicate requests reflush visible bytes: an earlier failed fsync is not a receipt. File-lock acquisition times out after5seconds; an OS/device fsync itself has no user-space timeout. Storage stalls can delay requests; even repeated cancellation does not release the account lock while an append thread remains active.

Controlled CLI, with API and worker stopped and external traffic blocked:
- python -m hyperion.privacy initialize --quarantined --empty-backup-set-confirmed creates a fresh empty history only. It refuses existing directories/files. Never use this after losing a journal or while any older backup remains restorable.
- python -m hyperion.privacy check validates the configured existing histories and flushability.
- python -m hyperion.privacy repair --quarantined appends a validated longer complete-record prefix to its shorter mirror. It never truncates either history.
- python -m hyperion.privacy reconcile --quarantined replays each generation against the exact restored User, erases matching rows and revokes matching Redis sessions. It prints counts only.

The quarantine flag is an explicit operator assertion, not an infrastructure isolation mechanism. Q2 owns stopping all writers, blocking traffic, proving mount identity/privacy, and verifying that the supplied copy is the latest independently recoverable history. Retain journal history for at least the lifetime of every restorable database backup; the implementation never prunes it. Backup restoration must never overwrite the journals.

Partial trailing records, divergent complete records, missing copies, unknown latest-copy provenance or unflushable storage keep service unavailable. Automated repair refuses malformed tails even if their visible bytes appear harmless. Preserve both original files and recover the exact intended bytes only from independently verified evidence while quarantined; never delete/truncate an unknown intent, silently initialize, or guess the missing generation. If the intent cannot be recovered exactly, remain quarantined. Existing offline backups are not physically erased by DELETE.

## Crash and restore matrix

| Boundary | Result and recovery |
| --- | --- |
| Missing path/config, alias, unsafe ACL, unreadable/unflushable file |503 privacy_unavailable; startup/readiness fail; no implicit creation. |
| Before any durable intent | No204. SQL transaction rolls back; retry is allowed only with healthy journals and current generation. |
| Short write or partial trailing bytes | No204; all journal-dependent operations fail closed. Preserve evidence and recover in quarantine. |
| Primary complete/fsynced, copy fails or process exits | No204; histories disagree so account cannot reactivate. Verified complete-prefix repair, then replay. |
| Both bytes visible but either fsync fails | No204; subsequent duplicate/read must successfully flush both copies before trust. |
| Both copies durable, SQL delete/commit fails | No204; journal makes A unusable independently of SQL/Redis. Startup/worker/CLI replay deletes A idempotently. |
| SQL committed, response lost | A remains erased/revoked. A retry cannot target B. Login may create a fresh B only after A's row is gone. |
| Redis unavailable after committed erasure |204 is permitted; User absence plus journal rejects A. Generation-scoped cleanup later preserves B. |
| Restore older DB with A | Keep API/worker quarantined, verify latest independent journal, repair only verified prefix divergence, reconcile before exposure. Startup repeats replay. |
| Restore DB containing B with A in journal | A UUID replay does not delete B, even for the same Steam ID and reset revision counters. |
| Restore legacy rows without User | Quarantine; there is no safe generation mapping. |
| Export timeout/disconnect/SQL failure | Roll back and release User/admission locks; partial download is not advertised as complete. |

Synthetic restore tests exercise actual SQL deletion/replay/cascades. They do not substitute for Q2's pg_dump/restore source/target and actual independently recoverable mount proof.

## Writer and operational-state inventory

Protected mounted paths inspected at the D5 base:
- Auth callback upsert checks orphan integrity and the returned generation; session issuance locks current User and checks the journal before its atomic Redis session/index pipeline. Refresh checks current SQL generation plus journal before renewing TTL.
- Shared data_versions.lock_account fences app activity, profile/version builders, D1b enqueue/finalization and D4 event creation. sync.locked_job takes account lock before job/lease verification and all private import writes. Claim admission also checks journal status; claims cannot recreate missing rows.
- D2 preferences/game-state/exclusion writes use their own User lock plus captured generation/journal check. Legacy exclusion routes call those services.
- D3 prepare/finalize/heartbeat uses its User account guard, including the journal check. Ranking happens outside the private write transaction; finalization rechecks the captured incarnation. Claim release updates only the existing captured claim/lease and cannot insert private rows.
- Legacy POST /recommend/feedback now locks and checks the captured incarnation before its generation-less row insert/commit.
- D4 event/observation production and playtime highwater semantics are unchanged. Existing worker raw-write helpers remain caller-owned and are reached under locked_job.
- Historical profile compute CLI is an offline generation-less reader. Historical catalog/enrichment tools are operator tools, not package worker commands. Raw ingestion/store functions are not autonomous entry points; calling them directly outside the guarded worker is unsupported. The legacy ingestion CLI already delegates to _upsert_user/enqueue_sync/claim_specific_job, so the added guards apply, but it must not be used to impersonate application login in the deployed worker path.
- Legacy decision/report and recommend activation still belongs to D3/R3. Its existing bare-Steam operational quota keys expire within48hours and are intentionally not asynchronously removed after erasure; delayed cleanup must never delete B's bare-ID key. This is a bounded transitional operational counter, not a private-data retention exception for SQL.
- New authenticated minute budgets use steam_id:generation. Erasure removes only that incarnation's ratelimit keys, indexed sessions and matching transitional session payloads, using SCAN/SSCAN rather than KEYS. Nonce/IP/shared keys are not erased. Existing generation-less sessions are invalid. Residual session indexes have a90-day absolute TTL; worker scanning removes indexes for observed stale sessions.

Only python -m hyperion.sync worker is the package worker path. Q2 must exclude scheduling offline legacy readers/writers. API startup and worker startup reconcile before accepting work; worker ticks reconcile, prune stale sessions, apply retention, then schedule/claim. Readiness checks both journal histories and storage flushability, not merely SQL/Redis ping. Readiness alone is not proof that an operator supplied the latest journal.

## Retention

A timezone-aware UTC now selects at most100 globally oldest parent victims per tick; each candidate is rechecked under its captured User lock with SKIP LOCKED. Cascades may remove more than100 descendant rows.

| Data | Policy |
| --- | --- |
| Terminal sync jobs and request aliases |30days after finish; active jobs and unfinished continuations remain. |
| Saved runs, aliases, impressions, events, links, successful claims |90days; descendants cascade with the run. |
| Observations |90days only when no retained link references them. Immutable source job UUID survives30-day job removal. |
| Profile snapshots and source rows |30days only when unreferenced; latest active profile always remains. |
| Failed generation claims |30days; running claims remain. |
| Playtime history |365days, except one deterministic maximum imported cumulative counter per account/app retained with its real timestamp. |
| Current data, preferences/state, identity metadata, legacy exclusions/feedback, membership history |Until explicit erasure; no invented automatic expiry. |
| Shared catalog/features/achievement percentages |Account erasure does not remove them. |

The maximum playtime anchor can be older than365days. It is included in owner export and removed by owner erasure. It supports conservative reset-aware comparison of imported counters; it does not prove sessions, causal outcomes or when play occurred. D4's reviewed producer semantics remain authoritative.
