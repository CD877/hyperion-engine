# U1 account shell and Steam sync onboarding — implementation handoff

Date: 2026-10-15. Status: implementation complete, ready for fresh independent review; no integrated Steam/browser acceptance claimed.

## Exact checkout and revision

- Selected checkout: `X:\Projects\Hyperion-worktrees\account-sync-ui`.
- Branch: `codex/hyperion-account-sync-ui`.
- Reviewed dispatch base, verified before edits with clean Git status: `e8ab68bb1d7784e04eb1b27e5be1e14951dc095c`.
- Implementation head: `dc446f4ce0b239b121a04170c11c6c950e55f5ab`.
- This report is a subsequent documentation-only commit. Its final branch HEAD is supplied in the dispatcher handoff; the implementation SHA above is the exact reviewed code target, avoiding a self-referential report SHA.
- Original source checkout, private baseline/evaluation artifacts, user files and environments were not modified. No backend, schema, producer fixture, dependency manifest or lockfile changes.

## Delivered behavior

`AccountShell` wraps the application, discovers `/me` without an account assertion, offers Steam connection/reconnection and sign-out, and links the canonical decision/profile pages. It hides and makes descendants inert during focus/pageshow/visible-tab identity revalidation, keys descendants by account incarnation plus monotonic local epoch, and discards older bootstrap responses. Changed decimal Steam-ID strings and same-ID/new-incarnation responses clear old drafts/results. Session expiry and logout clear scoped CSRF/cache state. A rejected logout remains actionable; a pending old-account logout cannot disable the next account's sign-out.

Home now introduces choosing from Steam history and preferences and mounts `SyncPanel`. The panel observes the automatically enqueued sync without posting on mount, exposes deliberate sync/retry actions, per-stage status and separately stale library/achievement evidence, last-success timestamps, safe privacy uncertainty and the Steam privacy-settings link. Zero/unknown counters do not become percentages or owned-game counts. A new published successful profile triggers `onReady` even when achievement enrichment remains running. Existing successful timestamps/profile availability remain visible after a later failure. Blocked/empty first imports expose `Continue with preferences` at `/dna#preferences`; no fabricated profile or automatic purchase/exploration fallback is introduced.

Active visible work polls at two seconds initially and five seconds after one minute. Hidden tabs abort/pause; terminal states and unmount stop polling. Each fetch owns its controller, preventing a late aborted response from overwriting newer status. Timestamps display explicit UTC/GMT until U2 provides confirmed timezone preferences. Actionable network/logout errors receive keyboard focus; asynchronous account/sync copy uses live status regions.

## Frozen transport and consumer seams

- `jsonRequest<T>(path, init, scope)` and `accountRequest(path, init, scope)` require a captured `AccountRequestScope = {accountIncarnation, epoch}` as the third argument. This deliberately follows binding A10 over the earlier optional-scope brief example. Capture it from the originating view/draft before asynchronous work; do not obtain the newest scope in a delayed callback.
- `getMe(signal?)` is deliberately unscoped. `logout(scope)`, `fetchSyncStatus(scope, signal?)` and `startSync(scope, requestId)` take captured scope explicitly. `steamLoginUrl()` has no arbitrary return URL.
- Transport-owned `X-Account-Incarnation` overrides caller headers through `new Headers`. Reads, mutations and CSRF acquisition assert the originating scope before send, after token acquisition, before retry and before response consumption. Tokens and in-flight acquisition are scoped by incarnation and epoch. Delayed A errors/tokens/responses cannot clear or populate B state.
- Only an actual structured `403/csrf_failed` permits one retry. Method/path/replayable JSON body/operation ID/account assertion remain fixed. Generic403,401 and account-context409 do not replay. Context mismatch discards old intent and reboots identity; the user must act again. Arbitrary stream bodies are not retried.
- `jsonRequest` clears the client session after successful logout or `DELETE /me`; authenticated401 clears it; context mismatch requests fresh bootstrap. U2 can use `accountRequest` for blob/export transport, but must assert its captured scope again after any additional asynchronous body processing before using results.
- Existing API exports remain available through the consolidated transport. The legacy adapters retain their old signatures and capture the then-current scope at invocation. They are compatibility seams, not permission for new helpers to capture global identity. U2/U3/U4 must migrate their owning views/drafts to explicit captured scopes; no claim is made about historic headerless bundles.
- Browser Steam-ID DTO fields are strings. One existing decision-report test fixture changed `steam_id: 1` to `"1"` and its touched formatting was normalized; recommendation cards/editor behavior remains outside U1.
- `SyncStatus` uses the actual expanded `VersionsOut` and integer StageOut counts. Synthetic fixture identity is exactly `76561198000000001`. Unknown/empty uses stage state and last success, never zero counts alone.
- Shared typed test adapter imports D-owned `docs/contracts/fixtures/private-api-v1.json`, validates required identity/sync/version fields and relevant enums, and clones identity, sync, preferences, game-state and run-envelope fixtures. It preserves the `.run.run` immutable content and `.run.quota`/`.run.freshness` siblings. It makes no independent profile/evidence wire schema; D1b's forthcoming `.profile.evidence` update remains D/R-owned.
- `SyncPanel` is reusable on the decision page with optional `onReady`. U3 owns mounting it there and the canonical run UI. U2 owns the actual preferences destination/editor, evidence profile and privacy controls; U1 supplies the route into that next-step surface.

