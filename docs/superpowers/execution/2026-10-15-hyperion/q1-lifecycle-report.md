# Q1 lifecycle harness and auth recheck — 16 October 2026

Bounded test/tooling continuation. This prepares fresh review; it is not full Q1, M1, M2, live Steam, restore or private-release acceptance.

- Selected checkout: `X:/Projects/Hyperion-worktrees/browser-lifecycle-harness`, branch `codex/hyperion-browser-lifecycle-harness`.
- Exact accepted base: `62f0205ce3f588a0115fd2c0215c0899c0adfae0` (accepted D5/U3).
- Initial code: `bca18ea01a8187408c640d669ae26a126f5d6b2e`; final code: `8ef9efe6a1cbb590b06bc486c6a5991dca1c07e2`. Report head is supplied in final handoff and resolved in C staging after commit.
- Created this explicitly requested new worktree; preserved old browser-harness at clean `0450e3db1d5fcc5a919683a9c4ef68834dfab4a4`. No reset or moving-base adoption.
- Five owned source/config files only: runner, factory, isolation tests, rate-limit test and Alembic config. Production `backend/src`, D0 scripts/Compose/guards/fixtures, schema0009 baseline seam, package/lock and all three existing auth spec bodies remain byte-identical to the accepted base.

## Implemented lifecycle boundary

The clean runner environment strips inherited journal paths/scratch metadata. Only after unchanged D0 PostgreSQL URL/container/custom SQL identity checks, Redis labels/exclusive loopback binding/authenticated ping and head migration does it allocate one run-owned temporary scratch root. No API/worker is running during initialization; the per-run D0 project is fresh and its backup directory is proven empty.

The scratch root is a direct system-temp child named `hyperion-e2e-<exact run ID>-<random suffix>` with an exact run/project/disposable ownership marker. Configured journals must be exactly `primary-mount/journal/intents.jsonl` and `copy-mount/journal/intents.jsonl` below that root. Unrelated/rebound paths, wrong owner metadata, nonempty backup set, aliases/links and uninitialized/missing histories are rejected. The factory performs this qualification before app creation/traffic and retains the existing connected SQL identity check before lifespan admission.

The runner invokes the real D5 CLI `python -m hyperion.privacy initialize --quarantined --empty-backup-set-confirmed`, then a fresh real `Journal.check()` validates both histories/flushability and Windows ACLs; both new files must be empty. These are synthetic local copies, **not independently recoverable storage**. No production admission fallback, initializer bypass or endpoint was introduced.

The self-review follow-up keeps compatibility pytest's own temporary journals under `<exact run scratch>/checks`; guard-only tests override the unnecessary shared autouse journal fixture and initialize no application journals. The original shared fixture is unchanged. API/frontend exact children terminate and are waited for before unchanged guarded D0 teardown; only afterward does validated recursive cleanup remove the exact owned scratch, including test journals.

## Compatibility corrections and evidence

`test_dep_uses_ip_when_anonymous` explicitly parameterizes ASGI peer `192.0.2.23:123` and `client=None`; real dependency requests assert200 then429 and the corresponding exact `ip:192.0.2.23`/`ip:unknown` Redis bucket. Production limiter behavior is unchanged. A standalone process-local fakeredis invocation of the original test reproduced its assertion failure and observed the actual HTTPX default bucket `ip:127.0.0.1`.

Alembic adds only `[alembic] path_separator = os`, preserving `prepend_sys_path = src`. A targeted config test verifies the result is exactly `["src"]` with no legacy path-separator warning. Actual disposable head migration succeeds with `PYTHONWARNINGS=error::DeprecationWarning`; the shared migration helper and exact baseline schema0009 child remain unchanged.

Initial test-first command: **8 passed, 2 failed, 1 setup error**. New scratch guard was absent; Alembic emitted the expected legacy warning. The security case correctly refused missing D0 identity rather than connecting/skipping. It was rerun later inside the verified D0 project. Separate original-IP reproduction used only fakeredis and no service connection.

Standalone guard/config checks after implementation: **11 passed in6.27s**. That earlier command inherited D5's existing autouse unit-journal fixture; self-review removed that unnecessary initialization for guard-only tests. It also found default pytest retention of empty synthetic unit journals: exact task-owned `pytest-2984` was checked for expected children, empty histories, no links and containment, then removed; earlier inspected `pytest-2982` was already absent before cleanup. No wildcard/global temp cleanup was used.

## Actual run commands and results

From the selected root:

