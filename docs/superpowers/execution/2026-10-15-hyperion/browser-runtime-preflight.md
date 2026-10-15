# Browser runtime preflight

Observed 2026-10-15 23:40–23:45 UTC (2026-10-16 local). Prerequisite verification only; this is **not Q1/browser-journey acceptance**.

## Checkout and scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/browser-harness`.
- Branch: `codex/hyperion-browser-harness`; HEAD: `550a5cf6bf411b0d4656d94d3091762bb7ba96c5`, confirmed before/after.
- Preserved existing modified package/lock and untracked provider, runner, guard tests, Playwright config/spec, wrapper. No reset, commit, dependency/package-version change, application/service startup, account scenario execution, or real provider access.
- Coordinator subsequently cleared only three mechanical corrections: case-insensitive guard-test expectation, and repository formatting of the flagged lockfile/spec. Actual guard/provider and package.json hashes are unchanged.

## Matched browser installation and smoke

Installed `@playwright/test`, `playwright`, `playwright-core` metadata all resolve through this checkout's pnpm dependencies at **1.64.1**. Its `browsers.json` specifies Chromium/headless-shell **1248**, browser **156.0.8078.4**, FFmpeg **1013**, Winldd **1007**. No global package was installed or updated.

From the selected `frontend`, the exact installation commands were:

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = 'C:\Users\owner\OneDrive\Documents\ChatGPT\Hyperion\.cache\browser-runtime-preflight-20261016'
node '.\node_modules\@playwright\test\cli.js' --version
node '.\node_modules\@playwright\test\cli.js' install chromium
```

Both commands exited 0; CLI reported `Version 1.64.1`. Official Playwright CDN downloads populated only this task-owned cache with `chromium-1248`, `chromium_headless_shell-1248`, `ffmpeg-1013`, `winldd-1007` and CLI metadata. Download traffic was limited to those package-matched browser dependencies.

Smoke used the same cache environment and `$env:DEBUG = 'pw:browser'`, piping the following JavaScript to `node -` from the selected `frontend`:

```javascript
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('@playwright/test');
const expected = path.join(process.env.PLAYWRIGHT_BROWSERS_PATH,
  'chromium_headless_shell-1248', 'chrome-headless-shell-win64',
  'chrome-headless-shell.exe');
