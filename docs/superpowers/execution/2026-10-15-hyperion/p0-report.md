# P0 setup and safe baseline report

Date: 15 October 2026. Owner: execute_p0. Status: DONE_WITH_CONCERNS — setup and authorized baseline complete; frontend baseline formatting defect recorded. Parent task review and architecture/product pressure-test rulings remain separate from this report. No product implementation or release-readiness claim is made.

## Exact selected source and isolation

- Source checkout: X:\Projects\Hyperion; branch main; HEAD 94e5559f1c0a45e275d0f92435c24511aa4da71a, exactly the reviewed baseline. Cached origin/main is two commits behind local main. No fetch or push performed.
- Before setup, git worktree list showed only the source main checkout. Target X:\Projects\Hyperion-worktrees\private-release and branch codex/hyperion-private-release were absent. Verified absolute target and unchanged HEAD before creation.
- Integration checkout: X:\Projects\Hyperion-worktrees\private-release; branch codex/hyperion-private-release.
- Plan commit aa752608475d0bb7755853ac1d2982cb8e52f636 copies exactly the seven reviewed 2026-10-15 documents from source. No other untracked source material copied.
- Setup commit d456a59d9746b123395316f94e25a4a736b37e0e creates ledger.md and contracts-index.md. Subsequent P0 record commit adds this report and updates approval/board/tooling ruling.
- Original main, seven untracked original planning documents and user-owned validation-log.md are preserved. No source reset, cleanup or live ingestion/migration. Product source and both lockfiles remain unchanged.

Initial restricted-shell Git produced worktree/permission errors on X:. The approved explicit source/target setup and checks succeeded under normal tool escalation. Native worktree creation cannot target this X: repository from the chat's non-Git C: staging folder; the approved Git CLI fallback was used. This is not an implicit change of verification checkout.

## Durable records and scratch workspace

[Ledger](ledger.md) contains approval, exact worktree/base/plan commit, task fields, preflight ownership/interface rows, one row per master task, queue and rulings. [Contracts index](contracts-index.md) names producer files, shared fixtures and consumer tests/tasks. The recorded independent plan review closed H1/H2/M1-M4; the concurrent pressure tests are pending parent rulings before product implementation. Explicit owner approval removes the old plan-approval gate.

Executed the installed skill script through C:\Program Files\Git\bin\bash.exe:

```text
bash C:/Users/owner/.codex/plugins/cache/claude-plugins-official/superpowers/6.4.1/skills/subagent-driven-development/scripts/sdd-workspace docs/superpowers/plans/2026-10-15-hyperion-delivery-master.md
```

It created .superpowers/sdd/2026-10-15-hyperion-delivery-master with the correct plan-path marker and first-line ledger identity. git check-ignore confirms the scratch ledger is ignored. Durable and scratch ledgers link to each other. Reserved empty backend/evaluation/local/2026-10-15, ignored through backend/evaluation/local/.gitignore. No private data captured; restrictive directory permissions must be applied/verified by R6a before writing private evidence.

Applicable local guidance: source CLAUDE.md read; no AGENTS.md found in source tree or X:/Projects and X:/ ancestors. Approved design explicitly supersedes old locked heuristic claims. Q3 owns eventual source handoff/security reconciliation. Parent requested manual named-task extraction because task-brief only parses numeric Task headings; ruling recorded, approved plan headings retained.

## Locked dependency setup

All commands below ran in the integration checkout, never against another checkout's source or environment.

| Command / working directory | Exit | Evidence |
|---|---|---|
| uv sync --frozen / backend | 0 | CPython 3.12.13; new local .venv; 96 locked packages installed; editable package points to this integration checkout. Cache C:\Users\owner\AppData\Local\uv\cache. Cross-filesystem hardlinks fell back to copying. |
| pnpm install --frozen-lockfile / frontend | 0 | pnpm 9.15.9; 458 packages reused from X:\.pnpm-store\v3; zero downloads; lockfile up to date. |
| git diff --exit-code -- backend/uv.lock frontend/pnpm-lock.yaml | 0 | Both lockfiles unchanged. |

No .env copied from source. No global package-manager upgrade, new dependency, source symlink or other-checkout venv reuse.

## Safe baseline check results

Backend commands use uv run --frozen. Process-local DATABASE_URL and REDIS_URL were set to synthetic localhost port 1 targets to prevent accidental live datastore access. The selected decision/recommender/profile fixtures use mock sessions/FakeRedis. Full SQL/ingestion/security suites were not run: D1a must replace the existing destructive ingestion fixture and install the shared parsed-DSN/Compose-project/sentinel guard first.

