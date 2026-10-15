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
The initial unstaged-only diff check missed the runbook EOF blank in the
committed range; the corrected exact-range result is recorded below. Explicit
diff against base confirms no changes to
backend/evaluation/export_baseline.py, backend/src/hyperion or shared D0 fixtures.
The initial commit hook lacked gitleaks on PATH. The review-fix staged scan
below uses the independently verified task-local scanner.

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


## Scoped review cleanup

Review found two Minor issues and no Critical/Important findings. Fix commit:
3f4de19b0ea1b79086f91e26057fe2dadeb0f721, from reviewed task HEAD
7d5ad71a2c417c5fbb0d0d1dd69868418752ee4f.

Child pytest now receives --basetemp under the resolved generated root. Its
session fixture records the actual basetemp, probe and catalog capture paths;
the parent proves containment and deletion after successful SQL cases. A bounded
simulated worker failure creates a real synthetic file, returns failure diagnostics
containing a synthetic secret, and verifies nonzero status, redaction and removal.
The regression failed before the fix and then passed (1 passed in 0.56s).

One focused mixed-boundary command only:
`python -m pytest tests/evaluation/test_export_baseline.py::test_immutable_legacy_sql_capture_preserves_head_database -q -s --tb=short`
Result: 1 passed in 16.45s; four original child SQL cases passed in 5.05s.
Printed head 0012/child 0009 separation, parent imports/path unchanged, and
child_captures_contained_and_removed=true. Exact generated targets were torn down.
No broad suite or preserved artifact was rerun/touched.

Ruff check and format --check pass (3 files). Removed the runbook EOF blank.
Exact command `git diff --check 236e6c3339b59a79de40a82456df12bf041b20bf HEAD`
passed at the narrow fix commit; final handoff repeats it after this report commit.

Approved gitleaks 8.30.1 binary SHA256 was reverified as
17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c.
`gitleaks protect --staged --source <task-worktree> --redact=100 --no-banner --no-color --report-format=json`
with process-local config overrides cleared returned exit 0, zero findings for the
staged narrow code/runbook fix. Report/log are access-restricted outside Git under
the approved task-local scanner directory. The report-only stage receives the same
verified scan before commit; no full-history scan is claimed.
