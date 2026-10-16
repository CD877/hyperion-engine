# Guarded local and CI verification

Run `bash scripts/e2e.sh` from the selected checkout. Windows must explicitly use
`C:/Program Files/Git/bin/bash.exe`; `HYPERION_E2E_PYTHON` may select an approved
isolated locked interpreter. The runner proves its imported `hyperion` is this
checkout's `backend/src`, not the interpreter's editable installation. Install the
frontend frozen pnpm lock and its matching Chromium before the run. No provider
credentials or application dotenv files are accepted.

`backend/tests/e2e_runner.py --backend-only` runs the complete backend suite through
the same D0 provision/migration/journal ownership seam, without application children.
CI checks out full history and proves the original `94e5559f1c0a45e275d0f92435c24511aa4da71a`
object exists for the schema-0009 compatibility subprocess. Missing Docker, baseline
history, services or assertions fail the job; none become skips.

D0 generates its cryptographic 12-hex run identity and persists its generated state
before reporting the exact run and state path to stderr, before Compose. Successful
stdout remains exactly one generated state path. Its original SQL identity,
project/run/sentinel labels, loopback dynamic ports and no-unexpected-volume checks
remain authoritative. The runner verifies SQL and Redis before creating its own
run-qualified temporary scratch and initializing the two empty synthetic journals.
Inherited journal paths are stripped. Apps bind only `127.0.0.1:18000` and `:13000`.
The exact owned API/frontend processes stop and are waited before guarded D0 teardown,
then validated run scratch deletion. There is no global prune, operator-path cleanup,
host TCP setting change or installation into the original development environment.

The factory lives outside packaged `src`. Actual OpenID validation, Redis sessions,
CSRF, account generations, first-login enqueue, worker claim/stage transactions,
profile publication, canonical runs, event persistence and privacy routes execute.
Only upstream OpenID verification and deterministic ingestion provider data are
synthetic. The provider returns 121 synthetic library apps, truthful absent achievement
observations, deterministic public tags and explicit blocked/empty variants. Real
`run_claimed_job` executes in an API-owned worker task; no fake completed profile or
run replaces production behavior. This does not measure provider network budgets or
certify a separately deployed worker process.

Per-run token-protected test controls reset only repeatedly verified disposable
datastores, hold original response headers, pause/release worker stages, advance a
test-process clock, and inject bounded failure seams. No test controls enter the
production application or installed image. Test tokens stay in request-only headers;
cookies remain in browser memory, including the deletion regression's stale replay.

The browser matrix retains all three auth regressions and adds actual ingestion,
saved/history/free/paid decisions, exact retry identities, intent/report separation,
ownership and generation fences, export/delete, sparse input, context truthfulness,
state revisions, dismissal expiry, keyboard/narrow/reduced-motion and hostile-title
checks. Run a bounded case with normal Playwright arguments after the wrapper, e.g.
`bash scripts/e2e.sh onboarding-decision.spec.ts --grep '121-app'`.

Run frontend units/lint/types/build separately. Harness types are checked explicitly
with `pnpm exec tsc --project tsconfig.e2e.json`; production tsconfig excludes tests.
CI pins coordinator-verified Node 22.23.3, Python 3.12.15, uv 0.11.7 and
pnpm 9.15.9 with frozen dependency locks and independent guarded backend/browser
jobs. Observed local tool patches and secure dependency acceptance are recorded
separately in the Q1 report. The accepted host runner owns API/frontend and its
worker task; no unused app Compose overlay or duplicate datastore definition is
introduced. Container/worker deployment qualification belongs to Q2.

Automatic traces, video and screenshots are disabled. Explicit screenshots contain
only synthetic lead/profile/privacy UI in ignored `frontend/artifacts/e2e`. The custom
summary reporter serializes only status/counts/duration and synthetic-provider flags;
it omits errors, test titles, URLs, headers, cookies and attachments. CI failure uploads
only these PNGs and `summary.json` with three-day retention. Raw browser results and
redacted local app logs are ephemeral and are removed by runner cleanup.

These fixtures prove the local application contract. Real Steam login (Q3), real
private-package/independent-journal restore (Q2) and final acceptance remain separate.