assert(fs.existsSync(expected));
console.log('EXPECTED_HEADLESS_BINARY', expected);
console.log('DEFAULT_CHROMIUM_BINARY', chromium.executablePath());
(async () => {
  let browser;
  try {
    browser = await chromium.launch({ headless: true, args: [
      '--disable-background-networking', '--disable-component-update',
      '--disable-sync', '--no-first-run', '--no-default-browser-check'
    ] });
    console.log('BROWSER_VERSION', browser.version());
    assert.equal(browser.version(), '156.0.8078.4');
    const context = await browser.newContext({ offline: true, serviceWorkers: 'block' });
    const requests = [];
    await context.route('**/*', route => {
      requests.push(route.request().url()); return route.abort();
    });
    const page = await context.newPage();
    assert.equal(page.url(), 'about:blank');
    await page.setContent('<!doctype html><title>Hyperion runtime preflight</title><h1 id="result">Local blank-page smoke passed</h1>');
    assert.equal(await page.title(), 'Hyperion runtime preflight');
    assert.equal(await page.locator('#result').textContent(), 'Local blank-page smoke passed');
    assert.equal(page.url(), 'about:blank');
    assert.deepEqual(requests, []);
    console.log('SMOKE_PASS about:blank; setContent; title/text; requests=0; offline=true');
    await context.close();
  } finally {
    if (browser) {
      await browser.close(); assert.equal(browser.isConnected(), false);
      console.log('OWN_BROWSER_CLOSED');
    }
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
```

Exit 0. Debug trace confirmed that exact shell executable, owned PID **64408**, browser version **156.0.8078.4**, zero page requests, graceful exit 0, and completed profile cleanup. The temporary profile `C:/Users/owner/AppData/Local/Temp/playwright_chromiumdev_profile-PWFWQw` was subsequently absent, and exact PID lookup returned no process. No generic process kill occurred.

Binary SHA256:

- Shell `chromium_headless_shell-1248/chrome-headless-shell-win64/chrome-headless-shell.exe`: `F77D8E27C8DB1E4AC0399459A00E0C97BB9417ADC393474CABAFFEBE2314ECB0`.
- Full Chromium `chromium-1248/chrome-win64/chrome.exe`: `7F08161BBEB2853FFE1780A9DED4985087F52EFB9725D7D8207AABDD42F7CFB9` (installed/path checked, not launched).

Earlier probes stopped before browser launch: direct pnpm transitive dependency resolution, an obsolete internal registry module path, then an incorrect assumed shell subdirectory. Resolving dependencies relative to their installed parent and inspecting actual cache filenames corrected the probes without package/source changes.

## Guard-unit and frontend checks

Read-only review established that the selected guard tests request no database fixture and do not enter application lifespan. The runner is imported only for `check_ports`; its `main` is not called. From C staging (no dotenv read), both guard runs used:

```powershell
$env:PYTHONPATH = 'X:\Projects\Hyperion-worktrees\browser-harness\backend\src;X:\Projects\Hyperion-worktrees\browser-harness\backend'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
# Pipe the Python below to:
& 'X:\Projects\Hyperion\backend\.venv\Scripts\python.exe' -B -
```

```python
import importlib.util
import os
from pathlib import Path
import sys
for name in tuple(os.environ):
    if name.startswith(('HYPERION_TEST_', 'TEST_')):
        del os.environ[name]
os.environ.update(
    SESSION_SECRET='synthetic-browser-preflight-session',
    NONCE_SECRET='synthetic-browser-preflight-nonce',
    CSRF_SECRET='synthetic-browser-preflight-csrf',
    DATABASE_URL='postgresql+asyncpg://unavailable:synthetic@127.0.0.1:1/unavailable',
    REDIS_URL='redis://127.0.0.1:1/0', STEAM_API_KEY='', ANTHROPIC_API_KEY='',
    IGDB_CLIENT_ID='', IGDB_CLIENT_SECRET='')
selected = Path(r'X:\Projects\Hyperion-worktrees\browser-harness\backend').resolve()
for name in ('hyperion', 'hyperion.main', 'tests', 'tests.e2e_provider_app', 'tests.e2e_runner'):
    spec = importlib.util.find_spec(name)
    path = Path(spec.origin).resolve()
    assert path.is_relative_to(selected), (name, path)
    print(f'MODULE {name} {path}')
print('PYTHON', sys.executable)
def deny_services(event, args):
    if event in ('socket.connect', 'subprocess.Popen'):
        raise RuntimeError(f'Preflight forbids service/network operation: {event}')
sys.addaudithook(deny_services)
import pytest
raise SystemExit(pytest.main([
    '-q', '-p', 'pytest_asyncio.plugin', '-p', 'no:cacheprovider',
    '-c', str(selected / 'pyproject.toml'), str(selected / 'tests/test_e2e_isolation.py')]))
```

Printed module origins all belong to selected `backend/src` or `backend/tests`; executable is shared locked `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`. No install/sync occurred. The socket collision test uses only a temporary loopback listener that closes via its context manager; service/network connects and subprocess launches are denied by the audit hook.

Initial result: **1 failed, 5 passed**. Empty `TEST_DATABASE_URL` was safely rejected with `Explicit valid TEST_DATABASE_URL required`; test regex `[Tt]est|[Dd]isposable|isolated` did not match uppercase `TEST`. Authorized edit changed only the expectation to `(?i)test|disposable|isolated`. Rerun: **6 passed in 0.10s**, exit 0.

From selected `frontend`:

```powershell
pnpm exec tsc --noEmit --incremental false
pnpm exec prettier --check package.json pnpm-lock.yaml playwright.config.ts tests/e2e/account-auth.spec.ts
# Initial formatter flagged only these two files; authorized mechanical correction:
pnpm exec prettier --write pnpm-lock.yaml tests/e2e/account-auth.spec.ts
pnpm exec prettier --check package.json pnpm-lock.yaml playwright.config.ts tests/e2e/account-auth.spec.ts
```

Typecheck exit **0**, with incremental output disabled. Initial formatter exit **1**; final formatter exit **0**, all four files matched. Existing tsconfig scope covers application/Vitest files; it excludes Playwright config/account spec. No account spec was executed. Formatter-only changes did not justify another typecheck.

Unchanged SHA256 before/after mechanical edits: `frontend/package.json` = `2FA8F35976CE5E3328781C8993C6833A24A12933B58553BBF1B0B3C725E7B7AB`; actual `backend/tests/db_guard.py` = `05FCB4007A0BBE33F290324EFCFEE932DFC2D2D818659AF230EEA11E6B0FCDA2`; provider factory = `E3724F7A64545E86E2C8DCFF0ED364506F4AB30EB16108ECBEB84B635AFFF871`.

## Remaining resources and limits

Task-owned browser cache above remains deliberately available for future authorized runs; set `PLAYWRIGHT_BROWSERS_PATH` to it. No task-owned browser process or temporary profile remains. No new helper files, services, datastore state, screenshots, account data, or test-result directories were created. This report is in C staging; three mechanical harness corrections remain uncommitted in the selected X checkout, alongside its preserved prior partial work. Account journeys, races, provider barriers, deployment, and broader Q1 acceptance remain unverified.
