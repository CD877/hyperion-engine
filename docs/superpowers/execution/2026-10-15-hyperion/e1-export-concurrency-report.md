# E1 export concurrency report — 2026-10-16

## Identity and result

- Selected checkout: X:/Projects/Hyperion-worktrees/export-concurrency, branch codex/hyperion-export-concurrency.
- Exact accepted base: e8f37a66f7743911aa999aaf9a568647fd42ec09.
- Implementation commit: 216b56f26d04604f10511a4b6c426745bfd258e6.
- This report is a separate commit; its final exact clean head and committed-range scan are attested in the C staging mirror and coordinator handoff after commit.
- Scope: privacy/service.py, new tests/data/test_privacy_concurrency.py, and the existing stream-timeout test in test_privacy_export_large.py. No route, activity writer, schema, dependency, test factory, frontend, or peer checkout changes.

Native worktree creation cannot select this repository/destination from the non-Git C staging chat. The explicitly authorized Git fallback verified accepted private-release HEAD/clean status, destination absence, and branch absence before creating this isolated worktree. Original main and peer resources were preserved. No helpers, providers, browser, real account, private corpus, or original/live DB were used.

## Root cause and bounded design

The actual admission SELECT pg_try_advisory_xact_lock establishes the REPEATABLE READ snapshot. A real profile record_app_activity transaction can update/commit User.last_active_at after that snapshot but before User FOR SHARE. PostgreSQL then raises SQLSTATE40001. Deterministic SQL instrumentation observes the real admission result and commits the actual activity writer at that boundary, without changing the SQL/result. The original route returned500; the direct service failed at User FOR SHARE. PostgreSQL documents this exact row-lock conflict and the requirement for a fresh transaction at https://www.postgresql.org/docs/current/transaction-iso.html#XACT-REPEATABLE-READ.

The service now permits at most three acquisition attempts. Each attempt creates a fresh session/REPEATABLE READ transaction, obtains the existing single-export transaction advisory admission, then acquires User FOR SHARE. Only SQLSTATE40001 and55P03 from that row-acquisition call are retried. A2second SET LOCAL lock_timeout bounds each account-lock wait; failed attempts roll back and close before reacquisition. The original expected generation remains immutable and is compared again; the durable journal is checked after successful locking. Acquired stream transactions reset lock_timeout to its prior0 setting.

Three failed acquisition attempts return503 export_busy with Retry-After2; admission refusal still does so immediately. The one300second total deadline spans every acquisition attempt and the stream. Expiration before yielding the iterator returns503, with no attachment/header/body started. Only expiration of that actual deadline is translated; unrelated TimeoutError and other SQL failures escape. Once the iterator is yielded, no transaction or response is retried, even before its first SQL row. Stream timeout/cancellation/SQL failure still aborts and releases the transaction. The existing route already enters acquisition before StreamingResponse sends headers, so no route edit was necessary.

Single-export admission remains global at every attempt; releasing it between attempts permits another request to win, in which case this request returns503. The three2second lock waits are bounded, plus connection/setup/cleanup; this is not a promise that all operations finish in exactly6seconds. Statement30second and idle-transaction60second limits remain. Sustained contention legitimately returns retryable503. No buffering, isolation downgrade, new service, generation rebinding, or stream replay was introduced.

The complete27-section stream, reference expansion, SQL JSON size preflight, canonical4MiB run ceiling,16KiB chunks, and primary-key bounded traversal are unchanged. Existing old/new trace and memory tests verify those boundaries.

## Executed verification and failures

All commands used backend CWD in the selected checkout, explicit PYTHONPATH=X:/Projects/Hyperion-worktrees/export-concurrency/backend/src, and dependency-only interpreter X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe. Printed module-origin proof resolved privacy.service under this checkout and tzdata2026.5 under that F1 interpreter. Shell entry was explicitly C:/Program Files/Git/bin/bash.exe, never WSL or ambient bash.

Actual test commands (using the interpreter above):

