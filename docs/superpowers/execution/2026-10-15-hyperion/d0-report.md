# D0 report — disposable test database boundary

Status: implementation complete, committed in isolated task branch; ready for
independent parent review. Not integrated/cherry-picked.

- Task worktree: X:\Projects\Hyperion-worktrees\test-db-boundary
- Branch: codex/hyperion-test-db-boundary
- Source: X:\Projects\Hyperion-worktrees\private-release,
  codex/hyperion-private-release
- Base: d456a59d9746b123395316f94e25a4a736b37e0e
- Implementation commit: d2cf3b494a4090236cb322aceb331282c743ef2c
- This report is a subsequent documentation-only commit.
- Integration source was at the expected ancestor/HEAD when branched. Its three
  already-modified execution documents were left untouched.
- No product modules/schema/ranking, live DB, source DB migrations, live worker,
  main, or integration worktree were changed.

## Delivered scope and interfaces

Owned implementation paths:
scripts/test-data-up.sh; scripts/test-data-down.sh;
infra/docker-compose.test-data.yml; backend/tests/db_guard.py;
backend/tests/db_fixtures.py; backend/tests/conftest.py;
backend/tests/ingestion/conftest.py; backend/tests/test_db_guard.py;
backend/tests/test_db_fixtures.py; docs/runbooks/disposable-test-data.md.

Provisioning creates cryptographically random 12-lowercase-hex identity and
credentials, project hyperion-test-<id>, DB hyperion_test_<id>, generated role
ht_<id>, loopback ephemeral ports, pinned pgvector/Redis images, tmpfs PostgreSQL
and nonpersistent Redis. No fixed container names/shared volumes/production
Compose/.env/default live credentials or ports. It verifies current_database
before provisioning SQL and initializes pgvector required by existing migration0003.
stdout is only a generated private temporary env-file path; no credentials appear
in this report or helper stdout.

Teardown parses an allowlisted env file without executing its contents, requires
explicit matching run/project/sentinel/role, verifies every scoped container and
network label, refuses unexpected project volumes, then removes only that exact
project and state file. Missing state metadata cannot borrow inherited identity.

Guard API in backend/tests/db_guard.py:
- parse_test_database(env) -> TestDatabase (DSN excluded from repr).
- verify_compose_target(target) verifies actual Docker project/run/sentinel and
  exclusive 127.0.0.1 published Postgres port before engine construction.
- confirm_database_identity(target, observed) checks current_database plus
  database-resident run/project/sentinel settings.

Reusable API in backend/tests/db_fixtures.py:
- async context manager open_test_engine(env)
- await migrate_test_database(engine,target,revision), revision "0009" or "head"
- await check_database(connection,target)
- await truncate_test_tables(engine,target), quoting registered table identifiers
- db_engine session fixture defaults to head; override db_migration_target or set
  HYPERION_TEST_MIGRATION_TARGET=0009 for standalone R6a.
- db_session wraps one connection in an outer rollback transaction/savepoints.
- db_factory returns async_sessionmaker(db_engine,expire_on_commit=False) with
  genuinely independent connections/transactions (NullPool), and guarded table
  cleanup before/after each requesting test. Real backend-PID and uncommitted/
  committed visibility assertions prove the concurrency seam.

All existing models, including auth User, are registered in test utilities.
Product migrations/env.py is unchanged within D0 ownership. Pure tests never
request SQL automatically. Existing synthetic/auth/client fixtures are preserved.
No fallback DB or broad exception-to-skip remains in the ingestion fixture.

## R6a commands and environment

Use Windows Git Bash, not Windows System32/WSL bash. From the selected task or
reviewed consumer checkout root:

```bash
root="$PWD"
test_env="$(bash "$root/scripts/test-data-up.sh")"
trap 'bash "$root/scripts/test-data-down.sh" "$test_env"' EXIT
source "$test_env"
export HYPERION_TEST_MIGRATION_TARGET=0009
(cd "$root/backend" && uv run pytest tests/test_db_guard.py tests/test_db_fixtures.py -q)
```

Use a new generated environment for schema0009; already-newer databases are
rejected, never downgraded. For D1 unset HYPERION_TEST_MIGRATION_TARGET to use head.
The generated file exports TEST_DATABASE_URL and identical DATABASE_URL,
TEST_REDIS_URL and identical REDIS_URL, HYPERION_TEST_RUN_ID,
HYPERION_TEST_PROJECT, HYPERION_TEST_SENTINEL=disposable, and generated credentials
required by the helper. Source this same file for every intended test process.
Do not print or commit it. Teardown deletes it after successful cleanup.

Standalone R6a exporters can use, from backend as cwd/import root:

```python
import os
from tests.db_guard import parse_test_database
from tests.db_fixtures import open_test_engine, migrate_test_database

target = parse_test_database(os.environ)
async with open_test_engine(os.environ) as engine:
    await migrate_test_database(engine, target, "0009")
    # Synthetic seed/export only on this verified engine.
```

No production db.get_engine or live worker is needed. On this machine we reused
installed dependencies without modifying that environment:
 /x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest ...
pytest's local pythonpath and Alembic's local prepend_sys_path load the selected
task checkout, as confirmed by stack traces. uv sync is available for a separate
consumer environment if desired.

## Verification evidence

TDD: pure guard assertions were first run against callable empty seams:
25 failed (missing identity rejection/acceptance behavior). The unsafe fixture
context assertion also failed before implementation. They passed after guard
implementation; no connection was made for rejected URL cases.

