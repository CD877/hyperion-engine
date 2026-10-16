# Q1 guarded auth browser prefix — 16 October 2026

Bounded test/tooling checkpoint. **Final browser result: 2 passed, 1 failed (4.0s), exit 1.** The failure reproduces a production logout-cookie race and remains a release blocker; the coordinator assigned its fix to D5. This is not Q1, M1, M2, live Steam, or full-journey acceptance.

- Checkout: `X:/Projects/Hyperion-worktrees/browser-harness`; branch `codex/hyperion-browser-harness`.
- Exact selected base: `550a5cf6bf411b0d4656d94d3091762bb7ba96c5`.
- Code head: `1056b728a0936e1a2d590e9ec1eab19a3c2dd463`.
- Report head: `ec4812a7ecdebf6e927a63956f578bfd15fd92af` (report-only commit; this C staging copy resolves its SHA after commit).
- Preserved and completed the eight existing tooling/test files. No reset, production/auth edit, shared-fixture edit, CI change, dependency upgrade, or original-environment mutation.

## Implemented boundary

`scripts/e2e.sh` runs the test-only Python runner outside installed `src`/production images. It checks port collisions and dotenv files, constructs a clean environment, invokes the existing D0 provisioning/teardown seam, validates generated state without sourcing/eval, and migrates only the verified disposable database. API and frontend are separate exact-owned processes at loopback ports 18000/13000. Their processes stop and are waited for before guarded datastore teardown.

The factory consumes the existing strict PostgreSQL guard plus connected database identity. Redis must match the same D0 project/run/disposable labels and exclusive loopback port. The test factory imports the actual app and leaves real callback checks, nonce consumption, SQL ownership, Redis sessions, cookies, CORS, CSRF and account assertions intact. Only outbound provider signature verification is mocked; unmatched provider requests fail. The local provider offers two synthetic accounts. No worker, live Steam/provider traffic, real credentials, model request or private dataset was used. First-login sync is enqueued by the real route but ingestion is not claimed as tested.

Factory control/evidence routes require a random per-run token; it is sent only on test control/evidence requests. Browser traffic is allowed only to the two loopback origins. Traces, video, screenshots and storage-state exports are disabled; browser error contexts and local logs live in a per-run temporary directory removed after app shutdown. Factory evidence returns only synthetic preference values and session counts, never session IDs/cookies.

`pnpm test:e2e` is now wired. Playwright stays at the preserved exact 1.64.1 installation and preflight Chromium revision1248. Semantic YAML comparison against the base confirms exactly three package records added (`@playwright/test`, `playwright`, `playwright-core`); no existing package record changed or disappeared. The Next snapshot/importer gains its optional Playwright peer. The large lock diff also includes preserved formatter-only changes.

## Actual browser attempts

| D0 run | Result |
| --- | --- |
| `9920ea6d3e1a` | Setup failed before apps/browser: clean environment omitted Windows program-directory variables, preventing Docker Compose discovery. Exact failed state subsequently removed by guarded D0 teardown. |
| `eb2bb1651896` | Initial integrated run: **1 passed, 2 failed**. Ordinary logout passed; delayed logout returned401; stale-A case timed out before B login on an exact implicit-label selector. |
| `71dbb3ff4932` | Focused stale-A rerun after selector correction: **1 passed (1.9s)**, exit0. |
| `f0cf49c25dd2` | Final fixture/assertions: **2 passed, 1 failed (4.0s)**, exit1. Only delayed logout regression fails. |

Final passing assertions:

- Actual frontend Connect Steam → local provider → real callback/session → connected UI. Missing CSRF rejects ordinary logout403 while identity remains valid. UI logout succeeds; `/me` becomes401 and Connect Steam returns.
- Two pages share one cookie jar. After B login, A's old incarnation cannot read preferences, obtain CSRF, mutate with either an invalid A token or valid B token, or logout B: five409 `account_context_changed` responses. Missing/malformed assertions return two400 `account_context_required` responses. B remains connected. Focus revalidation removes A's unsaved preference draft; SQL evidence confirms B revision0/empty facet weights.

The initial selector failure was test plumbing: the real implicit label includes option text. The final test uses the actual combobox accessible name. No product behavior was changed to satisfy it.

## Reproduced product defect

Final test `two pages sharing cookies preserve B after delayed A logout headers` (`frontend/tests/e2e/account-auth.spec.ts:66`):

