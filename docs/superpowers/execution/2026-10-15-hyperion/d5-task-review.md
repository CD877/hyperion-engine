# D5 independent combined review — 2026-10-16

Current verdict: **SCOPED PASS at `853fe0d29176a7f2064d4125f95b63558bce9466` — D5-R1 closed; no remaining findings in this combined review.** The original review found one P1 durability issue. Its history is retained below, followed by the same reviewer's narrow closure evidence. This passes the D5 code-review scope, not M1/M2 or Q2's physical recovery qualification.

## Exact scope

- Selected source: `X:/Projects/Hyperion-worktrees/private-data-lifecycle`, branch `codex/hyperion-private-data-lifecycle`.
- Base: `6503304e395f43d731878b9dc007d841d6dd9be0`.
- Reviewed code: `e8590d62b1978ae88afeda8776151af548a4edac` (36 paths, 2,808 additions / 33 deletions).
- Original report-inclusive HEAD: `592637e6195bf1c722b61e82c74aedc578ec3c15`. Independently confirmed the only path changed after the original code head was `docs/superpowers/execution/2026-10-15-hyperion/d5-report.md`; source status was empty.
- Closure head: `853fe0d29176a7f2064d4125f95b63558bce9466`, directly atop that original report head. Same selected checkout and base; clean source status independently confirmed. Closure inspects only the four-path fix diff and associated evidence.
- Read applicable source `CLAUDE.md`, the D5 brief/preparation/report, A1–A9 amendments and coordinator seam decisions, A10 account-context contract, producer contracts index, and lifecycle runbook. Sentinel routing does not apply to this repository.
- Product inspection was read-only. No helpers, live data, SQL connection, provider calls, migration, package provisioning, host tuning, or broad duplicate suite. One real temporary-file initialization instrumentation and one metadata-only audit used the selected source and the shared interpreter strictly as a dependency runtime. Temporary synthetic files were removed automatically.

## Original finding D5-R1 — P1, now closed: persist the parents of newly created journal directories

Location: `backend/src/hyperion/privacy/journal.py:176-185`, specifically the `mkdir` at line 177 and the `_sync_directory(path.parent)` at line 185.

`initialize()` creates each journal's previously absent directory, fsyncs the new journal file, then fsyncs that new directory. It never fsyncs the pre-existing directory containing the new directory's name (`path.parent.parent`). The later lock-file sync is also confined to the new primary directory. Thus the file entries inside the new directories are flushed, but persistence of the newly created directory entries themselves is not established before initialization succeeds. Subsequent append/check operations only fsync journal file descriptors and do not close this gap.

On a POSIX filesystem that requires the containing-directory flush, a crash after initialization and an acknowledged early erasure can therefore lose a journal directory despite both append fsync calls having succeeded. A missing journal correctly causes quarantine afterward, so this is **not** a claim that the current code silently reactivates the erased account. It is a loss of the durable/recoverable intent guarantee and can leave recovery permanently blocked. Q2's later storage qualification does not make an omitted code-level flush happen. The Linux system-interface documentation explicitly distinguishes file synchronization from synchronization of its containing directory: [fsync(2), DESCRIPTION](https://man7.org/linux/man-pages/man2/fsync.2.html).

Independent reproduction: import the actual selected module, wrap `_sync_directory` to record its arguments while preserving the original call, and initialize two fresh directories below one task-owned temporary parent. Result:

```text
module=X:\Projects\Hyperion-worktrees\private-data-lifecycle\backend\src\hyperion\privacy\journal.py
directory_sync_calls=primary,copy,primary
created_directory_parent_synced=False
reproduction=confirmed missing parent-directory sync; Windows instrumentation only
```

This proves the missing call sequence, not actual Linux power-loss behavior. No physical durability qualification is claimed.

Requested correction: before successful initialization, explicitly fsync each newly created directory's existing parent as well as the journal/lock files and their containing directories. Propagate a parent-directory fsync failure as initialization failure. Add a focused regression that checks all required directory entries are flushed and injects a failure at this new boundary; preserve Windows's explicitly qualified behavior and Q2's remaining physical-storage gate. Do not introduce new storage services or automatic cleanup/reinitialization of partial histories.

## Checks with no additional finding