| Command / working directory | Exit | Actual result |
|---|---|---|
| uv run --frozen pytest tests/decision tests/recommender tests/profile -q / backend | 0 | 271 passed in 1.56s |
| uv run --frozen ruff check . / backend | 0 | All checks passed |
| uv run --frozen ruff format --check . / backend | 0 | 144 files already formatted |
| uv run --frozen mypy / backend | 0 | Success: no issues found in 80 source files |
| pnpm test / frontend | 0 | 16 tests in 2 files passed; 3.25s |
| pnpm typecheck / frontend | 0 | tsc --noEmit passed |
| pnpm lint / frontend | 0 | No ESLint warnings or errors; command prints Next lint deprecation notice |
| pnpm format:check / frontend | 1 | Existing formatting issues in 11 baseline files; see below |
| pnpm build / frontend | 0 | Next.js 15.5.15 production build passed, types/lint passed, 7/7 static pages generated |

Build used NEXT_TELEMETRY_DISABLED=1. Nonblocking tool notices: next lint is deprecated in the pinned Next 15 release, Browserslist data is six months old, and pnpm advertises an upgrade. They were not acted on because this is locked-baseline preparation.

### Baseline formatting defect and ownership

The 11 files are unchanged from ec25e4c, so this is a reproduced baseline defect rather than a P0 regression. Do not blanket-reformat them during setup. Assign repairs to the owning planned task when each file is changed:

| File under frontend/src | Planned owner |
|---|---|
| app/decision-report/decision-report-client.test.tsx | U3 |
| app/decision-report/decision-report-client.tsx | U3 |
| app/decision-report/page.tsx | U3 |
| app/dna/dna-client.tsx | U2 |
| app/recommend/page.tsx | U3 compatibility handoff |
| components/api-status.tsx | U1 |
| components/decision-card.tsx | U3 then U4 serially |
| components/dna-card.tsx | U2 |
| components/exclusions-list.tsx | U2/U4 serial handoff |
| components/recommendation-card.tsx | U3 |
| lib/api.ts | U1 then later U tasks serially |

P0 does not classify historical full-suite failures as passing or waived. The two old documented failures were outside this safe targeted run and remain unverified at this head. D1/Q1 must establish fresh safe full-suite evidence before private release.

## Docker and schema0009 availability

- Docker client/server 29.4.1 available. Existing hyperion-postgres uses pgvector/pgvector:pg16 at 127.0.0.1:5432; existing hyperion-redis uses redis:7-alpine at 127.0.0.1:6379. Other Sentinel containers were merely listed and never touched.
- docker exec hyperion-postgres pg_isready -U hyperion -d hyperion returned accepting connections, exit 0.
- docker exec hyperion-postgres psql -X -v ON_ERROR_STOP=1 -U hyperion -d hyperion ran BEGIN TRANSACTION READ ONLY; SELECT version_num FROM alembic_version; COMMIT; and returned exactly 0009, exit 0. No personal rows, credentials or configuration values printed.
- In-container PostgreSQL executables: /usr/bin/psql, /usr/bin/pg_dump, /usr/bin/pg_restore. No host psql/pg_dump/pg_restore or gitleaks found on PATH.
- No disposable test DB created or test URL selected by P0; D1a/parent's minimal infrastructure slice owns the strict guard and isolated generated target. Required naming: hyperion_test_<12 lowercase hex digits>, matching generated Compose project plus explicit sentinel. R6a schema0009 harness must use it before exporter test execution.

Host tools: Git C:\Program Files\Git\cmd\git.exe (2.51.0.windows.1); Git Bash C:\Program Files\Git\bin\bash.exe; uv C:\Users\owner\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe (0.11.7); pnpm C:\Users\owner\AppData\Roaming\npm\pnpm.ps1 (9.15.9); Node C:\Program Files\nodejs\node.exe (22.19.0); system Python C:\Python313\python.exe; selected backend Python X:\Projects\Hyperion-worktrees\private-release\backend\.venv\Scripts\python.exe (3.12.13); Docker C:\Program Files\Docker\Docker\resources\bin\docker.exe.

## Remaining concerns and next work

1. Parent integrates pressure-test rulings before product changes. Setup readiness does not authorize schema/product implementation within P0.
2. R6a is next after a guarded disposable schema0009 test target exists: consistent read-only source/corpus snapshot plus preserved old engine, before live sync/migration or profile/ranking changes. No dependency on future D5 export.
3. Producer contracts D1a/R2a must agree and be reviewed before consumer work. Their early fixture contains exact shared roots and schemas; consumers must not invent a second schema.
4. Full SQL suite remains intentionally held for D1a fixture safety. Frontend formatting baseline defect needs owning-task resolution before release.
5. gitleaks is absent; commit hook warns secret scanning skipped. Commits contain reviewed setup/planning documents only. Install/run the intended secret scan before release as part of the quality gate; no secret material added here.
6. No public release, real Steam journey, data refresh, restore or outcome validation was performed. These remain their named later tasks.

Task-review verdict: pending parent review of P0 setup/report commit. No child agents were spawned.