1. Login A. Arm a token-controlled test-only ASGI barrier on `/auth/logout` and click actual Sign out. Hold `http.response.start` after real A session revocation, before any response headers reach Chromium.
2. Login B in the second page. Establish B's new incarnation, revalidate page A to B, and verify both `/me` and B's strict `/preferences` request succeed200.
3. Release A's **unchanged** response headers. Await original logout204 and `response.finished()` so Chromium processes actual Set-Cookie.
4. Both pages' `/me` and B's strict `/preferences` return **401**, expected200. Run-token evidence confirms A's session removed and B's Redis session still present. The combined status assertion fails at line128.

The base production logout response deletes fixed-name `hyperion_session`, so its late headers clear the newer ambient B cookie. No header stripping, frontend response mock, auth bypass or product fix was used. D5 received the exact reproduction and owns the narrow server fix. Rerun this unchanged regression against the reviewed D5 integration later.

## Commands and checks

Runtime invocation from the selected root (Git Bash chosen explicitly):

```powershell
$env:HYPERION_E2E_PYTHON='X:/Projects/Hyperion/backend/.venv/Scripts/python.exe'
$env:HYPERION_TEST_BASH='C:/Program Files/Git/bin/bash.exe'
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/browser-runtime-preflight-20261016'
$env:PYTHONDONTWRITEBYTECODE='1'
& 'C:/Program Files/Git/bin/bash.exe' scripts/e2e.sh
# Focused attempt added: --grep 'A assertion'
```

The shared existing Python executable was used without install/sync. Explicit selected `backend/src;backend` PYTHONPATH and import-spec checks proved selected `hyperion`, `tests.e2e_runner` and `tests.e2e_provider_app` origins. All95 installed registry packages exactly matched selected `uv.lock` versions; no mismatch. Absent lock records include Linux/CUDA packages, uvloop and **tzdata**. This prefix performs no timezone conversion and does not claim full lock/platform or DST validation. The original and selected lock hashes differ; no claim of identical environments is made.

| Check | Actual result |
| --- | --- |
| Shared Python `-B -m pytest -q -p pytest_asyncio.plugin -p no:cacheprovider -c backend/pyproject.toml backend/tests/test_e2e_isolation.py`, clean synthetic env/PYTHONPATH and plugin autoload disabled | **8 passed in0.11s**. New verifier and Redis-identity tests each observed RED before implementation, then GREEN. |
| Shared Python `-m ruff check` on the three owned Python files | Exit0, all checks passed. |
| Shared Python `-m ruff format --check` on the three owned Python files | Exit0, all3 formatted. |
| `pnpm exec tsc --noEmit --incremental false --target ES2022 --lib 'dom,esnext' --module esnext --moduleResolution bundler --skipLibCheck --strict playwright.config.ts tests/e2e/account-auth.spec.ts` | Exit0; explicitly covers harness files excluded by application tsconfig. Initial unquoted PowerShell comma option was rejected before compilation; quoted rerun passed. |
| `pnpm exec eslint playwright.config.ts tests/e2e/account-auth.spec.ts` | Exit0. |
| Prettier on package.json, pnpm-lock.yaml, config and spec | All formatted; no remaining formatter changes. |
| Explicit Git Bash `-n scripts/e2e.sh`; `git diff --check`/staged check | Exit0. |
| Runner's `pnpm build` | Passed on all three app attempts, including application lint/type validation. Initial build printed stale Browserslist-data warning; no dependency update undertaken. Successful Alembic output is captured by the shared helper, so no warning-free migration claim. |
| Separate author self-review | Checked factory boundaries, provider exact matching, token routes, real-header wait, source/lock identity, state parser and app-before-D0 cleanup. Tightened Redis labels/binding and verified resulting factory in final browser attempt. No independent-review claim. |

Two edit attempts used a root-relative path while already in frontend and stopped with FileNotFoundError before edits; each was corrected to the actual frontend-relative path. No product file was affected.

## Secret scan and cleanup

Rechecked Gitleaks8.30.1 binary SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Executed redacted `protect --staged` on the exact eight files: exit0, **0 findings**, 153412bytes. Executed redacted `detect --source=. --log-opts=550a5cf6bf411b0d4656d94d3091762bb7ba96c5..1056b728a0936e1a2d590e9ec1eab19a3c2dd463`: exit0, **1 commit, 0 findings**. After report commit, final scan `--log-opts=550a5cf6bf411b0d4656d94d3091762bb7ba96c5..HEAD` with HEAD pinned to the report head above: exit0, **2 commits, 0 findings**, 163709bytes. Reports/logs remain in the existing protected task-temp scan directory (`q1-auth-prefix-staged`, `q1-auth-prefix-1056b728`, `q1-auth-prefix-final`). The code commit's hook warned Gitleaks was absent from PATH; these explicit verified scans actually ran and are the scan evidence. The report commit's actual staged hook scan also passed after process-only PATH configuration. Final Prettier `--check` passed all four owned frontend files.

