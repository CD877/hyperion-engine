# Baseline exporter tests after schema evolution

The normal backend suite uses the current migration head and current models.
The schema0009 export contracts run in a separate Python process and a separate
D0 disposable database. Do not set the normal suite migration target to 0009.

From a repository root with backend dependencies installed, use Bash (Git Bash
on Windows, not WSL Bash) and the reviewed D0 helpers:

```bash
root="$PWD"
test_env="$(bash "$root/scripts/test-data-up.sh" </dev/null)"
trap 'bash "$root/scripts/test-data-down.sh" "$test_env"' EXIT
source "$test_env"
unset HYPERION_TEST_MIGRATION_TARGET
(cd "$root/backend" && python -m pytest tests/test_db_fixtures.py::test_existing_migrations_applied tests/evaluation/test_export_baseline.py -q -s --tb=short)
```

Use the project-managed Python interpreter (`uv run python` or its virtualenv)
rather than a system interpreter without project dependencies.

The parent test creates a local temporary shared Git clone, checks out exact
commit `94e5559f1c0a45e275d0f92435c24511aa4da71a`, and provisions its own D0
target. No fetch occurs in the test. A fresh worker imports the legacy package,
models and ORM metadata from that checkout; it loads the current standalone
exporter and shared D0 guard/fixture infrastructure. It explicitly selects 0009
only inside that worker. The four SQL cases remain individual visible pytest
tests in `_baseline_sql_cases.py`, which is deliberately outside default test
discovery. Worker failures preserve their pytest diagnostics and fail the parent;
there is no skip or live/configuration fallback.

The worker's root conftest is cut off and its Python path is explicitly set
before imports. The source drift and imported-package path guards stay active.
The parent checks its current-head database and Python imports/search path are
unchanged, and the worker's database identity differs. Temporary checkout cleanup
checks the resolved target lies inside its generated temporary root; D0 tears
down only the generated project. Captures contain synthetic fixtures and are
removed with that temporary root.

Q1/CI prerequisites are explicit:

- Git must already contain the exact baseline commit object and its tree.
  Verify with `git cat-file -e 94e5559f1c0a45e275d0f92435c24511aa4da71a^{commit}`.
  A shallow checkout that omits it must fetch suitable history in CI setup;
  tests fail before legacy Docker provisioning if the object is absent.
- Git, Docker Compose and the existing D0 runtime prerequisites are required.
  Windows uses Git Bash discovered beside Git; set `HYPERION_TEST_BASH` to an
  explicit Git Bash executable if installation discovery is unsuitable.
- Existing backend dependencies must be installed. No particular drive,
  original developer checkout, private capture or provider credentials are needed.

A no-SQL subset remains available for quick pure checks:

```bash
cd backend
python -m pytest tests/evaluation/test_export_baseline.py -q -k 'not immutable_legacy_sql_capture'
```

