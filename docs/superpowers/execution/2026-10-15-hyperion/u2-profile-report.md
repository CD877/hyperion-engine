# U2 profile and preferences prefix — implementation report

Status: ready for fresh independent review. This is the approved PROFILE/PREFERENCES prefix only. Full U2 remains pending D5 privacy integration and final journey proof. No export/delete controls or fake production privacy behavior were added.

## Exact checkout and commits

- Selected checkout: `X:\Projects\Hyperion-worktrees\profile-experience`.
- Branch: `codex/hyperion-profile-experience`.
- Clean verified integration base: `1d999bec5cbdc1ccbec7c91ab16885a7b8211d67`.
- Code commit: `dbc1a1b61cea706979911c06b08d203fa03d9a19`.
- This report is committed separately after that code commit. The handoff supplies its exact report/final SHA; no self-referential SHA is claimed here.
- Branch and path absence were checked before the authorized CLI worktree creation. Original checkout, integration checkout, user/private artifacts and dependency manifests/lockfiles were preserved. Dependencies were installed locally with `pnpm install --offline --frozen-lockfile`:458 cached packages, zero downloads.

## Delivered behavior

The DNA route now consumes canonical `GET /profile` with string `steam_id`, outer computation/version/freshness and nested R1 evidence. The removed heuristic scalar fields, personality/archetype derivation, trait percentage bars, synthetic session estimates, demo fallback and public sharing footer are gone. `GamerDNACard` requires an actual evidence profile. The server's observed/declared/inferred/unknown classifications render as Observed/You told us/Inferred/Not known, with sample/eligible counts, explicit nullable coverage, source observation/time coverage, computation version and limitations. An achievement-derived inference remains visibly qualified; no metric is derived from another observation. Interest source groups distinguish explicit declarations from observed play and retain supporting-title counts/evidence references. Last source observation is the latest supplied observation date, never a substituted computation time.

The producer's zero-observation envelope is useful: it exposes unavailable evidence, preferences and explicit exploration/skip guidance without asserting purchase intent, ownership, privacy status or unsupported fit. Exact UTC dates remain visible until a saved confirmed timezone is available; typing a timezone does not change the displayed timezone. Non-fresh evidence remains labeled with the returned freshness and actual dates. A failed reload preserves previous evidence with an explicit warning that saved corrections may not yet appear.

Preferences load from `GET /preferences` and save a complete `PATCH /preferences` replacement using the actually read optimistic revision. Preference and declaration revisions stay separate. The editor supports the frozen21 facet keys, Prefer less0.5 / No override(absent) / Prefer more1.5, preserves arbitrary valid existing saved weights, and deliberately resets overrides to `{}`. These UI choices are finite valid values within D2's frozen0.25..2.0 range; no backend ranking behavior changed. Unknown future server facet keys are retained and block saving until an updated app or deliberate reset, preventing a silent full-replacement loss. Existing backend seed values remain editable; no personal defaults are embedded.

Timezone is an explicit saved IANA declaration or null reset, never auto-confirmed from browser settings. Typical available time15/30/60/120/null is inside a secondary details section that explains candidate time/energy fit is not assessed and is not an active recommendation filter. Server failures retain the draft and expose actionable safe copy. A409 retains the draft, fetches latest saved values alongside it, shows the changed fields and disables saving until a deliberate reapply-to-revision or reload decision. Reapply keeps the complete draft and requires another Save; reload deliberately adopts latest values. No automatic conflict overwrite/retry occurs. Successful saving updates displayed preference revisions and reloads evidence; it never generates a recommendation or spends a manual refresh. Historical reports are explicitly preserved.

## Account intent and consumer interfaces

- `fetchEvidenceProfile(scope, signal?)` and `fetchPreferences(scope, signal?)` require an explicit captured `AccountRequestScope`.
- `updatePreferences(input, scope)` requires the originating draft scope; it sends full replacement fields only.
- Helpers delegate to U1 `jsonRequest(path, init, scope)`, preserving its same-scope, typed-CSRF-only single retry. No new global identity capture, transport retry or activity ping exists.
- DNA loads capture scope from `useAccountScope` before asynchronous work, own their AbortControllers/alive guards and assert before consumption. Preference drafts are keyed by incarnation plus epoch; checking disables actions. The existing AccountShell hides/remounts account descendants.
- Late A reads/saves cannot render, clear, announce success or write B state, including same Steam ID/new incarnation. A same-account checking cancellation releases only its own mounted editor's busy state. A successful save invalidates older same-account preference reads so an old timezone read cannot overwrite its result.
- `PreferenceEditor` exposes `onSaved(revision:number)` and optional `onPersisted(preferences)` for the DNA view's confirmed timezone/revision update. Callers can mark old runs historical without requesting a paid refresh.
- No wire contract, producer fixture, backend behavior/schema or common U1 transport was changed.

