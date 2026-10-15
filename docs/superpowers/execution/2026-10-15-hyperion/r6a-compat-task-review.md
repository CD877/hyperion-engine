# R6a compatibility task review

Result: findings requiring correction before acceptance (two Minor findings; no Critical or Important findings).

Reviewed worktree: X:\Projects\Hyperion-worktrees\baseline-tests.
Exact HEAD: 7d5ad71a2c417c5fbb0d0d1dd69868418752ee4f.
Exact base: 236e6c3339b59a79de40a82456df12bf041b20bf.
Implementation: 5f6b363515006849c585b30d9207da1cc9c1418d.
The worktree was clean when inspected. Review made no changes to its files, index, HEAD, or branch.

## Findings

1. **Minor — worker captures escape the temporary root promised for cleanup.** `backend/tests/evaluation/legacy_baseline_runner.py:153` launches child pytest without `--basetemp`. The child cases use `tmp_path` (`_baseline_sql_cases.py:160`, `:250`, `:270`), so pytest places captures in its normal retained temporary directory, outside `generated`. The finally block at runner `:194` only removes `generated`; the parent's empty-root assertion consequently cannot prove capture cleanup. Runbook `docs/runbooks/baseline-export-tests.md:38` and report `r6a-compat-report.md:64` overstate removal of these captures. Actual exposure is synthetic fixture artifacts and temporary disk use, not personal data or the original baseline artifacts. Fix: pass a dedicated child `--basetemp` beneath the newly generated root (for example `generated / "pytest"`) so the existing resolved containment check and removal own the captures too; verify this with a bounded helper/argument or failure-path check and keep the docs accurate.

2. **Minor — the claimed diff-check pass does not match the exact submitted diff.** `docs/runbooks/baseline-export-tests.md:58` has an added blank line at EOF. Read-only `git diff --check 236e6c3339b59a79de40a82456df12bf041b20bf HEAD` reported `new blank line at EOF`, contrary to `r6a-compat-report.md:50` claiming a pass. Fix: remove the extra EOF blank line and rerun the exact base-to-final-HEAD diff check; report the actual check result.

## Requirements and quality assessed

- The changed-file list is exactly three test/helper Python files, the runbook, and the report. Product exporter/source, shared database fixtures/guard, and D0 scripts have no diff against the specified base.
- The unchanged exporter retains its immutable 94e5559f1c0a45e275d0f92435c24511aa4da71a product-source diff/status guard. The current-source refusal test remains a required failure check.
- All four original SQL tests and their fixture payload/assertions are retained in the explicit child module; only source-root routing changes. This preserves 1008 rows, null/minority coverage, privacy/hash checks, one physical connection, actual read-only INSERT rejection, newer-schema refusal, and interruption without completion.
- Default collection no longer overrides the shared session migration target to 0009. The parent uses current imports and the unchanged head migration fixture. The child selects 0009 only in its fresh interpreter and independently generated D0 target.
- Local Git object availability is checked before provisioning; clone checkout is detached at the full exact SHA and checked again. The child verifies its imported package location, source HEAD and schema revision. Missing commit, checkout, setup and child pytest errors fail instead of skipping or switching to current source. No network fetch or private capture dependency is introduced.
- Native subprocess argument arrays and quoted Bash positional arguments avoid shell interpolation of checkout/interpreter/state paths. Git Bash discovery scans Git ancestors and supports the documented override. Normal source/path/module objects in the parent are checked before/after; no parent sys.modules insertion or sys.path mutation is introduced by the loader.
- Parent checks worker database identity differs, worker revision is 0009, and its own database identity/revision remain unchanged. Supplied successful evidence records head0012, child0009 and distinct databases.
- Generated D0 environment replaces inherited database/Redis URLs. Returned worker diagnostics redact generated DSNs and passwords. Required child failures remain visible through nonzero status/output; D0 teardown failure is also raised. Teardown uses the unchanged exact-project helper. Recursive clone cleanup resolves its target and checks containment within the chosen temporary parent.
- CI prerequisites are explicit: baseline object/tree available before tests, Bash/Git Bash, Git, Docker Compose/D0 prerequisites and installed backend dependencies. A shallow checkout missing the baseline fails clearly; no particular drive or developer checkout is required.

## Evidence and limits / declined to judge

Reused the supplied evidence rather than rerunning SQL: mixed group 10 passed with child 4 passed; final parent boundary 1 passed with child 4 passed; reported Ruff check/format pass. Inspected the exact diff, current files, report, fixture/source guards, local exact baseline commit availability and clean status. Independently ran the exact base-to-HEAD whitespace check, which produced finding 2. No SQL, live database, provider access or personal data output occurred during this review.

- Full backend behavior and recommendation/product correctness: outside this test-only change; no full suite rerun or product acceptance claim.
- Actual provider/live capture behavior and the preserved original capture artifacts: deliberately untouched and outside this synthetic compatibility review.
- Fresh SQL execution or reproduction of host WinError10055: supplied bounded runs are sufficient for this diff; repeating database suites would add activity without resolving these two static findings.
- All Linux/macOS/Windows installation variants and paths containing spaces: not executed across hosts. The installed pytest parser shlex-splits the unquoted `-o pythonpath` override, but the correctly delimited worker PYTHONPATH independently retains the legacy source path, and the worker package-location guard rejects drift. Therefore this is not reported as a demonstrated functional portability failure.
- Exhaustive diagnostic-redaction/provisioning/timeout/teardown fault injection: not performed; reviewed explicit redaction and propagation paths, but supplied success evidence cannot establish every infrastructure-failure branch. No claim of exhaustive secret-leak testing.
- CI history-fetch configuration and scanner availability: prerequisites are documented; this diff neither implements the CI setup nor proves a gitleaks pass.


## Scoped closure review

**PASS — both Minor findings are closed.** Reviewed only the bounded changes from previously reviewed 7d5ad71a2c417c5fbb0d0d1dd69868418752ee4f through fix 3f4de19b0ea1b79086f91e26057fe2dadeb0f721 and final HEAD 6d7a00df8b9cd14432f61692d26c690d7a077137. The assigned worktree was clean. No product files, index, HEAD, branch or helpers were changed by this review.

- Finding 1 closed: the child now receives `--basetemp generated/pytest`. The child records actual basetemp, a created probe, and catalog capture paths; parent assertions prove those paths are contained and removed after successful completion. The bounded simulated-worker failure regression creates a real synthetic capture beneath that same root and checks nonzero failure visibility, secret redaction and deletion. Existing resolved-root cleanup remains authoritative. Reused supplied evidence: failure-cleanup regression 1 passed; focused mixed-boundary parent 1 passed with all 4 original legacy SQL cases passed, parent0012/child0009 separation and unchanged imports/path.
- Finding 2 closed: the extra runbook EOF blank is removed and the report corrects its earlier unstaged-only check claim. Independently ran `git diff --check 236e6c3339b59a79de40a82456df12bf041b20bf HEAD` against exact final HEAD; exit 0 with no diagnostics.

The supplied staged fix/report Gitleaks evidence reports zero findings; it was reused, not independently rerun. No SQL suite was rerun, no new review areas were opened, and all prior out-of-scope/declined-to-judge limits remain in force. No unresolved finding remains from this review.