Independent cleanup checks after final run: no containers, networks, volumes or generated env files for any of the four exact run IDs; no listener on13000/18000; no selected-checkout/runner/factory process markers; known initial/final temporary log directories absent. Original `hyperion-postgres` `2f716a7d059f` and `hyperion-redis` `2d8d1f0c902c` remain healthy and untouched. Existing task browser cache and ignored selected frontend build artifacts remain available.

Remaining gates: accepted D5 race fix and rerun; actual human Steam login; missing future decision/export/erase endpoints; ingestion, complete browser journey/CI, full backend/frontend suites, timezone/DST, erasure/restore and final account/journey release gates. No future production feature is represented by a fake test endpoint.


## P2 UI-entry review correction — 16 October 2026

Independent scoped review (`q1-auth-prefix-task-review.md`) identified one P2: the shared helper's negative checking-text assertion contained U+FFFD while AccountShell renders U+2026. Its `isVisible()` branch could therefore take direct login navigation before anonymous bootstrap settled. The historical initial-entry claim above was not guaranteed by that helper; callback/session/CSRF evidence remains as originally reported.

- Fix start/report head: `ec4812a7ecdebf6e927a63956f578bfd15fd92af`; underlying product base remains `550a5cf6bf411b0d4656d94d3091762bb7ba96c5`.
- Fix code head: `37d94320009510717c42c53e18ee50d53a4979a5`.
- Fix report head: `0450e3db1d5fcc5a919683a9c4ef68834dfab4a4` (this C staging copy resolves the report-only commit SHA after commit).
- Scope: only `frontend/tests/e2e/account-auth.spec.ts` and this additive report. No production, provider factory, guard, package/lock, cookie, shared fixture or other report edit.

`loginFromAnonymousUi` now waits for the actual visible Connect Steam link, checks its real href and clicks it; there is no negative checking-text wait, visibility branch or direct-navigation fallback. `switchAccountThroughLoginRoute` is a separately named intentional account-switch operation, explicitly called for B in the two sharing-cookie cases, including while A's revoked session cookie awaits delayed logout headers. Both paths finish through the same actual synthetic provider/callback checks. A source comparison asserted that the entire delayed-logout test body is unchanged except these explicit helper caller names; its shared context, ASGI response/header hold/release and post-response assertions remain intact.

Fresh focused run from the selected root used the same prior explicit Python/Git Bash/browser-cache settings and:

```powershell
& 'C:/Program Files/Git/bin/bash.exe' scripts/e2e.sh --grep 'ordinary logout|A assertion'
```

**Actual result: 2 passed in2.3s, exit0**, D0 run `53b17e3c10ee`. This freshly establishes anonymous login through the required visible UI link, actual provider/callback/session, missing-CSRF logout rejection and ordinary UI logout. The second test also verifies explicit B account switching, stale-A409/missing-or-malformed400 responses, B retention, A draft invalidation and unchanged B SQL preferences. The runner's production frontend build passed. No full matrix/suite, browser install or live provider/credential/private-data operation was performed. The known delayed-cookie regression was not rerun; its prior old-base2pass/1fail evidence is unchanged and D5 owns its fix.

Fresh selected module proof resolved `hyperion`, `tests`, `tests.e2e_runner` and `tests.e2e_provider_app` beneath this backend using the shared existing Python executable, without install/sync. Scoped explicit harness `tsc` (same command above), ESLint, touched-file Prettier write/check and working/staged whitespace checks passed. Guard code is unchanged and guard tests were not repeated in this narrow correction. Author self-review checked the no-fallback anonymous path, explicit switch callers and unchanged delayed-response regression; independent closure remains with the same reviewer.

Rechecked Gitleaks8.30.1 binary hash matches the earlier exact SHA256. Explicit redacted staged scan of the single-file fix: exit0, zero findings, 868bytes; both commits' actual staged hooks also ran and passed with process-only PATH. Final redacted committed-delta scan `--log-opts=ec4812a7ecdebf6e927a63956f578bfd15fd92af..HEAD`, with HEAD pinned to `0450e3db1d5fcc5a919683a9c4ef68834dfab4a4`: exit0, **2 commits scanned, zero findings**, 4730bytes. Protected reports/logs use `q1-auth-ui-entry-staged` and `q1-auth-ui-entry-final` in the existing scan directory.

Cleanup: the runner stopped/waited its exact owned app processes before guarded D0 teardown. Independent checks found no containers/networks/volumes/generated state for `53b17e3c10ee`, no13000/18000 listener and no selected runner/factory/checkout process marker. Selected worktree was clean after the fix commit. No Q1/M1/M2 or D5 race acceptance is claimed.
