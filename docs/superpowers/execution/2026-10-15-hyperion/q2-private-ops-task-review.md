# Spec compliance: approved after scoped closure

## Current verdict — Q2-R1/Q2-R2 closed at70dbdec8

**Scoped closure:** same reviewer, exact fixed range `976a2b2dbef16a1342556c46a56721967d51151d` → `70dbdec8c625e26d28f4dd3e9a132d2490806c66`, selected `X:/Projects/Hyperion-worktrees/private-operations`. Reviewed the two requested corrections and new important breakage in this ten-file delta only. No new important findings; no open Q2 task-review findings remain. **Task quality: Approved.** This does not approve M2 or public release.

- **Q2-R1 closed:** `scripts/private-config-check.py:112` supplies the canonical defaults/file values; `:116` rejects conflicting inherited values for interpolation keys actually present in the two explicit Compose files. `:130` compares resolved service image IDs, app revisions/build inputs, model/runtime/journal paths, bindings and datastore credentials with that canonical selection. `:193` checks the selected immutable image revision/family labels; `:255-263` orders all checks before success. `scripts/private-common.sh:17` invokes the conflict gate before constructing Compose commands, and up's full checker runs before `up`/`run`. The unchanged migrate checker call now receives that same full gate; `scripts/private_catalog_operator.py:39` invokes it before catalog dispatch. Raw resolved configuration and command errors remain captured rather than printed.
- **Q2-R2 closed:** `scripts/restore.sh:11` now rejects an empty explicit `--latest` selection before the successful no-selection listing branch. `scripts/tests/test_archives.py:167` checks both the nonzero latest outcome and the still-successful list-only outcome, with no restore invocation.
- **Focused tests reviewed:** `scripts/tests/test_private_selection.py:138` exercises all17 interpolation inputs against up, migrate and catalog (51 conflict cases); `:190` checks resolved differences; `:233` reproduces an actual Compose backend override and rejects it; `:268` covers canonical defaults and positive/negative selected-image metadata. The report and scoped handoff record4PASS/14.458s, archives7PASS/2.243s, existing package units2PASS/0.010s, catalog units3PASS/0.049s and focused static checks. The reported positive checker path plus concrete negative tests are appropriate for these fixes; no unresolved code doubt warranted repeating them.
- **Evidence independently checked:** C and source `q2-report.md` both SHA256 `38b4dd015b045248a76023a12fae61d9ea7f0a3d123d015c1d8fd1d2df7b74f8`. `.cache/q2-package/q2-r1r2-handoff.json` names the exact fix range and clean handoff. The actual `q2-r1r2-70dbdec.log` records1commit/29,271bytes/no leaks; the corresponding JSON is empty and hashes to `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`. The old final-handoff receipt remains correctly scoped to976a2b2; it is not substituted for the fix receipt.
- **Scope and limits:** no app/image COPY, datastore, Compose, D0, model or lock inputs changed in the fix delta. Existing image/runtime/recovery evidence retains its original tuple and historical scope. R6 HTTP latency, common-head Q1, genuine Steam Q3, Node patch follow-up and the previously documented durability/security limits remain separate gates. The report/handoff attest focused test execution; this reviewer inspected the test implementation and evidence rather than regenerating test output. No private configuration, cookies, captures, provider operation, full drill or broad suite was accessed/run.
- **Review mechanics:** no new fix review package was supplied, so the exact fixed Git diff was read directly, without history rediscovery. Initial sandbox access to that read was denied; a scoped read-only approval succeeded. Only this review artifact was edited; checkout/index/HEAD/branch state remained untouched.

## Historical initial review at976a2b2 — superseded by the closure above

**Review scope:** accepted `93c8bc2d29a98d53e585d2f65a60f637e0f50b64` → `976a2b2dbef16a1342556c46a56721967d51151d`, selected checkout `X:/Projects/Hyperion-worktrees/private-operations`. Combined task spec/quality review, read-only, no helpers. The supplied extended diff was read in bounded chunks; truncated tool output was recovered where needed, without Git rediscovery or a repository crawl.

