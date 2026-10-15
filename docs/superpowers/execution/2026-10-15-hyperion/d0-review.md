# D0 independent task review

## Spec compliance

- **Issues found.** Cleanup does not fail closed when Docker network or volume enumeration fails (`scripts/test-data-down.sh:37`, `scripts/test-data-down.sh:43`), so the required identity checks are not guaranteed before destructive teardown.
- Reviewed base: `d456a59d9746b123395316f94e25a4a736b37e0e`.
- Exact reviewed implementation SHA: `d2cf3b494a4090236cb322aceb331282c743ef2c`. The controller identifies `b092486a45aab1139ed0b3c0903e497e2116f696` as a subsequent report-only commit; that commit is not the code-review target.
- Review inputs: D0 brief, supplied complete diff package, and implementer report from the task checkout. Initial combined tool output truncated part of the package; only the omitted relevant section was fetched again. Changed source files were not separately reread, and no Git commands or passing suites were repeated.

## Strengths

- `backend/tests/db_guard.py:26` requires an explicit parsed test DSN, generated database/role, loopback nondefault port, matching run/project, and sentinel; `backend/tests/db_guard.py:71` verifies actual Docker labels and binding before engine creation. There is no live/default fallback.
- `backend/tests/db_fixtures.py:59` checks database-resident identity on opening, and `backend/tests/db_fixtures.py:74` / `backend/tests/db_fixtures.py:107` check it before migrations and truncation. Only schema `0009` or `head` is accepted, with no downgrade. The old ingestion drop-all/broad-skip fixture is removed (`backend/tests/ingestion/conftest.py:1`).
- `backend/tests/db_fixtures.py:132` returns independent engine-backed sessions; `backend/tests/test_db_fixtures.py:74` proves separate backend PIDs and uncommitted/committed visibility. Session rollback isolation and a real failed fixture setup are also covered (`backend/tests/test_db_fixtures.py:36`, `backend/tests/test_db_fixtures.py:46`).
- `scripts/test-data-up.sh:6` generates the identity and credentials; `infra/docker-compose.test-data.yml:9` and `infra/docker-compose.test-data.yml:25` publish loopback ephemeral ports. `scripts/test-data-down.sh:8` parses allowlisted assignments without executing the state file.
- `backend/tests/conftest.py:33` exposes opt-in shared fixtures without making SQL autouse; existing client/auth/synthetic fixtures are preserved. The runbook documents the R6a baseline interface and Windows Git Bash workflow (`docs/runbooks/disposable-test-data.md:60`).

## Issues

### Important — P1: Abort cleanup when resource enumeration fails

- **Locations:** `scripts/test-data-down.sh:37`, `scripts/test-data-down.sh:43`; destructive continuation at `scripts/test-data-down.sh:46`.
- The network listing is embedded in a `for` expansion, and the volume listing is embedded in `[[ -z ... ]]`. Bash does not propagate a failing substitution's status through these constructs under `set -e`. A failed listing is treated as an empty resource set. The script then invokes Compose teardown despite not having verified all network identities or the absence of unexpected project volumes, and deletes the state file on the apparent success.
- This breaks D0's explicit requirement that all targeted resources pass identity checks before cleanup. A transient/erroring inspection must retain resources and the state file for diagnosis or retry, rather than authorize deletion from missing evidence.
- **Focused reproduction:** ran the actual committed teardown script under Windows Git Bash with an exported mock `docker` function and a synthetic temporary state file. The mock returned exit 17 for network enumeration and exit 19 for volume enumeration, and intercepted all Docker commands. Output was `MOCK network enumeration failed`, `MOCK volume enumeration failed`, then `MOCK DESTRUCTIVE COMPOSE DOWN REACHED`. No real Docker command or database was invoked.
- **Fix:** capture each Docker listing in a checked standalone assignment before iterating or checking emptiness, explicitly aborting on failure. Add focused regression cases asserting that either enumeration failure prevents Compose teardown and preserves the state file. Apply the same checked-command pattern to the pre-provision existence checks at `scripts/test-data-up.sh:27` where failures likewise become empty results.

### Minor — verification tooling limitation

- The implementer report's verification section records that the commit hook skipped gitleaks because it was unavailable. This is not a secret-scan pass; the controller should preserve that qualification. It is independent of the cleanup defect and does not require a repeated application suite.

## Focused checks and evidence limits

- Named risk: migration subprocess could ignore the guarded URL. Inspected unchanged `backend/migrations/env.py:24` and `backend/src/hyperion/config.py:26`; Alembic loads Settings and uses its database URL, and the fixture explicitly supplies `DATABASE_URL=target.url` to the subprocess. No alternative migration target was found in that path.
- Named risk: missing model registration could leave fixture state behind. Inspected unchanged `backend/src/hyperion/models/__init__.py:1`; all exported current models are imported by the fixture, along with auth models (`backend/tests/db_fixtures.py:25`).
- Named risk: the one ingestion failure could be introduced by D0. The supplied diff does not touch the test or product configuration; unchanged `backend/src/hyperion/config.py:61` and `:89` define/permit zero. Accepted the report's 63 passes plus one existing zero-ID failure as bounded evidence, not a fully green suite.
- Accepted reported fresh-default-head 31-pass run, pure 27-pass run, schema0009 integration run, and identity-mismatch teardown refusal without rerunning them. The existing head is reported as 0009, so later D1 schema additions remain outside this review.
- Git Bash initially could not initialize its MSYS namespace inside the sandbox. The read-only shell-semantics check and mock-only teardown probe then ran successfully with approved escalation. No live services, database migrations, or product changes were performed by this review.

## Assessment

**Task quality: Needs fixes.** The implementation is focused and the SQL isolation boundary is well supported by meaningful tests. Fix the demonstrated fail-open shell error handling and verify those failure paths before accepting D0 and handing its cleanup helper to R6a.

## Closure addendum — scoped fix review

- **Spec compliance: PASS. Task quality: Approved.** The P1 enumeration failure finding above is closed. This addendum supersedes the earlier Needs fixes verdict for the reviewed D0 implementation plus this fix.
- Exact reviewed fix SHA: `06bdffbfbcf98ac50daaafbe8cf14198febc464f`; fix base: `b092486a45aab1139ed0b3c0903e497e2116f696`. Scope was the prior finding, its regression tests, and regressions introduced by this fix only.
- `scripts/test-data-down.sh:37` and `:46` now capture network and volume listings in standalone assignments with explicit nonzero abort branches. Neither failure can reach Compose teardown or state-file removal. The existing container listing remains a standalone assignment protected by `set -e`.
- `scripts/test-data-up.sh:27` and `:30` apply the same explicit checked-assignment pattern before provisioning. No cleanup trap is installed until these preflight checks succeed, so a listing failure cannot trigger Compose indirectly.
- `backend/tests/test_test_data_scripts.py:68` exercises all three teardown enumeration failures against the actual helper and requires nonzero exit, retained state, and no Compose call. `:77` checks that verified-empty cleanup still invokes exactly one teardown and removes state. `:85` exercises both provisioning enumeration failures, asserting no Compose invocation and retained generated state. The exported Docker function intercepts every Docker call; these tests do not require a live daemon or SQL.
- Reviewed the fix report's red result (4 failed, 2 passed) and covering green result (33 passed, including all six helper regressions). No unresolved risk justified repeating those passing tests, so no suites or live operations were run during this closure review.
- **Remaining findings in this fix: none.** The earlier gitleaks tooling qualification and pre-existing zero-ID test failure remain recorded limitations; this fix does not change those results or claim a fully green application suite.