Final focused schema0009 command (in generated env, backend cwd):
```
/x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest tests/test_db_guard.py tests/test_db_fixtures.py tests/ingestion -q --tb=short
```
Result: **63 passed, 1 failed, 0 skipped, 0 errors**, 15.62s.
The one failure is the known pre-existing
tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0].
Expected: Settings validation raises ValidationError/ValueError for STEAM_ID="0".
Actual: get_settings() accepts zero, so pytest reports DID NOT RAISE.
Unchanged config.py line61 defines zero as the unset default; line89 explicitly
allows v==0. Unchanged integration test line300 expects an exception.
git diff --exit-code d456a59 -- backend/src/hyperion/config.py
backend/tests/ingestion/test_integration.py returned zero/no changes.
This belongs to later input-validation ownership; D0 does not modify it.

Real SQL identity for that run:
- run bcc7c925c48d
- DB hyperion_test_bcc7c925c48d
- project hyperion-test-bcc7c925c48d
- schema upgraded from empty through0009, with explicit database sentinel.

Separate final fresh default-head infrastructure command:
```
/x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest tests/test_db_guard.py tests/test_db_fixtures.py -q --tb=short
```
Result: **31 passed, 0 failed/skipped/errors**, 5.17s.
Identity: run74926666909f; DB hyperion_test_74926666909f;
project hyperion-test-74926666909f; loopback port61539.
Existing head is0009. Fresh helper bootstrap, actual migration, independent
transactions, legacy rollback isolation, and cleanup all exercised.

The nested regression removes TEST_DATABASE_URL while deliberately setting
DATABASE_URL to an unsafe live-shaped literal. Real fixture setup returns
one error/nonzero, never skip or fallback. Earlier missing-pgvector setup also
produced seven setup errors (no skips); initializing the extension in the
disposable infrastructure fixed that cause.

Negative teardown: changed only project metadata to "hyperion" in a temporary
state copy. Helper refused with "mismatched test identity"; both dedicated
containers remained. Valid teardown then removed only the generated project.
All projects created in this task, including initial failed-provisioning runs,
were removed. Final Docker query for the disposable sentinel returned no
containers. No broad Docker prune was used.

Pure/no-SQL verification: 27 passed (guard + unsafe-engine + nested setup check)
with no TEST_DATABASE_URL sourced in the parent run.
Owned-file ruff check passed; ruff format --check: 6 files already formatted;
bash -n on both helpers passed; git diff --check passed.
The existing commit hook warned gitleaks was not installed and skipped that
scanner. This is a recorded tooling limitation, not a secret-scan pass claim.

Requested whole-tests safety scan:
rg over backend/tests for create_all/drop_all/TEST_DATABASE_URL/live-shaped
localhost URLs/truncate/drop found no remaining unguarded destructive fixture
or fallback connection. Remaining destructive SQL is only guarded
truncate_test_tables; unsafe URL literals are controlled rejection tests.
No full application suite was run, per D0 brief.

## Remaining limits

Parent independent review/integration remains outstanding. No contract/schema
additions for future D models were introduced. No provider unknowns or external
provider calls were involved. R6a must generate its own fresh disposable target;
all D0 targets and temporary credentials were cleaned.

## Review fix round 1 — Docker enumeration failures

Review source: d0-review.md supplied by the controller. Fix-round base:
b092486a45aab1139ed0b3c0903e497e2116f696. Scope is the reviewed P1 shell
enumeration error handling and its regressions; no product/SQL fixtures/schema
or unrelated validation behavior changed.

Verified cause: command substitution inside a for expansion or [[ ... ]]
condition does not propagate failed Docker listing status through set -e.
Before the fix, the actual helper treated Docker exit17 (network list) and exit19
(volume list) as empty resource sets, reached Compose teardown, and deleted state.

Changes:
- test-data-down.sh captures network/volume listings in standalone assignments
  with explicit failure branches before loops/emptiness checks. Any listing
  failure returns nonzero before Compose or state removal.
- test-data-up.sh uses the same checked-assignment pattern for container/network
  pre-provision checks, as requested by the review.
- New backend/tests/test_test_data_scripts.py runs the actual helpers under
  Windows Git Bash with an exported mock docker function. Every Docker call is
  intercepted, so none can reach the real daemon. Three teardown failure cases
  (container23/network17/volume19) require nonzero, no Compose call, and retained
  state; a verified-empty success case still removes state and invokes exactly
  one Compose down. Two provisioning failure cases require no Compose call and
  preserve the generated state file.

Red command, backend cwd:
```
/x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest tests/test_test_data_scripts.py -q --tb=short
```
Before implementation: **4 failed, 2 passed**, 1.55s. The reported network/volume
teardown cases returned0, and both provisioning cases reached Compose. Existing
container-enumeration abort and successful empty teardown already passed.

Final covering command, backend cwd:
```
/x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest tests/test_test_data_scripts.py tests/test_db_guard.py tests/test_db_fixtures.py::test_unsafe_target_rejected_before_engine_creation tests/test_db_fixtures.py::test_missing_url_fails_fixture_setup_instead_of_skipping -q --tb=short
```
Output: **33 passed in 3.77s**, 0 failed/skipped/errors.
This includes all six helper cases plus pure guard/fail-closed fixture checks.
ruff check on the new test: All checks passed.
ruff format --check: 1 file already formatted.
bash -n scripts/test-data-up.sh scripts/test-data-down.sh: exit0.
git diff --check: exit0. Self-review confirms only reviewed failure paths changed.

No real Docker calls, live services, database migration, full application suite,
or integration/cherry-pick occurred in this fix round. Earlier SQL evidence and
known zero-ID failure remain as recorded above. Gitleaks remains unavailable;
its previously recorded skipped scan is not represented as passing.