**Package identity:** 243,569 bytes; SHA256 `7f2b9dcda13a4bf337c9294e992c3d390bd9c6141b01d6a45738758c13edb735`. The C report SHA256 independently matches `be506ca68659ebcc7fc7493ae5badaeae095f86ca4504f5df66221e1d75d5b2e`. Final handoff receipt identifies the exact head, clean state, app-input parity and accepted-93c8 D0 parity. The report's older implementation base is distinguished from this review comparison base.

The implementation substantially satisfies Q2, including explicit migrations, bounded image contexts, separate worker, loopback bindings, protected configuration, public-only catalog import, actual isolated recovery and honest security/runtime qualifications. Two operational defects below prevent approval of the task as currently implemented.

## Strengths

- `backend/Dockerfile:1`, `frontend/Dockerfile:1`, `infra/docker-compose.private.yml:2` and `backend/private_preflight.py:15`: pinned bases, frozen dependency installation, named UID10001, read-only application roots, dropped capabilities, protected secret mounts and preflight checks are explicit. Startup checks existing journals/model/schema; it does not initialize history or migrate implicitly.
- `scripts/backup.sh:15` and `scripts/backup.sh:20`: unique owned partials and same-volume atomic no-replace publication address the actual concurrent-writer failure. `scripts/restore.sh:19` checks gzip before SQL and uses an explicit target-specific nonempty confirmation plus a single SQL transaction. Existing archives are preserved.
- `scripts/private_catalog_bootstrap.py:159`, `scripts/private_catalog_bootstrap.py:143` and `backend/tests/observability/test_catalog_bootstrap.py:40`: the importer requires the named empty target, streams allowlisted public columns in one transaction, preserves unknown historical vector provenance and tests rollback after earlier batches were inserted.
- `scripts/restore_drill.py:517`, `scripts/restore_drill.py:689` and `scripts/restore_drill.py:704`: application cleanup stays separate from unchanged D0 teardown; latest-copy availability is checked with the primary mount omitted; the worker drill uses actual lease expiry and an owned TLS provider. The recorded full drill is correctly attributed to source4896006/image3b699, not the later app image.
- `backend/src/hyperion/sync/__main__.py:54` and `backend/src/hyperion/sync/__main__.py:69`: shutdown prevents a new claim after maintenance and wakes an idle worker while allowing an active slice to finish. The report supplies deterministic idle/active/preclaim evidence and the separate actual PID1 exit0/0.907s result.
- `backend/src/hyperion/observability/logging.py:27` and `backend/src/hyperion/observability/logging.py:93`: recursive structured redaction and the stdlib formatter remove credential fields and exception payloads while retaining bounded categories. The new SQL queue summary uses the existing lease expiry, not invented progress.
- `docs/private-operations.md:46`, `docs/private-operations.md:87` and `docs/private-operations.md:96`: A10 legacy compatibility, operator latest-history provenance and the limits of local two-disk recovery are stated accurately.

## Important — should fix

### Q2-R1 [P2]: validate the configuration Compose will actually launch

**Location:** `scripts/private-common.sh:20`, `scripts/private-up.sh:7-19`; associated validator `scripts/tests/assert_private_config.py:97-102`.

`private_value` and `private-config-check.py` read the protected file, and the image revision/family checks inspect image IDs from that file. The Compose invocation then inherits the parent process environment. Compose environment interpolation can override the file's `PRIVATE_BACKEND_IMAGE`, `PRIVATE_WEB_IMAGE`, datastore images, runtime/journal mount sources and credentials. The resolved validator checks backend-image equality across services but never compares these resolved values with the protected values or checks the selected app image's actual revision. A stale exported backend tag therefore passes the earlier check of a different SHA and can be launched or rebuilt, breaking the fixed-revision/private-input guarantee. An inherited runtime or journal source can likewise differ from the paths whose prerequisites were checked.

**Focused evidence:** actual baseline+private `docker compose config --format json`, entirely synthetic environment and `--env-file NUL`, resolved the backend image to `unverified-backend:synthetic-override`; the actual existing validator accepted it. This was a config-only check, with no container creation and no real configuration read. The code establishes the separate file-reader/inherited-environment paths; the probe establishes that the final validator does not close the mismatch.

**Fix:** use one canonical, validated configuration for all Compose commands, either removing conflicting inherited interpolation variables or rejecting differences before any mutation. Validate the actual resolved image IDs/revisions/families and runtime/journal source paths against that canonical selection. Apply the same selection policy to migration and catalog operations, which construct Compose commands independently. Add a synthetic conflicting-environment regression that fails before any `up`/`run`.

