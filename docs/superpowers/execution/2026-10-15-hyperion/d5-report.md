# D5 implementation report — 2026-10-16

## Identity and scope

- Selected worktree: X:/Projects/Hyperion-worktrees/private-data-lifecycle; branch codex/hyperion-private-data-lifecycle.
- Exact reviewed base: 6503304e395f43d731878b9dc007d841d6dd9be0. No moving-base adoption, reset, migration, framework or service was introduced.
- Verified implementation commit: e8590d62b1978ae88afeda8776151af548a4edac.
- This report is committed separately; the final report commit is supplied in the coordinator handoff and recorded in the C staging mirror after commit.
- D5 owns privacy implementation and the explicitly cleared auth/session, D2/shared account, legacy feedback and startup/worker seams. No helpers, browser/provider requests, original environment mutation or live database operation occurred. Q1 supplied the delayed-cookie browser finding; D5 changed production logout narrowly.

Implemented contract/design is in [private-data-lifecycle.md](../../../runbooks/private-data-lifecycle.md). It supersedes the original brief's 25 MiB cap and cookie-clear wording under the approved preparation and coordinator rulings. There is no full M2/private-release acceptance claim.

## Result and implementation boundaries

Strict GET /me/export now streams all 27 explicit sections from one repeatable-read SQL snapshot. Owner identifiers are exact strings, including the retained profile identity leaf. Original overlength legacy exclusion/feedback text, internal retained profile data, unfinished sync coverage/continuations, run aliases/claims, D4 events/observations and the maximum per-app old playtime anchor are exported. Referenced features are included exactly once through SQL UNION. All registered owned tables are covered; a separate metadata audit verified every column, with only provider encrypted credentials and the two lease-token columns intentionally omitted. Shared catalog/achievement datasets are not exported wholesale. No session/CSRF/nonce/provider capabilities are included.

The application keeps one primary-key cursor and bounded 16 KiB server-cursor byte chunks; it does not build an owner bundle or growing feature-deduplication set. PostgreSQL materializes the current encoded row, which is a documented database-side resource boundary. Global transaction advisory admission permits one export at a time, then the captured User FOR SHARE lock and journal check fence its lifetime. 300-second total,30-second statement and60-second idle-transaction limits apply. Concurrent admission returns 503 export_busy. Timeout, cancellation and real SQL failure release admission/account locks; incomplete JSON is not successful export.

DELETE /me locks the matching User, durably writes both mirrored journal copies, deletes the seven generation-less legacy owner tables explicitly and relies on proven composite-account cascades for the remaining private graph, then commits SQL. Both fsynced copies plus SQL commit precede 204. Redis cleanup failure does not reactivate the account or roll back committed deletion. Reconciliation maps UUID to the exact existing User, so A's journal record cannot erase a same-Steam B. Restored legacy orphans without User quarantine startup and login, since no safe generation mapping exists.

The journal is generation UUID plus UTC requested_at only, external to the DB backup set. Explicit controlled initialization, private filesystem ownership, symlink/alias refusal, interprocess lock, short-write completion, fsync of both copies, complete-prefix repair, duplicate reflush and startup/worker reconciliation are implemented. Missing/partial/divergent/unflushable histories fail closed. Partial or unknown latest histories require quarantined operator recovery, never truncation or missing-as-empty. Repeated cancellation cannot release the SQL account lock while the append thread continues; a real NOWAIT PostgreSQL contender proves that boundary.

Captured-generation guards cover shared data_versions, D2 writes, profile/version writers, D1b worker finalization, D4 events, D3 prepare/finalize/heartbeat, session issuance and legacy feedback insertion. Journaled A cannot log in while its User remains. Session issuance holds the captured User lock before the atomic Redis payload/index pipeline. Session refresh checks SQL generation plus journal. Existing claim release/claim bookkeeping updates are captured-identity/lease updates and cannot recreate erased rows. The runbook inventories all inspected entry points and the unsupported offline/raw-helper boundary.

New authenticated minute budgets include generation. Delayed cleanup only removes A's namespace/payload, never B or shared/IP counters. Legacy bare-ID daily operational quota remains bounded by 48-hour TTL until D3 activation; it is deliberately not asynchronously deleted after relogin. Session indexes use absolute 90-day TTL and stale observed-session indexes are collected. Nonces are anonymous, bounded-TTL keys and CSRF is stateless; no broad key deletion was invented.