```powershell
$env:HYPERION_E2E_PYTHON='X:/Projects/Hyperion/backend/.venv/Scripts/python.exe'
$env:HYPERION_TEST_BASH='C:/Program Files/Git/bin/bash.exe'
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/browser-runtime-preflight-20261016'
$env:PYTHONDONTWRITEBYTECODE='1'
# Deliberately unrelated inherited settings; the runner must discard them:
$env:ERASURE_JOURNAL_PATH='C:/operator-do-not-use/intents.jsonl'
$env:ERASURE_JOURNAL_COPY_PATH='C:/operator-do-not-use/copy.jsonl'
$env:HYPERION_E2E_SCRATCH_ROOT='C:/operator-do-not-use'
& 'C:/Program Files/Git/bin/bash.exe' scripts/e2e.sh
```

The runner executes targeted `pytest -q -p pytest_asyncio.plugin -p no:cacheprovider tests/test_e2e_isolation.py tests/security/test_ratelimit.py` with plugin autoload disabled; final runner also supplies `--basetemp <owned scratch>/checks`.

| Attempt | Actual result |
| --- | --- |
| `2ca738e86281`, scratch `hyperion-e2e-2ca738e86281-vpay8my8` | Head migration/journal qualification passed; **21 targeted tests passed in16.23s**; frontend build passed; **3 auth browser tests passed in3.9s**; runner exit0 and owned app/D0/journal cleanup completed. |
| `ae6465b62cee`, scratch `hyperion-e2e-ae6465b62cee-myval9he` | Final hygiene follow-up: head migration/journal qualification passed; **21 targeted tests passed in14.53s**; frontend build passed; **3 unchanged auth browser tests passed in3.6s**; runner exit0 and owned app/D0/journal cleanup completed. |

The three auth tests are unchanged: initial anonymous login requires/clicks actual Connect Steam; ordinary missing-CSRF logout rejects403 and real logout revokes the session; stale-A assertions cannot act on shared B cookie and A's draft disappears with unchanged B SQL preferences; original A logout headers are held after server revocation, B logs in in the same cookie jar, and unchanged A headers are released/awaited with `response.finished()`. Accepted D5 preserves B `/me` and strict preferences200. No header stripping, frontend auth mock, real provider traffic, traces/video/screenshots/storage-state dump or fake future endpoint was used. Historical old-base2pass/1fail remains truthful prior evidence.

## Runtime, statics, cleanup and limits

Offline frozen frontend installation reused461 packages/downloaded0 and changed neither package nor lock. Existing matched Playwright1.64.1/Chromium1248 cache was reused; no browser install or blank-page repeat. Shared Python executable remained `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`; explicit selected backend/src/backend module-origin checks passed for app, runner, factory and privacy journal. The existing public D5 tzdata overlay was copied read-only into this task's ignored `.cache/q1-runtime`:638 files byte/hash-compared, copy manifest SHA256 `4e43ea78e7aa932076a66f5f8ec80714b639b7f2a05496bce055d0c5e9915be0`. Metadata2026.5 and actual import from this task overlay were proven; no original environment install/sync/mutation occurred. This is no new DST qualification.

Scoped Ruff check and format on all four touched Python files passed; explicit Git Bash shell syntax and working/staged whitespace passed. Explicit harness tsc with strict ES2022/bundler flags, harness ESLint and Prettier passed; the actual frontend production build also passed application lint/types/page generation. Initial build retained the stale Browserslist-data warning; no dependency update or warning filter was used. One author self-review covered setup ordering, ownership/paths, inherited config, exact cleanup, unchanged auth regression bodies and both compatibility seams. Independent scoped review remains required.

After each complete run, independent checks found no exact D0 containers/networks/volumes/env, no exact journal scratch, no13000/18000 listeners or selected app/runner markers; unrelated operator placeholder absent. Final checks covered both exact run IDs and the final scratch, which included all compatibility fixture journals. Original `hyperion-postgres` `2f716a7d059f` and `hyperion-redis` `2d8d1f0c902c` remained healthy/untouched. Public runtime overlay, frontend dependencies/build artifacts and the pre-existing browser cache remain intentionally available. Selected checkout was clean after final code commit.

Hash-verified Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`: actual redacted staged initial-code scan **9657bytes, zero findings, exit0**; actual commit hook repeated successfully using process-only PATH. The follow-up's actual staged hook also passed, **249bytes, zero findings**. Final exact committed delta scan follows the report commit and is resolved in final handoff/C staging.

Full decision/privacy/feedback/quota/restore journeys, physical independent recovery, actual Steam authentication and final integrated backend/frontend/CI gates remain for later activated-head Q1 and their owners. No full-suite or release acceptance claim.
