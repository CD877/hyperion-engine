# R6a test compatibility report

Status: test-only compatibility implemented and verified; fresh parent review
and integration pending.

- Worktree: X:\Projects\Hyperion-worktrees\baseline-tests
- Branch: codex/hyperion-baseline-tests
- Exact base: 236e6c3339b59a79de40a82456df12bf041b20bf
- Implementation HEAD: 5f6b363515006849c585b30d9207da1cc9c1418d
- Report is a subsequent documentation-only commit.

The old exporter test was reproduced failing on a fresh disposable target:
`python -m pytest tests/evaluation/test_export_baseline.py::test_export_sql_full_universe_privacy_and_manifest -q --tb=short`
returned one setup error: schema0009 cleanup attempted newer model table
catalog_versions. Its exact generated project was torn down.

Removed the module-scoped 0009 override from normal collection. Four original
SQL cases now run explicitly in a fresh child interpreter, with legacy models
from a temporary local shared Git clone checked out at exact original product
commit 94e5559f1c0a45e275d0f92435c24511aa4da71a. The child uses its own freshly
generated D0 database at 0009; normal head fixtures stay unchanged. Source drift
and imported-package location guards remain active. There is no network fetch,
live fallback, skip or post-change legacy output substitution.

The worker retains individual pytest assertion/failure diagnostics for full
1008-row paging/null/minority/privacy/hash capture, one physical connection,
actual read-only INSERT rejection, newer-schema refusal and interrupted export.
The parent also tests current-source refusal and missing baseline Git object
failure, and proves its database identity/revision, imported module objects and
Python search path are unchanged. Temporary recursive cleanup validates the
resolved generated root first; both databases use reviewed exact-project D0
teardown. Credentials are removed from failure diagnostics.

Commands ran from backend using the installed project Python runtime, with
fresh generated D0 parent environment and HYPERION_TEST_MIGRATION_TARGET unset:

| Bounded check | Result |
| --- | --- |
| `python -m pytest tests/evaluation/test_export_baseline.py -q -k 'not immutable_legacy_sql_capture'` | 8 passed, 1 deselected |
| `python -m pytest tests/test_db_fixtures.py::test_existing_migrations_applied tests/evaluation/test_export_baseline.py -q -s --tb=short` | 10 passed in 17.71s; child 4 passed in 5.27s |
| Final added import/path proof: `python -m pytest tests/evaluation/test_export_baseline.py::test_immutable_legacy_sql_capture_preserves_head_database -q -s --tb=short` | 1 passed in 16.96s; child 4 passed in 5.38s |

Final printed boundary evidence: head_revision=0012, legacy_revision=0009,
databases_distinct=true, parent_imports_and_path_unchanged=true,
temporary_root_cleaned=true. No skips/errors in successful runs. One intermediate
mixed run exposed Git Bash discovery under mingw64/bin; ancestor discovery was
fixed before the successful runs. No full backend suite was repeated.

Owned test files pass Ruff check and Ruff format --check (3 files).
git diff --check passed. Explicit diff against base confirms no changes to
backend/evaluation/export_baseline.py, backend/src/hyperion or shared D0 fixtures.
Commit hook warned gitleaks unavailable; no scanner-pass claim.

Q1/CI prerequisite: exact baseline Git object/tree must already exist locally.
A shallow CI checkout must fetch suitable history during setup; tests do not
fetch and fail clearly when the object is absent. Existing Git, Docker Compose,
Bash/Git Bash and backend Python dependencies are required. No original
developer checkout, drive letter, private capture or provider credential is a
test dependency. Portable commands and HYPERION_TEST_BASH override are documented
in docs/runbooks/baseline-export-tests.md.

No preserved baseline-export worktree/artifact, original main, product source,
provider or live database was touched. All generated SQL projects were torn down;
successful tests asserted temporary clone/capture roots were removed. Parent
provides the fresh scoped review before integration.