Logout still revokes the real server session, preserves 204/CSRF/A10 behavior and now emits no session-cookie deletion. New DELETE uses the same rule: a revoked opaque A cookie may remain until replacement/expiry. This fixes the production cause of Q1's delayed A 204 clearing B cookie; the focused route regression passes. Actual fresh two-page Chromium acceptance remains Q1's integration follow-on, including explicit test journal setup.

Retention selects at most 100 globally oldest parent victims, rechecks under captured User locks, and preserves necessary references/current data. Proven policies: terminal jobs/aliases 30 days; runs and descendants 90 days; unlinked observations 90 days; unreferenced profiles 30 days while preserving latest and run-referenced profiles; failed claims 30 days; snapshots 365 days except the deterministic maximum per app with its original timestamp. D4 production/highwater/event logic is unchanged. The retained old anchor is exported and erased. Shared features and achievement percentages survive erasure.

## Verification and red/green evidence

All SQL tests used the guarded generated D0 project hyperion-test-b26983552158, env /tmp/hyperion-test-b26983552158.rZsaBu.env. Real migrations and actual PostgreSQL constraints/cascades were used; no local/live fallback or silent skip. Redis fault injection uses fakeredis, and an additional actual generated-Redis test verifies session-index pipeline, erasure/relogin and delayed-A cleanup preserving B. Providers are local synthetic test objects; no network providers ran.

RED observations included missing journal/service implementation, privacy route404 instead of authentication, original logout Set-Cookie deletion, owner-retention starvation after 100 empty accounts, failed-fsync visible bytes trusted on replay, orphan legacy restore admitted, missing-account session creation admitted, repair returning despite failed fsync, numeric nested profile Steam ID, late feedback raising an internal exception rather than 401, repeated cancellation releasing the actual SQL row lock before append completed, and failed startup not closing DB/Redis resources. Each implemented boundary was rerun GREEN. The first weak cancellation test merely checked task completion; self-review strengthened it to actual SQL NOWAIT lock contention, reproduced the defect, then fixed it.

Final focused command (backend CWD):
```text
python -m pytest tests/data/test_erasure_journal.py tests/data/test_erasure_races.py tests/data/test_privacy.py tests/data/test_privacy_coverage.py tests/data/test_privacy_export_large.py tests/data/test_privacy_logout.py tests/data/test_privacy_routes.py tests/data/test_retention.py tests/auth/test_routes.py tests/auth/test_session.py tests/data/test_runs.py::test_wrong_generation_reads_and_missing_profile_are_fenced -q -s --tb=short
```
Result: **60 passed in 94.83 seconds**. This includes 11 real-filesystem journal tests, actual subprocess exit after primary fsync, simultaneous process append serialization, short writes, copy/fsync failures, SQL/Redis races, complete-owner cascade/isolation, original full text, exact large Steam identity, timeout/cancellation/SQL stream failures, orphan restore quarantine, startup teardown, retention references/descendants/active work and global 100-row batching.

Latest measured streaming results:

| Synthetic payload | Actual JSON bytes | Peak traced Python allocation | Largest chunk | Sampled process working-set growth |
| --- | ---: | ---: | ---: | ---: |
|32 MiB,32 one-MiB original rows|33,558,771|1,311,669|16,384|200,704|
|128 MiB,128 one-MiB original rows|134,232,142|1,288,111|16,384|36,864|

A separate single32 MiB legacy text row passed the same bounded application-memory check while a concurrent SQL update proved the original snapshot remained stable. Output was consumed incrementally to task-owned temporary files; parsing/counting from disk occurred after measurement. Tracemalloc allowance was16 MiB, sampled Windows process working-set growth allowance32 MiB. These are measured application-process bounds, not a claim that PostgreSQL materializes no row or that every arbitrarily slow download can complete.

Earlier affected regression command:
```text
python -m pytest tests/data tests/auth tests/security -q --tb=short
```
Result before final self-review fixes: **376 passed, 2 failed, 1 warning in 302.49 seconds**. Preserve this truthful result:
1. tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous is the known Q1 fixture expectation: it expects ip:unknown while HTTPX actually supplies ip:127.0.0.1. D5 did not change this anonymous behavior or hide/exclude the failure.
2. tests/data/test_runs.py::test_wrong_generation_reads_and_missing_profile_are_fenced hit Windows WinError10055 socket-buffer exhaustion during asyncpg connection creation. The exact test subsequently passed in the isolated five-case run and again in the final 60-case run; no product change was made for that host resource error.
3. Existing Alembic missing path_separator deprecation warning remains assigned upstream.

