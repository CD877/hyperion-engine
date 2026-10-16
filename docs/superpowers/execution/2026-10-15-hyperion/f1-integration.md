# F1 security dependency integration

Accepted source: dependency-security, final clean b3a183acabd8e8de5da5e8581cbba5f6af42e8c8. Fresh Astra combined review and bounded documentation closure PASS, no open findings; see f1-security-task-review.md. The sole P3 corrected the historical direct PostCSS value to8.5.9; final8.5.23 remained unchanged.

Selected integration: X:/Projects/Hyperion-worktrees/private-release, codex/hyperion-private-release, exact clean starting c0fc86868342fd3cf2d3238bb737d8771b8c9b75. Coordinator performed mechanical adoption only:

| Reviewed source | Integrated commit |
| --- | --- |
| adc70bbb2a6865ba2591f4edb4b5a48405ff87ed | 8722ad9 |
| 006148eb9cd772c042dd61e99f737822e025f73b | 162d2e8 |
| b49b868697c341626b78f62ea92f0fbbf084b4ba | f93a9ed |
| b3a183acabd8e8de5da5e8581cbba5f6af42e8c8 | 6be342f3a42bbf926cf5985686d24abcb06caad5 |

The source's accepted-dependency merge067e23e8 is not cherry-picked: integration already contains those accepted U4/R3 ancestors. Automatic pyproject merge retains the accepted Ruff first-party section. All five changed files (four dependency declarations/locks and report) exactly match reviewed source Git blobs, independently checked after adoption. git diff --check c0fc..6be342f passes. No new product code or compatibility correction was introduced. Configuration-only adoption does not justify repeating the author's unchanged runtime suites.

Inherited actual author evidence: production pip-audit104 packages/0 skips/0 findings, pnpm66 dependencies/0 findings at every severity; isolated new backend970-test complete prefix/0 skips, final adopted-source336 affected plus9 baseline checks/one deliberately deselected SQL-capture case; final frontend173 tests/23files, types/lint/build; Ruff257/mypy135; Linux installed graph exactly equals audited104 pins; real unchanged modelCPU384 finite normalized/artifact rejection and timezoneDST probe. These are not Q1 final aggregate/browser or Q2 package/OS/restore certification. The full source report records original/intermediate failures and exact cleanup.

Original main independently remains 94e5559f1c0a45e275d0f92435c24511aa4da71a. No original runtime, live datastore or private baseline was mutated by adoption. No SQL target or extra model build was created. Final integration delta scan is recorded below after documentation adoption; a later documentation-only commit may record that scan result without misrepresenting its range.

Next: explicit accepted source/runtime refresh for R6b and Q1, full Q2 package/recovery implementation, final common-head testing, Q3 real Steam/release report and final whole-branch review. M2 is not passed.

Final actual integration scan: hash-verified Gitleaks8.30.1, executable17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c, literal committed range f767f24170fb984b2715a87f82b042177c0f09cc..14686d6ca1c2d819bc1b82e98486682f4b4481d3. Six commits/245,593 bytes scanned, exit0/zero findings; Git independently counts6. Full redaction/default rules/no new allowlist; process config overrides cleared. Detailed protected report/log remain in the established temporary scanner directory as scan-f1-integration-14686d6.json/.log. This record is added in a subsequent documentation-only commit outside that range; its staged hook also scans the new text. No repeat application tests were run during exact-blob integration.