1. python -m pytest tests/data/test_privacy_concurrency.py -q --tb=short: original implementation RED,2failed in10.23s; actual route500/40001 and direct SQL serialization failure.
2. Same file -k 'exhausted or rebinds or revocation or contention': RED,4failed in19.80s. Repeated-conflict and erase/relogin routes returned500; revoked generation could not reach the intended recheck; held-row contention exceeded the12second test deadline.
3. After bounded acquisition fix, same complete file:6passed in14.18s.
4. Added -k 'cancel or deadline or first_byte':2passed/1failed in7.76s. Cancellation and post-byte40001 handling passed; acquisition total timeout still returned500. After deadline handling, all3passed in6.99s.
5. Final affected suite: python -m pytest tests/data/test_privacy_concurrency.py tests/data/test_privacy.py tests/data/test_privacy_coverage.py tests/data/test_privacy_export_large.py tests/data/test_privacy_routes.py tests/data/test_run_trace_references.py -q -s --tb=short:38passed/1failed in45.96s. Existing test_stream_failures_release_admission[timeout] used a50ms deadline before acquisition and expired before streaming on this run, correctly returning the new503. This was not hidden or excluded.
6. That existing test now captures the actual asyncio deadline and reschedules it after the first byte, then awaits an Event rather than sleeping. The final command python -m pytest tests/data/test_privacy_concurrency.py tests/data/test_privacy_export_large.py::test_stream_failures_release_admission -q --tb=short passed all13 in18.79s. This covers all10 new cases and all3 existing stream-failure cases. Together the final affected runs cover all39 selected cases green; there was no redundant full suite/model/audit rebuild.

New proofs include real successful route200 with fresh snapshot, stable data after subsequent commit, repeated40001 returning503 before attachment headers, real erase/relogin preserving replacement data while the original request gets401, durable revocation recheck, actual55P03 lock timeout on all three attempts, cancellation during second acquisition, shared acquisition deadline, real40001 after a first byte without replay/splicing, and unrelated SQLSTATE22012 escaping without retry. Independent SQL probes acquire advisory and User NOWAIT locks after failure/cancellation. The original lifetime and full-owner coverage tests remain green.

Measured unchanged streaming bounds:

| Synthetic data | Output bytes | Peak traced Python bytes | Max chunk | Sampled RSS growth bytes |
| --- | ---: | ---: | ---: | ---: |
|32MiB|33,558,769|1,327,016|16,384|1,146,880|
|128MiB|134,232,272|1,370,261|16,384|36,864|

The separate single32MiB-row stable-snapshot test passed. Output was consumed incrementally to task test files, with parsing outside measurement. These are application bounds; PostgreSQL may materialize an encoded row.

Ruff check and format --check passed on all3 changed Python files. Strict mypy src/hyperion/privacy/service.py passed. git diff --check and staged diff check passed. Initial Ruff diagnostics were formatting/import issues corrected before the final checks. One author self-review verified exact SQLSTATE scope, per-attempt rollback/close, original generation/journal fences, shared deadline, untouched stream/reference implementation, and lack of retry after yield. The fresh coordinator review and Q1 retained actual-browser reproduction remain acceptance gates.

## Security and exact resource cleanup

D0 scripts/guards were unchanged. Generated project hyperion-test-113aa02f547e used env /x/Projects/Hyperion-worktrees/export-concurrency/.cache/e1-runtime/hyperion-test-113aa02f547e.kAByzZ.env. An E1 wrapper recorded this exact runID and env pointer before its first Docker invocation. D0 enforced random12hex identity, loopback/random ports, Compose labels, sentinel and connected SQL identity; real migrations ran through the existing guard. There was no fallback DB or skipped SQL test.

No app process was launched. After tests, explicit Git Bash scripts/test-data-down.sh with that exact env removed only its PostgreSQL/Redis containers, network and generated env. Subsequent docker ps, network ls, and volume ls queries filtered by that exact project label were empty. No global prune, unrelated process stop, host tuning, peer teardown or original runtime change occurred. The task-owned ignored shell-wrapper/pointer scratch is removed after final attestation; standard pytest-managed temporary files follow normal test-tool retention.

Gitleaks8.30.1 executable C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe was freshly SHA256-verified as17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c. Actual staged scan and commit hook each scanned20,506bytes with zero leaks. The final base-to-report-head committed delta scan and clean-tree evidence are recorded in the C mirror/handoff after this report commit. No new allowlist or scan baseline was introduced.

This is a narrow export concurrency correction, not M2/private-release acceptance. Q1 must rerun the retained real browser sequence against the accepted fix; the coordinator owns fresh combined review and bounded integration/closure.