No redundant full affected run followed. Final self-review changes were covered by the 60-case targeted run; only documentation changed afterward.

Static/security verification:
- Ruff check on all source plus every changed test: all checks passed.
- Ruff format --check on all 33 changed Python files: 33 already formatted.
- Strict mypy: success, 132 source files.
- git diff --cached --check: clean.
- Explicit SQL-model/export metadata audit: 27 sections, all columns covered except auth_payload_encrypted and sync_jobs/generation_claims lease_token.
- Gitleaks executable: C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe; version 8.30.1; SHA256 17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c verified before use.
- Actual protect --staged --redact=100 --no-banner: 114,690bytes scanned, zero leaks. Commit hook repeated that scan with the verified tool on process PATH.
- Actual detect --source . --log-opts=6503304e395f43d731878b9dc007d841d6dd9be0..e8590d62b1978ae88afeda8776151af548a4edac --redact=100 --no-banner: 1 commit, 114,690bytes, zero leaks.
- Final report-inclusive range is scanned after the report commit; its exact SHA/result is recorded in the coordinator handoff and C mirror.

One self-review was completed. It found and fixed the reproduced durability, identity precision, cancellation and resource-cleanup edges above. A fresh independent review is still required by the coordinator; this report is not self-acceptance.

## Runtime and teardown proof

Every command selected the D5 backend working directory explicitly. sys.executable was X:/Projects/Hyperion/backend/.venv/Scripts/python.exe for locked dependencies only; imported hyperion and privacy.service paths were proven to resolve under this selected worktree's backend/src. No original checkout modules were executed implicitly.

The initial/final 60-case runs reused the already pinned public tzdata 2026.5 dependency read-only from durable-sync/.cache/d1b-runtime. Before handoff it was copied, without installation or mutation of that source, into the D5-owned ignored .cache/d5-runtime. 635 public package/metadata files were verified byte-identical by deterministic manifest hash 7afb37f2c80ec723d2dec22f4e9d4523331f81f87fd14b8721222b71ac85cade.

Final PYTHONPATH:
```text
X:/Projects/Hyperion-worktrees/private-data-lifecycle/backend/src;X:/Projects/Hyperion-worktrees/private-data-lifecycle/.cache/d5-runtime
```
Explicit CWD, interpreter, privacy.service module path and tzdata 2026.5 module path were printed and checked. On that final task-owned dependency path, tests/data/test_retention.py plus tests/data/test_privacy_routes.py passed **7 tests in 13.02 seconds**. The public dependency cache remains ignored and available for review reproduction.

Exact cleanup used Git Bash scripts/test-data-down.sh /tmp/hyperion-test-b26983552158.rZsaBu.env. Guarded project identity/labels and absence of unexpected volumes were checked; only its PostgreSQL/Redis containers, network and generated env file were removed. Follow-up docker ps/network label queries returned no resources. No other project was stopped or deleted. Worktree status was clean after the code commit before adding this report.

## Follow-on gates and limitations

Q2 must prove actual container/host paths, exclusive runtime ACL, filesystem flush semantics, independent recovery failure domain and latest-copy provenance. Two local filenames in tests do not prove host-loss recovery. Q2 owns stopped/quarantined package restore, real pg_dump/restore source/target rehearsal, journal mount preservation, replay-before-exposure and offline-writer exclusion. D5 supplies the actual CLI/protocol; its synthetic restored SQL fixtures are not physical backup proof.

Partial malformed journals deliberately require quarantined evidence-preserving operator recovery; automatic repair only appends a verified complete prefix. Unknown latest-copy history remains unavailable. The external journal contains pseudonymous UUID/time and remains protected/retained while any corresponding backup could return. DELETE does not immediately purge offline backups.

The current Windows file protocol and ACL checks were exercised locally. POSIX file locking/owner modes are implemented but this Windows-host verification does not claim native Linux crash/power-loss behavior. Storage fsync can stall at the OS layer; there is no invented timeout guarantee.

Q1 still owns a fresh actual two-page browser run against the integrated D5 startup fixture. D3/R3/R4 activation, broad integrated acceptance and final Q3 SECURITY.md citations remain follow-on. No production backup, actual account, browser session or provider was touched by D5.


## D5-R1 review correction — 2026-10-16

The fresh combined review at code e8590d62b1978ae88afeda8776151af548a4edac / report head592637e6195bf1c722b61e82c74aedc578ec3c15 found one P1: initialization fsynced the new journal directories but omitted the existing directories containing their names. This risks losing recoverable intent after a crash and indefinite quarantine; missing files already fail closed, so this is not a silent-resurrection claim.

