# U2 evidence profile, preferences and private data controls — final implementation handoff

16 October 2026. Status: privacy UI implementation complete and ready for fresh scoped review. Accepted profile/preferences work is preserved. This report closes the previously deferred D5-consumer implementation scope; actual backend/browser journey proof and private-release acceptance remain with Q1/Q3. It does not self-accept U2 or certify Q2 backup/storage recovery.

## Exact identity and preserved work

- Selected checkout: `X:\Projects\Hyperion-worktrees\privacy-controls-ui`.
- Branch: `codex/hyperion-privacy-controls-ui`.
- Exact accepted and clean starting base: `62f0205ce3f588a0115fd2c0215c0899c0adfae0` (reviewed D5 backend, U3 frontend and Q1 tooling).
- Privacy code commit: `e9bc6beb05fa7501c2902bed73ed1daeb6f720ec`.
- This report is committed separately after that implementation. The final handoff and C mirror attestation identify the report-inclusive SHA, avoiding a self-referential committed SHA.
- Verified branch/path absence before creating the authorized new worktree at the exact base. No reset, branch move, force operation, original checkout edit, user-file cleanup, private-artifact copy or external publication occurred.
- Accepted profile worktree remains `a6f24fccaa3faa4ea842260080745d69a2cddfe8`; original `X:\Projects\Hyperion` remains `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Git ancestry confirms the accepted profile commit is included in this privacy base.
- Read current U2 brief/seams and A1–A10 requirements, accepted profile report/review, accepted D5 report/review at853fe0d plus lifecycle runbook and actual routes/fixture, and accepted U3 report/review at8ce65b5. Used the existing isolated-worktree, TDD, systematic-debugging and verification workflows. No helper agents were dispatched.

## Milestones and delivered behavior

The accepted profile/preferences prefix and its review corrections remain unchanged: canonical evidence classifications/provenance/unknowns, explicit declarations versus observed-play support, empty-profile guidance, strict revision/full replacement semantics, draft retention/conflict review, unknown-facet protection, confirmed timezone and named-zone validation. Its detailed evidence remains in `u2-profile-report.md`.

`PrivacyControls` now mounts on the actual DNA page alongside that editor, even when profile/preferences loading is incomplete. It adds two real operations backed by D5:

- **Download my data** calls strict GET /me/export, includes the captured incarnation through U1 transport, uses credentials/no-store, checks JSON content type, and awaits the entire response Blob before creating a browser download. The fixed filename is `hyperion-owner-export.json`; it does not use Steam IDs, response-supplied names or public URLs. Stream failure, authorization failure, cancellation or a stale scope produces no download/success. There is no25MiB refusal: a26MiB synthetic JSON body is tested through the actual helper. The browser necessarily buffers the Blob; this is not a claim of constant browser memory or arbitrary-size disk streaming.
- **Delete my Hyperion data** opens an inline confirmation with keyboard focus on an unchecked acknowledgement. The final destructive button remains disabled until checked; Cancel discards the acknowledgement. Copy describes active Hyperion history/profile/preferences/corrections/recommendations/feedback deletion and sign-out, preservation of Steam account/games and shared catalog data, offline backup retention until the operator's policy expires, and the minimal retained deletion record. No unsupported fixed backup-expiration date or immediate offline-backup erasure is promised.

DELETE /me accepts only204 as confirmation. Immediately before success handling, the helper rechecks the captured scope and abort signal, invokes the existing client-session invalidation (clearing CSRF and U3 operation maps), then calls the home-completion callback synchronously. Keeping clearing and navigation together prevents an awaited late A completion from navigating B. AccountShell removes scoped descendants and the router replaces the page with signed-out home. No cookie manipulation, second auth path, automatic old-action replay or global identity recapture was added.

Failure copy remains uncertain: a503/network failure may follow a durable erasure intent even if SQL completion/response failed, so the UI says completion was not confirmed and the account may already have been revoked. It retains confirmation for a deliberate retry and never says nothing was deleted or the account is still active.401 and account-context mismatch follow the accepted transport's sign-out/rebootstrap fences; generic403 does not retry. If checking fences an in-flight result under the same view, the retained UI explains uncertainty once visible again; it does not announce deletion success or automatically replay.

Privacy actions are disabled while checking or another privacy operation is active. Each request captures its originating view's immutable scope, has a view-owned AbortController, and aborts on unmount/account replacement. Old export bodies and delayed DELETE204 cannot download, clear or navigate a newer account, including the same Steam ID with a new incarnation. Object URLs are revoked after download initiation and on unmount/replacement/next download. No export bytes are logged, stored in browser storage, persisted to the repository or sent elsewhere.

## Consumer contracts and scope

- New `privacy-api.ts`: `exportMyData(scope, signal?):Promise<Blob>` and `deleteMyData(scope, signal?, onDeleted?):Promise<void>`.
- `onDeleted` is an optional synchronous completion callback, invoked only after exact204, current-scope validation and session invalidation. Consumers must perform post-deletion navigation there rather than awaiting and recapturing ambient identity.
- Both helpers use the already exported `accountRequest` and existing `assertAccountScope`/`invalidateClientSession`. No `api.ts` change or duplicate auth/CSRF/error implementation was necessary. The sole typed-CSRF retry retains the exact DELETE method/path/body/incarnation; generic401/403/context409 do not replay.
- Accepted U3 quota/no-eligible metadata parsing, run-operation pending recovery, recommendation generation and history/source-age behavior are untouched. Session invalidation clears its existing operation map through its existing subscriber; the test proves this happens before the completion callback.
- No backend producer, route, schema, fixture, package/lockfile, model or framework changed. Production edits are only new privacy API/component plus two DNA integration lines. Tests add the owned API/component suites and one DNA scenario with a router stub.

A2 continuity was checked using existing surfaces: SyncPanel still links blocked/limited sync to `/dna#preferences`; the actual DNA zero-observation test verifies a neutral editor, explicit Skip corrections and Explore with limited data links to `/decision-report`, and usable privacy controls without starting export on mount. Existing U3 scope/limited-data behavior is preserved by the complete frontend suite. This is synthetic component/navigation evidence, not a real Steam or database journey.

