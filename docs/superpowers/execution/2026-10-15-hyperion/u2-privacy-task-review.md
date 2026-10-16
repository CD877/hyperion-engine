# U2 privacy prefix — independent combined specification and quality review

16 October 2026. **Current verdict: PASS at `38becae856881ba6d2571431922419dbc9c99a4f`; U2-P1 is closed and no findings remain in this scoped review.** The original review and Minor P3 finding are retained below, followed by the same reviewer's bounded closure. This is the remaining U2 privacy prefix review, not full backend/browser acceptance or private-release certification.

## Exact identity and read scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/privacy-controls-ui`.
- Branch: `codex/hyperion-privacy-controls-ui`.
- Exact base: `62f0205ce3f588a0115fd2c0215c0899c0adfae0`.
- Code: `e9bc6beb05fa7501c2902bed73ed1daeb6f720ec`.
- Exact report-inclusive reviewed HEAD: `59fca55b8e92d678893749a80d15cb305abcec22`.
- Independently verified root, branch, exact HEAD and empty tracked/untracked status before review and after the targeted reproduction. Range is seven paths / 817 additions; the final commit adds only the author report. Range `git diff --check` passed. Product tracked files, index, HEAD and branch were never changed. Reviewer synthetic files are confined to ignored `frontend/.cache/u2-review/`.

Read the required requesting-code-review skill and reviewer template, selected `CLAUDE.md`, current C U2 brief, A1–A9 execution amendments, A10 account-context contract, latest coordinator seam decisions, author report including C-only final attestation, accepted U1 review, accepted U2 profile/preferences review and closure, accepted U3 review and closure, and accepted D5 review/runbook. Read every changed production/test file, actual U1 `api.ts`/AccountShell, U3 decision-operation invalidation subscriber, ActionableError, actual D5 `/me/export`/DELETE routes and lifecycle service boundaries, producer privacy fixture/contracts index, and A2 SyncPanel destination. Used the systematic-debugging skill for the single bounded keyboard reproduction. No helper or second reviewer was dispatched.

## Strengths

- The new privacy helpers use the sole existing captured-scope transport. They retain credentials/no-store, the immutable originating incarnation/epoch, central CSRF handling and its sole typed exact retry, and scope checks around body consumption. No duplicate authentication or producer contract was introduced.
- Export awaits the full Blob, checks the expected JSON media type, rejects failed streams and obsolete/aborted responses, uses a fixed non-identifying filename, removes its temporary anchor and revokes object URLs on the timer and view teardown. The over-25MiB test exercises the actual helper. The report correctly qualifies browser Blob buffering rather than claiming bounded browser memory or disk streaming.
- DELETE accepts only exact204 and then performs invalidation plus completion callback synchronously. The actual invalidation subscriber clears U3 operation maps; actual AccountShell tests cover descendant removal and home replacement. Old A responses cannot clear or navigate a newer B, including a new incarnation for the same Steam ID. Checking hides/disables the view and a fenced result retains uncertainty instead of announcing success or replaying intent.
- Confirmation distinguishes active Hyperion data, Steam account/games, shared catalog, retained offline backups and the generation-only deletion journal. The503 copy correctly permits durable revocation before SQL/response failure, consistent with actual D5 ordering. Cancellation discards acknowledgement and neither operation runs on mount.
- Only the two DNA mount/import lines alter existing production files. Accepted profile/preferences and U3 behavior remains intact; actual DNA empty-evidence/editor/skip coverage exercises the A2 destination without inventing a production backend.

## Issues

### Critical (must fix)

None.

### Important (should fix)

None.

### Minor — U2-P1, P3: restore keyboard focus after cancelling deletion

Location: `X:/Projects/Hyperion-worktrees/privacy-controls-ui/frontend/src/components/privacy-controls.tsx:203` (cancellation handler at203–207; conditional opener at147–161).

The opening action correctly moves focus into confirmation. However, cancelling sets `confirming=false`, removing the focused Cancel button, without returning focus to the recreated **Delete my Hyperion data** opener. The actual focused element becomes `document.body`. This loses a keyboard user's position after a deliberate cancellation and makes subsequent navigation less predictable. No destructive request occurs, so this is a usability/accessibility defect rather than account safety or data loss.

Independent deterministic reproduction, using actual AccountShell and PrivacyControls with synthetic `/me` and user-event keyboard handling:

1. Activate **Delete my Hyperion data**; verify the unchecked acknowledgement has focus.
2. Tab once; the disabled destructive button is skipped and **Cancel deletion** receives focus.
3. Press Enter.
4. Expected: confirmation disappears, acknowledgement is discarded, and focus returns to **Delete my Hyperion data**. Actual: confirmation disappears and `document.body` has focus.

Reviewer repro: `frontend/.cache/u2-review/focus.test.tsx`, assertion at18. Isolated config: `frontend/.cache/u2-review/vitest.review.config.ts`. Both remain ignored in the selected checkout for author reproduction and narrow closure. Fix by restoring focus after the opening control is remounted, with a regression preserving the existing confirmation-focus and acknowledgement-reset behavior. The author should own the production/test correction.

## Evidence and limits

Independent reviewer execution from the selected `frontend` directory:

```text
pnpm exec vitest run --config .cache/u2-review/vitest.review.config.ts --reporter=dot
  1 file / 1 failed test; exit1; 3.67s.
  Expected opener focus; received document.body. This is the focused finding above.
```