The correction starts from that exact clean592637e6 branch, with no base/dependency adoption. Journal.initialize still creates exactly one child directory per existing configured mount root (parents=False), preserves Windows private ACL setup, and now calls _sync_directory(path.parent.parent) before creating each journal file. POSIX order is: mkdir/private directory; fsync existing containing root; create+fsync journal file; fsync new journal directory; repeat independently for the copy; create+fsync lock file; fsync its containing primary directory; then normal check. Any new containing-directory fsync OSError becomes JournalUnavailable before successful initialization. No automatic cleanup, retry initialization, request-time mkdir, missing-as-empty behavior or new storage system was added.

RED command, backend CWD with the existing task-owned runtime:
```text
python -m pytest tests/data/test_erasure_journal.py -k 'mount or parent_flush' -q --tb=short
```
Result before production fix: **3 failed,1 passed,11 deselected in21.18seconds**. The actual call sequence omitted both existing roots; injected failures at either root were never invoked and initialization wrongly returned. The existing missing-ancestor refusal passed. An earlier command used a wrong relative test-edit path and selected no tests; it made no file change and is not counted as RED evidence.

GREEN command after the four-line production correction:
```text
python -m pytest tests/data/test_erasure_journal.py -q --tb=short
```
Result: **15 passed in67.25seconds**. The instrumentation preserves the actual helper call and verifies both existing root calls occur while the new journal directory exists but before its file exists. It checks the complete directory-sync order. Parameterized root-failure cases prove initialization, reinitialization, normal check, append and async generation admission all fail closed afterward, with no lock or affected journal file admitted. A separate test confirms missing mount ancestors are never synthesized. All prior real-file fsync/copy/short-write/process-crash/concurrent-append cases remain green.

Focused static checks: Ruff clean; both changed Python files already formatted; strict mypy success for journal.py; git diff --check clean. One self-review checked the exact code path, existing exception propagation, complete creation-component coverage under parents=False, and unchanged Windows/CLI/quarantine/empty-backup behavior. No unrelated product change or broader regression repeat occurred.

The selected backend CWD, dependency-only interpreter X:/Projects/Hyperion/backend/.venv/Scripts/python.exe, actual journal module under this worktree's backend/src, and tzdata2026.5 under this worktree's .cache/d5-runtime were printed and verified. No SQL/Redis target, provider, browser or helper was created; the prior D0 project remains torn down. Tests used synthetic pytest-managed temporary directories only and all subprocesses exited. No active task resource requires teardown.

This Windows-host instrumentation establishes the required call sequence and injected failure propagation; it is not native POSIX power-loss or independent-storage qualification. Q2 still owns qualified mount/ACL/filesystem behavior, latest independent copy provenance and physical backup/restore proof. The existing Windows implementation's documented host qualification boundary is preserved.

Gitleaks8.30.1 executable SHA256 was freshly verified as17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c. The correction/report commit and exact final committed-range scan result are recorded in the C mirror attestation and coordinator handoff after commit. The same Astra reviewer owns scope closure; this correction is not self-acceptance or M2 acceptance.


## D5-R1 final handoff attestation (C staging mirror)

Final clean correction/report head: 853fe0d29176a7f2064d4125f95b63558bce9466.
Previous reviewed report head: 592637e6195bf1c722b61e82c74aedc578ec3c15; original code e8590d62b1978ae88afeda8776151af548a4edac; original exact base 6503304e395f43d731878b9dc007d841d6dd9be0.
Only journal.py, test_erasure_journal.py, the lifecycle runbook and this report changed for D5-R1. git status --porcelain was empty.
Verified Gitleaks 8.30.1 staged and commit-hook scans each covered 8,500 bytes with zero leaks. Final detect range 6503304e395f43d731878b9dc007d841d6dd9be0..853fe0d29176a7f2064d4125f95b63558bce9466 scanned 3 commits / 138,044 bytes with zero leaks.
Focused RED: 3 failed / 1 passed / 11 deselected. Focused GREEN: all 15 journal tests passed in 67.25 seconds. Ruff and format checks passed for both changed Python files; strict mypy journal.py passed. No SQL/Redis resources were provisioned; no live target, provider or browser was used; all test subprocesses completed.
The same Astra reviewer closed D5-R1 with scoped PASS at `853fe0d29176a7f2064d4125f95b63558bce9466`; no findings remain in that review. This call-order and failure-propagation fix does not certify Q2 physical recovery/storage qualification.