## Verification, actual failures and self-review

Dependencies: `pnpm install --offline --frozen-lockfile` in this new frontend used461 cached packages, zero downloads, with no manifest/lockfile change. Q1's accepted Playwright dependency is already in the base; this task added no dependencies or browser/package provisioning.

Initial RED commands:

- `pnpm test -- src/lib/privacy-api.test.ts src/components/privacy-controls.test.tsx`: missing new modules, as expected before implementation.
- `pnpm test -- src/app/dna/dna-client.test.tsx`: five existing tests passed and the new zero-history/privacy integration test failed because Download my data did not exist.
- One author self-review then added authorization/context/cancellation/uncertainty tests and a keyboard-focus regression. The focus test failed because removing the opening button left focus on body; a confirmation input ref/effect fixed it without weakening the test.

Final focused U2 command:

```text
pnpm test -- src/lib/privacy-api.test.ts src/components/privacy-controls.test.tsx
  src/app/dna/dna-client.test.tsx src/components/profile-evidence.test.tsx
  src/components/preference-editor.test.tsx src/lib/profile-preferences-api.test.ts
```

Result: **49passed /6files**, exit0. Privacy-only suites contain25 cases; the DNA suite adds one actual-page integration case. Coverage includes full-body delay, broken stream, admission busy,401/403/context409, >25MiB, exact DELETE204 semantics, central typed-CSRF retry, old callback/body after B, sign-out abort, already-aborted actions, operation-map clearing,503 local retention without false active-account claims, explicit destructive confirmation/cancel/focus, checking-disabled actions and fenced-completion uncertainty. The real AccountShell and accepted transport are used in component tests; only HTTP responses and browser-download/router effects are simulated.

The initial full frontend run, concurrent with types/lint, produced **137passed /1failed**: unchanged `src/components/sync-panel.test.tsx` test `keeps a status fetch failure actionable and focuses it` observed body focus instead of the new alert. No SyncPanel, ActionableError or assertion was edited. The isolated complete SyncPanel file then passed **12tests**, and the final complete frontend rerun without simultaneous broad checks passed. This is recorded as a non-reproducing timing failure, not hidden or relabeled green. Initial lint/build also found a JSX apostrophe in the new backup copy; it was escaped, then both checks passed.

Final results on the committed code:

| Command | Actual result |
|---|---|
| `pnpm test` | **138passed /16files**, exit0 |
| `pnpm typecheck` | exit0 |
| `pnpm lint` | no ESLint warnings/errors, exit0 |
| `pnpm build` | optimized compilation, types/lint, page generation and build traces succeeded, exit0 |
| `pnpm exec prettier --check` explicitly naming all six touched frontend files | all formatted, exit0 |
| `git diff --check` and `git diff --cached --check` | exit0 |

