# Disposable SQL test infrastructure

Use Git Bash on Windows (C:/Program Files/Git/bin/bash.exe), Docker Desktop with
Compose v2, OpenSSL, and the backend Python environment. Run from the selected
checkout root. Do not use WSL's bash for the Windows Docker/runtime workflow.

```bash
root="$PWD"
test_env="$(bash "$root/scripts/test-data-up.sh")"
trap 'bash "$root/scripts/test-data-down.sh" "$test_env"' EXIT
source "$test_env"
export HYPERION_TEST_MIGRATION_TARGET=0009
(cd "$root/backend" && uv run pytest tests/test_db_guard.py tests/test_db_fixtures.py -q)
```

The helper generates a random 12-lowercase-hex ID, project
`hyperion-test-<id>`, database `hyperion_test_<id>`, random test-only credentials,
and loopback ephemeral ports. Postgres data uses tmpfs and Redis persistence is
disabled; stopping/recreating these containers discards test data. Pinned images
match the existing infrastructure. No production Compose file or .env is read.
The helper explicitly initializes pgvector because migration 0003 expects it.

stdout contains only the generated temporary env-file path; Docker diagnostics
go to stderr. Keep this file local and private (created with umask 077), never
commit it or print its contents. It contains only generated disposable credentials.
Source it in each test/API/worker process; this exports:

- TEST_DATABASE_URL and identical DATABASE_URL
- TEST_REDIS_URL and identical REDIS_URL
- HYPERION_TEST_RUN_ID, HYPERION_TEST_PROJECT, HYPERION_TEST_SENTINEL=disposable
- generated HYPERION_TEST_DB_USER/DB_PASSWORD/REDIS_PASSWORD for teardown

The provisioning helper always generates a new identity; inherited run IDs are
not reused. Teardown parses only allowlisted generated assignments without
executing the file, checks all project's container/network labels, refuses
unexpected project volumes, removes that exact Compose project, then removes the
env file. It leaves the file in place on failure for diagnosis/retry. Never use
Docker prune or a production Compose down command for these tests.

SQL fixtures are opt-in: pure/auth/synthetic tests do not need SQL.
`tests.db_guard.parse_test_database(env)` refuses missing TEST_DATABASE_URL,
non-loopback URLs, default port5432, generic/live names, query overrides,
non-generated roles, mismatched run/project metadata, and missing sentinel before
engine construction. `verify_compose_target(target)` inspects the real container
labels and port mapping before connection. `check_database(connection,target)`
requires current_database and database-resident run/project/sentinel settings
before migrations or truncation. SQL/connectivity/migration failures are errors.

Shared pytest fixtures are available through tests/conftest.py:

- db_engine applies existing Alembic migrations (DATABASE_URL=TEST_DATABASE_URL),
  imports all current registered models, and safely truncates registered quoted
  tables at session start/end.
- db_session wraps each test in an outer rollback transaction with savepoints,
  so application commits remain isolated.
- db_factory allows concurrent independent sessions/commits and safely truncates
  this run's tables before and after each requesting test.

The default migration target is `head` for D1. For R6a use a **new** environment
and `HYPERION_TEST_MIGRATION_TARGET=0009`, or override the session-scoped
db_migration_target fixture to return "0009". Already-newer databases are
rejected for a 0009 baseline; fixtures never downgrade them.

Standalone exporters can import `open_test_engine(os.environ)` and call
`await migrate_test_database(engine, parse_test_database(os.environ), "0009")`
before synthetic seeding/exporting. These are test utilities in
backend/tests/db_fixtures.py; set the backend directory as cwd/import root.
Use the exact guarded DATABASE_URL and REDIS_URL for any later API/worker
subprocess. Do not call production db.get_engine or start a live worker.

On this machine an existing dependency environment can run the isolated checkout
without installing a second copy of the large ML dependencies:

```bash
(cd backend && /x/Projects/Hyperion/backend/.venv/Scripts/python.exe -m pytest \
  tests/test_db_guard.py tests/test_db_fixtures.py -q)
```

pytest's local pythonpath resolves this checkout's src. This reuses installed
dependencies only. For an independently installed checkout, use uv sync --frozen
then uv run as above. Do not publish command output containing DSNs/passwords.

Known baseline failure on 2026-10-15: ingestion's
test_invalid_steam_id_rejected[0] expects Settings to reject zero although zero is
the existing unset sentinel. D0 leaves this product validation behavior unchanged.