## Verification executed in this checkout

Dependencies: `pnpm install --offline --frozen-lockfile` from `frontend` succeeded using all458 cached packages, zero downloads, no upgrades or lockfile changes.

Focused initial red command: `pnpm test -- src/components/account-shell.test.tsx src/components/sync-panel.test.tsx src/lib/api.test.ts`. The first run failed because the new modules/fixture adapter did not yet exist. Subsequent behavior-level RED→GREEN cases proved invalid fixture overrides, late hidden-tab poll overwrite, reused shell epoch after remount, and the pending A logout UI leak. Test harness issues (fixture import depth, multiple status query, reusable mocked Response body) were corrected without weakening assertions.

Final focused command: same command above — **40 passed across3 files**. Meaningful coverage includes adjacent huge string identities, same-ID/new lifetime, same-incarnation logout/reconnect epoch, stale callback invoked after B, delayed token/JSON/401, overwritten caller assertion, same-account CSRF retry identity and one-retry limit, refresh mismatch with zero second mutation, in-flight token sharing, generic403/401/409 no replay, out-of-order `/me`, old `/me` after logout, hidden-tab abort/resume/backoff, terminal/unmount stop, provider timeout/privacy/retry, previous success retention, first usable profile during achievement work, new profile version notifications and no0/0/guessed percent.

Final frontend checks after source fixes:

| Command | Result |
|---|---|
| `pnpm test` | **56 passed,5 files**, exit0 |
| `pnpm typecheck` | exit0 |
| `pnpm lint` | no ESLint warnings/errors, exit0 |
| `pnpm build` | optimized production build + type/lint +7 static pages, exit0 |
| `pnpm exec prettier --check` with all13 touched frontend files explicitly named | all matched files formatted, exit0 |
| `git diff --check` and `git diff --cached --check` | exit0 |

The build reports the existing6-month-old Browserslist data; `next lint` reports its existing Next16 deprecation notice. Neither prompted an unrelated dependency update.

## Secret scanning

Verified the preflight executable hash before reuse: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` at the temporary official Gitleaks8.30.1 path in `secret-scan-preflight.md`. PATH/config changes were process-local only. No global installation, added allowlist or baseline.

- Explicit `gitleaks protect --staged --redact=100 --no-banner --no-color --report-format=json --report-path=TEMP\hyperion-u1-staged-scan.json`: exit0, zero findings, approximately63KB scanned. The separate first commit hook warned Gitleaks was absent on that hook's inherited PATH; this is not substituted for the actual successful explicit scan.
- Committed-history scan: `gitleaks detect --source=. --log-opts=dc446f4ce0b239b121a04170c11c6c950e55f5ab --redact=100 --no-banner --no-color --report-format=json --report-path=C:\Users\owner\AppData\Local\Temp\hyperion-q3-gitleaks-20261015\u1-dc446f4.json`: **114 commits,2.94MB, exit0, zero findings**. Report remains outside Git in the existing protected temporary directory.
- A final scan including this documentation-only commit is supplied in the dispatcher handoff after the final SHA is frozen.

## Self-review, scope and remaining proof

One author self-review focused on account intent/cancellation, privacy semantics, first-value readiness, polling ownership and preserved exports. Reproduced race findings were fixed with focused RED→GREEN regressions, then the final full frontend suite/types/lint/build ran. No deferred author-review defect is intentionally left in owned U1 behavior. Fresh independent review is still required before integration.

No API authentication bypass, real Steam account login/import, provider call, live data mutation, migration or public release was performed. D1b worker acceptance and real isolated backend/browser journey proof follow its reviewed integration; Q1 owns the two-page real browser race. This is frontend source/unit/build evidence only. The overall private application still needs U2–U4 consumer migration and Q acceptance; existing legacy profile/recommendation pages are not claimed to consume the new canonical contracts yet.

## Independent-review Minor closure

Parent review `u1-task-review.md` passed U1 with one Minor display finding. On reviewed HEAD `f7971d14036dbb795b7cd6da2a171dfa0ff80c89`, replaced only the two U+FFFD status separators in `sync-panel.tsx` with intentional U+00B7 middle dots. An exact text comparison proves no other product change. Touched-file Prettier and whitespace checks pass. No new test or broad suite was run for this cosmetic correction; the existing40 focused/56 full test evidence remains applicable. Actual staged and frozen final-head secret scans are included in the scoped completion handoff. No API path, backend field or producer fixture changed.