No broad suite was repeated. The supplied author evidence was read and attributed: final focused49tests/6files and complete138tests/16files passed, typecheck/lint/build/touched-file Prettier/diff checks passed. The report explicitly records the initial unchanged SyncPanel focus timing failure (137passed/1failed), subsequent isolated12test pass and final complete-suite pass, plus the corrected JSX apostrophe lint/build failure. This review does not relabel those initial runs green or treat them as new privacy failures. The author's final attestation identifies a verified-tool final-head Gitleaks scan of180commits/4.69MB/zero findings; it was not independently rerun.

The reviewer independently checked the exact range whitespace and final clean status/HEAD. No backend process, database, provider, live Steam account, browser download, private payload/capture, dependency provisioning or integration was used. The synthetic focus reproduction is DOM/component evidence, not actual browser accessibility certification.

## Declined to judge / retained gates

- Actual authenticated backend/browser export completion, CORS/cookies and browser download/object-URL timing: Q1/Q3 own real integrated journeys; mocked fetch and anchor effects cannot establish these.
- Real isolated two-page account switching and delayed cookie responses: Q1 owns browser proof; this review assesses captured-scope source and synthetic real-shell fences only.
- Physical backups, latest independent journal recovery, host ACLs/mounts/fsync/power-loss durability and restore quarantine: accepted D5 code review leaves these with Q2; frontend copy does not certify deployment.
- Constant-memory arbitrary-size browser export or direct streaming to disk: not promised by this Blob implementation; A7's bounded producer streaming is already D5-owned, and client buffering is explicitly qualified.
- Full sparse-user ranking/catalog/provider journey and active unsupported-fit controls: this patch proves the actual A2 editor/skip destination and privacy availability; D3/U3/Q1 own the integrated neutral fallback and real candidate behavior.
- Previously accepted profile/preferences conflicts, evidence semantics and U3 run/history/retry state machines outside the privacy invalidation seam: unchanged production scope, with their accepted review conclusions preserved rather than reopened.
- Broader generic preference vocabulary before M4, temporary legacy/headerless compatibility retirement, public exposure and final M1/M2/private-release acceptance: separately owned existing gates, not authorization or claims made by this prefix.

## Recommendations and assessment

Close U2-P1 through the original author and return the exact correction head plus focused evidence to this reviewer for a bounded focus/correction-diff closure. No new review seat or expanded suite is needed. Preserve the explicitly retained Q1/Q2/Q3 gates.

**Ready to merge? Yes for the reviewed functional/privacy scope, with the Minor finding recorded; the coordinator elects to close it before integration.** The implementation follows the approved D5/U1 account-lifetime contracts and preserves accepted consumers. Original scoped verdict was **PASS with one Minor; no Critical or Important findings** at the exact head above, superseded by the closure below.


## Same-reviewer U2-P1 bounded closure — 16 October 2026

**PASS; U2-P1 closed, with no remaining findings in the correction scope.** Selected checkout and branch remain `X:/Projects/Hyperion-worktrees/privacy-controls-ui` / `codex/hyperion-privacy-controls-ui`. Exact correction code is `6594ff421da9dcf0afeb24797bdf79613d6cccff`; exact clean report-inclusive HEAD is `38becae856881ba6d2571431922419dbc9c99a4f`. Original task base remains `62f0205ce3f588a0115fd2c0215c0899c0adfae0`.

Independently verified identity and clean status and inspected only `59fca55b8e92d678893749a80d15cb305abcec22..38becae856881ba6d2571431922419dbc9c99a4f`: PrivacyControls, its existing owned test, and the report (three paths,47 additions/6 deletions). The opener now has a ref, cancellation records a focus-return intent while discarding acknowledgement, and a guarded effect restores focus after that opener remounts. No initial-mount focus request is added. Mounted/current-scope/checking guards protect the focus effect and the existing action guard protects Cancel; prior account replacement/teardown fences remain. No transport, API, backend, profile/preferences, U3 or dependency changes occur in this correction.

Read the updated C author report and the full correction production/test diff. The owned keyboard regression covers unchecked cancellation, checked cancellation, reopening/reset and zero DELETE requests. Independently reran only the original unchanged reviewer reproduction and isolated config:

```text
pnpm exec vitest run --config .cache/u2-review/vitest.review.config.ts --reporter=dot
  1 file / 1 passed test; exit0; 3.24s.
```

The original expectation now passes: after keyboard Cancel, **Delete my Hyperion data** has focus. Synthetic reviewer files remain ignored and unmodified. Range `git diff --check` passed and the exact final HEAD/status were independently verified; no product/index/HEAD/branch edits, helper, new review seat, broader suite, browser, backend or provider execution occurred.

Reused the author's attributed narrow evidence: owned RED1failed/16passed, GREEN25privacytests/2files, original reviewer repro1passed, typecheck and two-file ESLint/Prettier/diff checks passed. Author's final verified-tool Gitleaks delta scan covers the actual two commits through `38becae`,4734bytes, exit0/zero findings. No full-suite/build rerun or new backend/browser certification is inferred from those results.

**Ready to integrate this U2 privacy prefix: Yes. Final scoped verdict: PASS at `38becae856881ba6d2571431922419dbc9c99a4f`, no open findings.** All original declined judgments and Q1/Q2/Q3 acceptance gates remain as recorded above.