The actual API does not provide an allowed-facets/labels artifact. The canonical21 keys currently live in `backend/src/hyperion/decision/facets.py`. Coordinator confirmed using those exact frozen keys with plain UI labels; a source parity test pins membership/order and count. This is a documented shared-vocabulary artifact seam, not a missing endpoint or reason to invent a backend API. Broader vocabulary remains later work under A2.

## Tests and commands

All frontend commands ran in this selected worktree's `frontend` directory, or equivalently with `pnpm --dir frontend` from its root. No browser/backend/provider/live-data acceptance is inferred from these tests.

- Initial focused RED: `pnpm test -- src/components/profile-evidence.test.tsx src/components/preference-editor.test.tsx src/app/dna/dna-client.test.tsx` failed as expected: missing new components and the existing DNA consumer crashing on removed `genre_fingerprint`. The first invocation from repository root failed with no package manifest and was corrected to the package directory; it was not counted as behavior evidence.
- First GREEN attempt identified two test/markup issues: the timezone helper text polluted its accessible label, and jsdom transformed `import.meta.url` into a non-file URL in the source-parity test. Explicit input labeling and a package-relative source path corrected these; no assertion was weakened.
- One author self-review identified two additional real races. Each received a failing focused regression before its fix: same-account checking cancellation leaving Save busy, and an older same-account preferences read overwriting a newly saved timezone.
- Final focused command: `pnpm test -- src/components/profile-evidence.test.tsx src/components/preference-editor.test.tsx src/app/dna/dna-client.test.tsx src/lib/profile-preferences-api.test.ts` -> **19passed across4 files**, exit0.
- `pnpm test` -> **75passed across9 files**, exit0.
- `pnpm typecheck` -> exit0.
- `pnpm lint` -> no ESLint warnings/errors, exit0.
- `pnpm build` -> optimized build, lint/type validation and7 static pages succeeded, exit0.
- `pnpm exec prettier --check` explicitly naming all12 touched frontend files -> all formatted, exit0.
- `git diff --check` and `git diff --cached --check` -> exit0.

Focused coverage uses actual D/R-owned JSON fixtures through test-only adapters. It covers the full R1 envelope, unknown session duration/no invented traits, server inference qualifications, declarations versus observed support, zero observations, numeric identity/legacy shape rejection, exact21 vocabulary parity, valid bounds and invalid/nonfinite weights/timezone/minutes, successful HTTP contract save/reload, failed draft retention, conflict reapply and deliberate reload, neutral reset, arbitrary saved seed weights, unknown future keys, no guessed timezone, explicit available-time declaration, strict request headers, profile failure with usable editor, delayed A read/save after switch, disabled checking and both self-review races. HTTP fetch is simulated only in tests; this is not persisted SQL/browser proof.

The build reports the existing six-month-old Browserslist data; lint reports its existing Next16 deprecation notice. No dependency update was made.

## Secret scanning