- **Export:** explicit per-table allowlists and exact primary-key iteration cover all 27 sections. Independently loaded ORM metadata without opening an engine: every owned table is present, every export key exactly matches its table's primary key, and the only omitted columns are `platform_identities.auth_payload_encrypted` plus the two live `lease_token` fields. Seven legacy owner tables are explicitly covered. Nested retained profile Steam identity is converted to an exact decimal string; full legacy text, observations and old maximum anchors remain included. Shared features use a database UNION for deduplication.
- **Streaming lifetime:** one REPEATABLE READ transaction, global transaction admission lock, matching User read lock, and journal check precede response headers. Byte chunking uses the server cursor and an encoded current row, with finite stream/SQL/idle limits. Cancellation/error cleanup rolls back. The documented database-side row materialization limitation is honest.
- **Durable intent ordering:** account lock precedes the process-shared journal lock; complete matching histories and both file fsyncs precede private SQL deletion/commit. Short writes loop. Complete-prefix repair, malformed-tail quarantine, duplicate/read reflush, and startup/worker reconciliation are present. Repeated cancellation waits for the append task to finish before releasing the account transaction. Partial-copy failure blocks admission; a complete journaled generation remains revoked even if SQL deletion fails.
- **Identity isolation:** replay resolves a generation to its currently matching User before legacy deletion, so A's record cannot select same-Steam B. Login/upsert, session issuance, refresh, shared account guards, D2/D3 guards, worker finalization and legacy feedback are fenced. Logout and DELETE omit ambient cookie deletion. Delayed cleanup compares exact session owner/generation; generation-scoped rate keys are safe, and old bare-ID quota keys are left to their documented TTL.
- **Retention:** the new retention tick selects at most 100 oldest parents and rechecks under captured account locks. It preserves queued/running continuations, run-referenced/latest profiles, linked observations, current data, and one deterministic maximum old playtime sample per account/app; FK cascades and shared-store preservation match the schema. This is the new tick's bound, not a claim that all historical worker/import operations are globally capped at 100 rows.
- **Claims and follow-on scope:** the runbook/report distinguish code protocol from Q2 storage/host ACL/fsync qualification, independent latest-copy provenance, physical backup/restore, and Q1 browser acceptance. Later D3 activation must preserve these guards. No migration or new service was introduced.

## Evidence and limitations

Independent execution used backend CWD and `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`, with `PYTHONPATH` selecting this checkout's `backend/src` and task-owned `.cache/d5-runtime`. Module paths were printed and verified. The metadata audit returned `PASS sections=27 legacy_tables=7 exact_primary_keys=True`; initialization instrumentation reproduced D5-R1. No reviewer SQL target was needed or created.

Author evidence was inspected, not misrepresented as a fresh reviewer run: final focused **60 passed**, final task-runtime **7 passed**; broad earlier **376 passed / 2 failed / 1 warning**, including the known anonymous-IP expectation and the WinError10055 setup failure whose exact test later passed twice. Reported 128 MiB export was 134,232,142 bytes with 1,288,111 peak traced Python bytes, 16 KiB maximum chunk, and 36,864-byte sampled working-set growth. The report records static checks, the exact staged/final Gitleaks scans, and exact disposable-target teardown. No aggregate-green claim follows from the broad run.

This review does not pass M1/M2, final private release, Linux package crash/power-loss qualification, actual independently recoverable storage, full backup recovery, or the fresh two-page browser gate. Those remain with their named owners after D5-R1 closure.

## Same-reviewer D5-R1 closure — 2026-10-16

**PASS; no remaining findings.** Reviewed the exact `592637e6195bf1c722b61e82c74aedc578ec3c15..853fe0d29176a7f2064d4125f95b63558bce9466` diff: four added production lines in `privacy/journal.py`, focused journal regressions, and the lifecycle runbook/report updates. No unrelated code, changed dependency/base, or broadened operational authority was introduced.

The production change calls `_sync_directory(path.parent.parent)` after creating/privatizing each journal child and before creating its journal file. Because `mkdir(parents=False)` creates exactly one child below an already existing mount root, this covers every new directory component. Both roots follow the same sequence. The existing file fsync, containing-directory fsync, lock-file fsync and final validation remain intact. The existing outer exception handler converts a containing-root fsync `OSError` to `JournalUnavailable`; at that boundary the affected journal file and final lock cannot have been created. Existing partial-store/missing-file checks then prevent admission or implicit reinitialization. Windows ACL setup and its documented directory-durability qualification limit are preserved.

Independently repeated only the original initialization instrumentation against the fixed selected module. The real initialization ran in fresh, automatically cleaned C-workspace temporary directories with distinct synthetic mount roots; the observation wrapper delegated to the original helper and checked that each new journal directory existed while its journal file did not yet exist at the parent flush:

```text
module=X:\Projects\Hyperion-worktrees\private-data-lifecycle\backend\src\hyperion\privacy\journal.py
directory_sync_calls=primary-mount,primary-mount/journal,copy-mount,copy-mount/journal,primary-mount/journal
both_created_directory_parents_synced_before_file_creation=True
D5-R1_closure=PASS call sequence; Windows instrumentation only
```

Inspected the new exact-order test, parameterized primary/copy parent-flush failures (including failed subsequent initialize/check/append/async generation admission), and missing-ancestor refusal test. The author reports RED **3 failed / 1 passed / 11 deselected**, followed by GREEN **15 journal tests passed in 67.25 seconds**, plus focused Ruff/format/mypy and the verified final Gitleaks scan of **3 commits / 138,044 bytes / zero findings**. Those author runs were not duplicated or claimed as reviewer executions.

No SQL/Redis/Docker target, provider call, browser, helper, or broad rerun was used for closure; no product file was edited. This closes the code-level initialization omission only. Q2 still must qualify actual Linux/host ACLs, filesystem durability, independent latest-history recovery and physical backup/restore; Q1 still owns fresh browser acceptance. Later D3 activation must retain the reviewed lifecycle fences.