Existing Next16 lint-deprecation and old Browserslist notices remain; no unrelated upgrade was attempted. No broad verification was repeated after the final pass without a new change or concern. One author self-review covered all owned source for scope/abort/navigation/URL lifetime, exact backend semantics, confirmation/accessibility, failure copy and preserved consumers; parent supplies fresh review.

## Secret scans

Reverified official preflight Gitleaks8.30.1 executable hash: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`, at `C:\Users\owner\AppData\Local\Temp\hyperion-q3-gitleaks-20261015\tool\gitleaks.exe`. Config overrides were cleared only in the scan process; PATH changes were process-local. No baseline, added allowlist, global install or skipped scan.

- Direct `protect --staged --redact=100 --no-banner --no-color --report-format=json` for the six owned frontend paths: approximately30.68KB, exit0, zero findings. The normal commit hook also successfully ran the verified executable.
- Committed history: `detect --source=. --log-opts=e9bc6beb05fa7501c2902bed73ed1daeb6f720ec --redact=100 --no-banner --no-color --report-format=json`: **179commits /4.68MB, exit0, zero findings**.
- Reports `u2-privacy-staged.json` and `u2-privacy-e9bc6be.json` remain outside Git in the preflight private temporary directory. Final report-inclusive scan and exact SHA follow in the handoff/C mirror attestation.

## Remaining gates

Fresh scoped review and parent integration remain required. Q1/Q3 own actual authenticated backend/browser journeys, real download/cookie behavior, two-page account-switch races and final release evidence. Q2 still owns actual mount/ACL/fsync/independent-journal and physical backup/restore qualification. No actual provider, Steam account, real credential, live SQL, private library/export payload, backend runtime, migration or public release was used here. The UI consumes reviewed D5 semantics; it does not certify those remaining operational gates. The accepted D3 activation/storage work remains in its separate production lane.

## U2-P1 keyboard-focus correction — 16 October 2026

The independent privacy review passed the functional/privacy scope at `59fca55b8e92d678893749a80d15cb305abcec22` with one Minor P3: cancelling the focused deletion confirmation removed Cancel and left focus on document.body. The coordinator requested closing that issue before integration. Verified clean same checkout/branch and exact reviewed head before editing; original accepted base remains `62f0205ce3f588a0115fd2c0215c0899c0adfae0`.

Correction code: `6594ff421da9dcf0afeb24797bdf79613d6cccff`. Only PrivacyControls and its existing owned test changed. Cancel now records a focus-return intent and discards acknowledgement as before. An effect restores focus after the Delete my Hyperion data opener remounts. The effect checks mounted state, checking state and the captured account scope; the Cancel handler also uses the existing current-action guard. Initial mount does not request opener focus, replaced-account/unmounted instances retain their existing fences, and no API/backend/profile/U3 behavior changed.

The existing owned test now uses actual user-event Tab/Enter/Space interaction: open, verify acknowledgement focus, Tab past disabled deletion to Cancel, Enter to cancel, assert opener focus and removed confirmation; reopen, check acknowledgement, Tab past the enabled destructive control to Cancel, cancel again, reopen and verify the acknowledgement reset. It also asserts zero DELETE requests. Initial RED was1failed/16passed in the component file, reproducing document.body focus exactly. After the correction, `pnpm test -- src/components/privacy-controls.test.tsx src/lib/privacy-api.test.ts` passed **25tests/2files**. Original reviewer reproduction `pnpm exec vitest run --config .cache/u2-review/vitest.review.config.ts --reporter=dot` passed **1test/1file**. Reviewer synthetic files/config remain ignored and unmodified.

Fresh narrow checks: `pnpm typecheck` exit0; `pnpm exec prettier --check src/components/privacy-controls.tsx src/components/privacy-controls.test.tsx` passed; `pnpm exec eslint` on those same two files exit0; `git diff --check` and `git diff --cached --check` passed. The previously passed138-test full suite and optimized build were deliberately not rerun for this bounded focus correction, as requested. This adds no new browser/backend acceptance claim and retains Q1/Q2/Q3 gates.

Gitleaks8.30.1 executable SHA256 was rechecked: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Direct staged scan and normal commit hook each scanned1625bytes with zero findings. Committed delta `59fca55b8e92d678893749a80d15cb305abcec22..6594ff421da9dcf0afeb24797bdf79613d6cccff` scanned1commit/1625bytes, exit0, zero findings. Redacted outputs remain outside Git as `u2-privacy-focus-staged.json` and `u2-privacy-focus-6594ff4.json` in the verified preflight temporary directory. This following report commit receives the normal staged scan and final delta scan; exact final SHA/results follow in the C mirror and handoff. Ready for same-reviewer bounded closure; no integration occurred.