Rechecked the preflight executable SHA256 before reuse: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` at `C:\Users\owner\AppData\Local\Temp\hyperion-q3-gitleaks-20261015\tool\gitleaks.exe` (official Gitleaks8.30.1). Configuration/PATH changes were process-local, without allowlists/baselines/global installation.

- Direct staged command: `gitleaks protect --staged --redact=100 --no-banner --no-color --report-format=json --report-path=TEMP\hyperion-q3-gitleaks-20261015\u2-profile-staged.json` -> exit0, zero findings, approximately51KB. The commit hook also ran the verified tool successfully.
- Exact code-head history command: `gitleaks detect --source=. --log-opts=dbc1a1b61cea706979911c06b08d203fa03d9a19 --redact=100 --no-banner --no-color --report-format=json --report-path=TEMP\hyperion-q3-gitleaks-20261015\u2-profile-dbc1a1b.json` -> **128commits,3.33MB, exit0, zero findings**.
- Reports remain outside Git under the preflight private temporary directory. A fresh scan including the report commit is provided in the final handoff. No skipped or earlier-head scan substitutes for these results.

## Remaining scope and proof

Full U2 acceptance is intentionally incomplete until reviewed D5 supplies real export/erasure endpoints and retention semantics, followed by scoped privacy controls/tests and final journey proof. No `privacy-controls.tsx`, production export/delete helper or destructive button exists in this prefix. Existing exclusions remain the existing separate surface; broader game-state controls belong to U4.

Q1/Q3 still own actual isolated backend/browser journeys, two-page account-switch enforcement and final Steam/real-use proof. This prefix made no provider calls, live database reads/writes, migrations, data cleanup, public release, external publication, dependency/stack change or additional agent dispatch. Fresh independent review and parent integration remain required.

## Review-fix addendum — 16 October 2026

Ready for the same reviewer's bounded closure review; no integration or full-U2 acceptance is claimed. Verified clean reviewed starting head `0e49edcc727665ec4e45b6c663c52851f7e50e33` in the same selected worktree/branch. Review-fix code commit: `55d454adb6e10fee0c8f68c6d3a54777c04bd54e`. This report update is a following documentation-only commit; the final handoff supplies that exact SHA.

Verified and addressed all three findings from the coordinator's `u2-profile-task-review.md`:

- P2 latest-only unsupported facet: reapply now carries unsupported keys from the latest persisted map into the retained draft. Saving stays blocked by the existing unknown-facet safeguard until an updated app or a deliberate Reset facet overrides action. The regression proves the old known-facet draft survives reapply, no replacement can silently drop the unknown key, and a subsequent deliberate reset sends the empty map at the newly read revision.
- P2 adopting saved preferences: deliberate Reload saved preferences now invokes the existing persisted-state adoption callback under the same captured-scope/current-view guard. DNA updates its confirmed timezone, invalidates older preference reads and reloads evidence through this adoption callback. Successful Save still invokes `onSaved(revision)` for write-specific consumers; reload does not claim a new write. The DNA regression changes the saved timezone and available-time declaration, observes refreshed presentation/evidence and asserts exactly one PATCH (the initial conflict), two profile reads, no Corrections saved announcement and no recommendation request.
- P3 numeric UTC offsets: named-zone validation now rejects leading signed offset literals before transport, while preserving valid named keys including Europe/London, UTC and Etc/GMT+1. Error copy offers named-zone examples. Regressions reject +01:00/-01:30/+0100/+01, retain the user's offset draft, and prove no invalid PATCH is sent.

Each finding received a failing regression before its production fix. Focused RED confirmed Save incorrectly enabled after unknown-facet reapply; DNA retained Timezone not confirmed after reload; and the old validator accepted numeric offsets (component test showed no validation alert). One initial textual replacement for the first fix did not match LF source, so the same RED was observed again; verified source matching corrected the edit without changing the regression. No test expectation was weakened.

Final fresh verification on the review-fix code:

| Command | Actual result |
|---|---|
| `pnpm test -- src/components/profile-evidence.test.tsx src/components/preference-editor.test.tsx src/app/dna/dna-client.test.tsx src/lib/profile-preferences-api.test.ts` | 23passed,4 files, exit0 |
| `pnpm test` (one final complete frontend run after fixes) | 79passed,9 files, exit0 |
| `pnpm typecheck` | exit0 |
| `pnpm lint` | no ESLint warnings/errors, exit0 |
| `pnpm build` | optimized build/types/lint and7 static pages succeeded, exit0 |
| `pnpm exec prettier --check` with the six review-fix frontend files explicitly named | all formatted, exit0 |
| `git diff --check` / `git diff --cached --check` | exit0 |

All frontend commands used this worktree's frontend package or equivalent `pnpm --dir frontend`. Existing Next16 lint deprecation and old Browserslist notices remain; no dependency or lockfile changed. Production changes are confined to preference-editor.tsx, preferences-api.ts and dna-client.tsx, with focused tests in their existing three test files. No API/backend/schema/common-transport changes, privacy placeholders, provider/live DB activity, helpers or unrelated refactor occurred. Existing explicit origin scopes and incarnation/epoch cancellation remain in force.

Reverified Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Direct `protect --staged --redact=100 --no-banner --no-color --report-format=json` scanned approximately5.45KB: exit0, zero findings; the commit hook also ran successfully. Committed-history `detect --source=. --log-opts=55d454adb6e10fee0c8f68c6d3a54777c04bd54e` with the same redaction/report flags scanned130commits/3.35MB: exit0, zero findings. Reports are `u2-profile-fixes-staged.json` and `u2-profile-fixes-55d454a.json` under the existing private preflight temporary directory. Final report-inclusive scan follows in the handoff.

D5 privacy integration, full-U2 acceptance and actual backend/browser/Steam journey proof remain explicitly pending as described above. These regressions simulate HTTP and do not establish persisted SQL or browser acceptance.