### Q2-R2 [P2]: fail an explicit latest restore when no archive exists

**Location:** `scripts/restore.sh:8-14`.

When `--latest` finds no matching archive, `filename` becomes empty and the script falls into the no-argument listing branch, then exits zero. An explicit recovery request consequently reports command success without restoring anything. This regresses the previous explicit no-backups failure and makes unattended/operator recovery checks unreliable.

**Focused evidence:** ran the real selected `restore.sh --latest` under native Git Bash with an exported synthetic `docker` function supplying the checked fixture identity and an empty archive listing. Result: `EMPTY_ARCHIVE_LATEST_EXIT=0`. No actual Docker invocation, database operation or file mutation occurred.

**Fix:** immediately reject an empty result inside the `--latest` branch; reserve successful list-only behavior for invocation without a restore selection. Add an empty-listing regression asserting nonzero and no restore invocation.

## Critical / minor

No additional critical or minor actionable findings.

## Cannot verify from the diff / retained gates

- Actual physical image contents, Windows ACL/fsync/flock behavior, independent disk availability, original runtime/data preservation and final running state are historical runtime evidence, not properties a source diff alone proves. The supplied report and sanitized final handoff receipt retain exact identities and observations. This review did not inspect secrets, raw cookies, private captures, Docker Env/config output or run those drills again.
- The diff contains no D0 changes relative to accepted93c8; the handoff receipt also records D0 parity. The original datastore pins and original pgvector bytes remain separate from private patched images. Final app source c4a7/backendfc530/webdc220, PostgreSQL source43d8/cb0ec8 and Redis source1f213/724cbc remain an explicit tuple. The reported final restore preserves19,219 vectors, unknown provenance, users0, schema0012 and the exact semantic hash; no repeated restore was needed for a source-level doubt.
- Backend/web/PostgreSQL OS unresolved counts133/111/155 and Redis unknown/unfixed/reachability limits remain disclosed. Zero missing published fixed versions is not a vulnerability-free claim. Node22.23.3's announced October21 security boundary remains a private-loopback qualification with public readiness false; this review does not replace the coordinator's primary-source security assessment.
- The original guarded SQL result remains44PASS+1setupError; the isolated midnight rerun remains1PASS/6.48s. They are not a combined full-suite green claim. No existing suite, model audit, full journal drill or900-run fill was repeated.
- R6 storage900PASS224.0546875MiB is separate from failed actual GET/POST p95. M2 remains false; P1 performance work, final common-head Q1 verification and genuine Steam Q3 acceptance remain external gates.
- Linux operator setup is documented separately; the recorded physical qualification is this Windows host. No Linux, host-loss, offsite or physical power-loss certification is inferred.

## Focused unchanged-code checks and test limits

- **Risk: inherited baseline services could attach original names, ports or volumes.** Read only `infra/docker-compose.yml` to inspect the merge dependencies: baseline has no datastore ports; volumes are project-scoped, while fixed container names require the private override. No original service was queried or changed.
- **Risk: the new redaction boundary could expose existing login/narrator exception text.** Searched logging calls only in `backend/src/hyperion/auth` and `backend/src/hyperion/narrator`, then read `narrator/caller.py:166-203`: observed login categories and narrator error type/status are structured rather than raw exception payloads. One attempted specifically named `ingestion/steam_api.py` path did not exist; no broader discovery followed. This check is not a claim that every possible logging caller was audited.
- The first synthetic-config probe could not write its temporary env file in the sandbox. It did not run Compose; a subsequent file-free `NUL`/synthetic-environment probe completed. The failed-probe temporary path was checked and no directory remained. Native Git Bash initially could not start in the sandbox; the approved scoped retry used only the synthetic Docker function and returned the result above. These are reviewer-tool limitations, not product test failures.
- No source/index/HEAD/branch mutation, helper delegation or broad test execution occurred. This review artifact is the sole retained output.

## Historical initial task quality: needs fixes

The implementation has strong recovery evidence and appropriately narrow security claims, with meaningful transactional, concurrency and shutdown tests. Fix the mismatch between checked and resolved launch configuration and the false-success empty latest restore, then perform scoped closure; the existing evidence does not need wholesale regeneration.
