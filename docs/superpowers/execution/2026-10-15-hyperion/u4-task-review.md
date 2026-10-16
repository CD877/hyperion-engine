# U4 combined specification and quality review — 16 October 2026

**Current verdict: PASS at `e2204412aa472327bfeea0aefd74a235be2798d2`; U4-R1 is closed and no findings remain in this scoped review.** The original review and Important/P2 finding are preserved below, followed by the same reviewer's bounded closure. This is the single fresh combined review of the feedback/state frontend prefix, not full HTTP/browser acceptance or private-release certification.

Original verdict at `d7b95599ea5ea3369f7314a1cfc0f263277166ce`: With fixes; one Important/P2 finding, U4-R1; no Critical or Minor findings.

## Exact identity and read scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/feedback-state-ui`.
- Branch: `codex/hyperion-feedback-state-ui`.
- Exact accepted base: `6c2f4819a562c282d552ea80a521296dfadc37bc`.
- Implementation commits: `64fd831b2fe38235c3c1c716a1c53980db799656`, `4377f2887e132c10ce20291c4067c49ab4610e35`.
- Exact clean report-inclusive reviewed HEAD: `d7b95599ea5ea3369f7314a1cfc0f263277166ce`.
- Independently verified root, branch, HEAD and empty status before and after review. Exact range is 21 paths, 2475 additions and 125 deletions. Exact range `git diff --check` passed.

The selected source, index, HEAD and branch were never changed. All reviewer writes are confined to the coordinator's C workspace: this report and `.cache/u4-review/` synthetic reproduction/configuration. No helper, second reviewer, integration, backend process, SQL, provider call, dependency install, private payload/capture, publication or messaging outside this agent's coordinator occurred. Ordinary sandboxed status failed with the mapped-drive work-tree diagnostic; the authorized scoped escalation succeeded against the identical X checkout. No checkout substitution occurred.

Applied the requesting-code-review skill and complete code-reviewer template, including explicit declined judgments, and systematic-debugging for the single concrete lifecycle concern. Read the C U4 brief and activation handoff in full, A1–A9 amendments, A10 account-context contract/review, latest coordinator seams, accepted U3 review and all eight correction/recovery cases, accepted U2 privacy review/closure, D2/D4 review conclusions, U4 author report including C-only final attestation, selected CLAUDE note and blank A3 worksheet. Read every changed production and test file and the surrounding AccountShell, central transport, preference helper, candidate projection and run operation flow. Compared actual D2 contracts/schemas/library routes/exclusion adapter and D4 canonical event DTOs/service/read model/routes/shared producer fixture. Consulted the actual later integrated D3 input identity and envelope freshness code in `private-release` only as producer reference; selected review base remained fixed.

## Strengths

- New feedback/state APIs take explicit originating account scope and optional abort signal and reuse the sole `jsonRequest`/`accountRequest` transport. Typed exact CSRF replay, post-body scope assertions, immutable event body/ID, pending-operation sharing and same-scope recovery avoid rebinding old intent to another account. Existing paid-operation recovery production guards and all eight accepted U3 assertions remain intact; their only test adaptation supplies the new event read response.
- Plans and optional later reports have distinct actions and event kinds. Unknown ownership stays unknown, wishlist planning explicitly leaves Steam unchanged, and no click/import/timer becomes a reported outcome. Exact payload validation excludes client score/rank/shown reason/ownership; dismissal-only reason/scope matches the actual producer.
- Dismissal projection preserves immutable saved items and promotes producer-order eligible items after receipt without reranking/quota. Persisted events restore feedback and this-run filtering. Exact temporary server expiry is displayed with confirmed timezone/UTC fallback and retained across a subsequent free replacement run. Expired temporary events can permit a genuine later dismissal with a new ID.
- State editing keeps status, enjoyment and exclusion independent, preserves imported history, retains drafts on revision conflict and offers explicit revision reload/reapply. Exclusions use D2 revisioned edits rather than misleading DELETE/Undo; clearing exclusion preserves played_elsewhere, enjoyment and metadata.
- Visibility uses an actual continuous half-visible second, cancels on hidden/unmount, and does not infer visibility without observer support. Why/store telemetry follows actual actions, is nonblocking and bounded under one ID, and generic403 does not trigger automatic retry. Native Steam links remain available.
- The A3 worksheet is blank, prospective, and separates known-before-action, opportunity/choice, actual follow-up, influence and reuse. Unknown stays unknown; no new backend event kind or efficacy claim was introduced.

## Issues

### Critical (must fix)

None.

### Important — U4-R1 / P2: successful correction loses free invalidation when its card unmounts

**Location:** `X:/Projects/Hyperion-worktrees/feedback-state-ui/frontend/src/components/game-state-editor.tsx:118` (success callback is guarded together with local UI state at118–121). The surviving report's callback is `decision-report-client.tsx` `onInputsChanged`.

`save()` correctly awaits PATCH and asserts the captured account scope. It then updates the scoped draft cache, but calls `onSaved` only inside `if (alive.current)`. A user can submit an explicit `not_for_me` correction and, while that request is pending, use the still-enabled separate **Not for me tonight** action with **Just this list**. Dismissal removes the card/editor while leaving the same-account report mounted. When the correction subsequently succeeds, the editor is no longer alive, so the report never reads current freshness or performs the accepted free regeneration. Its remaining suggestions and affinity explanations can keep using the just-rejected title's positive support until a later external revalidation.

This breaks U4/A5's successful explicit correction/current-GET/free-update requirement in a normal reachable workflow. It is neither an old A response affecting B nor a request to bypass the paid-operation uncertainty guard. The server correction itself is saved; the missed action is the surviving same-account report invalidation.

**Independent deterministic reproduction:** real AccountShell, real DecisionReportClient/cards/editor and central transport; only HTTP responses are synthetic producer-fixture derivatives.

1. Load a saved report containing a lead and a saved alternative.
2. Open the lead's correction editor, choose **Not for me**, and save; hold its actual PATCH response.
3. On the same lead choose **Skip this suggestion → Not for me tonight**, retaining default **Just this list**. Return a dismissal receipt and verify the lead is removed and the next saved card is visible, with no generation.
4. Mark the synthetic server current envelope stale for `game_state_changed`, then release the successful PATCH with revision1.
5. Expected: the successful correction causes the surviving report's current GET, followed by a nonforced free update. Actual: current GET count remains the initial1 and generation count remains0. The assertion fails at the expected update boundary.

**Required correction:** separate mounted-editor UI updates from successful same-origin correction invalidation, or retain a scoped correction notification at the report owner. Preserve captured incarnation/epoch and checking/replaced-account fences, avoid calling an obsolete report after navigation, and retain U3's rule that unresolved paid work cannot be replaced or create another paid operation. Add the above reachable regression; existing same-account checking/conflict and late-A tests must remain valid.

Reviewer reproduction is `C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/u4-review/review.test.tsx:62`; config is adjacent `vitest.review.config.mts`. These C-only files are retained for original-author reproduction and bounded closure, with no product edits.

### Minor (nice to have)

None.

## Evidence and test limits

Independent reviewer command, selected frontend cwd:

```text
$env:DEBUG_PRINT_LIMIT='0'
pnpm exec vitest run --config C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/u4-review/vitest.review.config.mts --reporter=dot
  1 failed test /1file; exit1;4.13seconds.
  Expected free generation1; received0; current GET count1.
```

Three preceding isolated config attempts ran zero tests: cross-drive include resolution, missing C-side JSX runtime alias, then the selected tsconfig's JSX-preserve transform. Correcting the C-only root/aliases and using the selected React plugin reached the actual product assertion above. These setup failures are not product failures, and no broad suite was accidentally included.

Reused and attributed author evidence:169 frontend tests/23files passed before the final timezone-only change; final affected40tests/3files passed including all eight U3 real-shell recovery cases; final typecheck/lint/build/touched-format/whitespace passed. The author attests actual final-delta Gitleaks8.30.1, verified binary SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`,3commits/105982bytes/zero findings through exactd7b9559. Those broader commands/scans were not rerun or relabeled independent reviewer certification. No actual HTTP/browser, SQL, native navigation, provider or efficacy proof is inferred from mocks.

## Declined to judge / retained gates

- Actual authenticated integrated HTTP/browser parity, cookie/CORS/CSRF and real two-page account switching: Q1 owns these required integrated gates; source and synthetic real-shell tests cannot certify them.
- Actual IntersectionObserver geometry, keyboard focus and native new-tab Steam navigation across browsers: inspected implementation and synthetic tests, but Q1 retains real browser acceptance.
- Real ranking consumption of not_for_me, exclusions and temporary dismissal, live free quota/current-pointer behavior: producer seams were inspected, but Q1 must prove the integrated D3/R flow; the prefix does not itself certify that gate.
- An unrelated prior run's temporary expiry on a newly opened replacement report: the run-specific events endpoint cannot reveal account-wide prior-run expiry metadata. This is explicitly reported, no new account-wide expiry endpoint/polling service is in U4 scope, and actual D3 current freshness compares the live active-dismissal digest. Known deadlines in the mounted report are retained; fresh navigation/focus/pageshow/visibility/current checks remain authority. This limitation can delay passive in-page refresh after a prior-run expiry until such revalidation and must remain in integrated acceptance, rather than being silently treated as account-wide automatic scheduling. No current U4 Important finding is assigned for the absent new producer seam.
- Backend event idempotency, persistence/security/observation attribution and D2 SQL transaction semantics beyond consumer parity: accepted D2/D4 reviews own those implementations; unchanged backend code was not re-reviewed by rerunning SQL.
- Physical journal/backup restore, host ACLs, package provenance, full performance/900-run budgets and retention: Q2/other accepted producers own these operational gates, outside frontend writes.
- Actual study administration, private records, real Steam outcomes, unexpected discoveries, enjoyment/return, influence, usefulness and superiority: the blank prospective worksheet is sufficient U4 preparation; Q3 and actual observations own results. Synthetic tests prove capability only.
- Public exposure/payments/export marketing, legacy headerless compatibility retirement and final M1/M2/private-release acceptance: separately gated existing work, not authority or claims of this prefix.

## Recommendations and assessment

Have the original author fix U4-R1 with one meaningful lifecycle regression, preserving A10 and U3 recovery invariants. Return the exact correction head and targeted evidence to this same reviewer; bounded closure should inspect the correction delta and rerun this single reproduction, without another review seat or a new broad suite absent another concrete concern.

**Ready to merge? With fixes.** The implementation substantially matches the producer contracts and approved behavior, but a successful explicit correction must still invalidate a surviving report when the edited card disappears. U4-R1 should close before integration; the listed Q1/Q2/Q3 gates remain required independently of that closure.

## Same-reviewer U4-R1 bounded closure — 16 October 2026

**PASS; U4-R1 closed, with no remaining findings in the correction scope. Ready to integrate this U4 frontend prefix: Yes.** Original task base remains `6c2f4819a562c282d552ea80a521296dfadc37bc`. Selected checkout/branch remain `X:/Projects/Hyperion-worktrees/feedback-state-ui` / `codex/hyperion-feedback-state-ui`. Exact correction code is `bb171f698f0798676d075c8290492daab84404c2`, directly after reviewed `d7b95599ea5ea3369f7314a1cfc0f263277166ce`; exact clean report-inclusive HEAD is `e2204412aa472327bfeea0aefd74a235be2798d2`.

Independently verified selected root, branch, exact HEAD and empty status before and after closure. Read only the complete four-path correction range `d7b95599ea5ea3369f7314a1cfc0f263277166ce..e2204412aa472327bfeea0aefd74a235be2798d2` (130 additions/2 deletions), its exact C `u4-r1-review-package.txt`, and updated C/source author report. The correction contains two production files, the owned real-shell feedback recovery test, and the source report. No backend, DTO, transport, dependency, schema or ranking change occurs. No product/index/HEAD/branch edit, new helper/reviewer, broad re-review, broad suite/build, SQL, browser, provider or private capture occurred.

The editor continues to await `updateGameState` and assert its original account incarnation/epoch before caching or notifying. Local editor state remains conditional on editor lifetime; the successful owner notification now occurs separately. Thus a this-run dismissal can remove the card without suppressing the surviving report's free current-input invalidation. DecisionReportClient separately tracks its own mounted lifetime before allowing that callback to read, so navigation away cannot start obsolete requests. Existing `read` active-scope/checking and unresolved-operation checks remain unchanged: replacement B cannot consume an A correction, and pending paid uncertainty is not replaced by a new generation or request ID.

Read all four added parameterized lifecycle assertions. They cover the exact reported sequence for a surviving report (one new current GET and one nonforced free generation), navigation away (no late read/generation), replacement account (no A notification), and unresolved paid failure (current read permitted, no replacement generation, Refresh stays disabled and deliberate Retry has byte-identical original paid JSON). The existing eight U3 real-shell tests and their assertions are untouched in this correction.

Independently reran only the unchanged original C reviewer reproduction/config, from the selected frontend cwd:

```text
$env:DEBUG_PRINT_LIMIT='0'
pnpm exec vitest run --config C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/u4-review/vitest.review.config.mts --reporter=dot
  1 passed test /1file; exit0;3.17seconds.
git diff d7b95599ea5ea3369f7314a1cfc0f263277166ce..e2204412aa472327bfeea0aefd74a235be2798d2 --check
  Clean; exit0.
git status --porcelain=v1; git rev-parse HEAD
  Empty status; exact e2204412aa472327bfeea0aefd74a235be2798d2.
```

The original failure at the generation boundary now passes. Reviewer C test/config remain unchanged. Reused rather than repeated the author's attributed correction evidence: original reviewer RED1→GREEN1; owned exact-sequence/boundary RED2failed/10passed→GREEN12passed; final affected47tests/5files passed including all eight U3 cases; typecheck and touched ESLint/Prettier/diff passed. The author attests the verified Gitleaks8.30.1 executable hash and actual two-commit correction delta scan through `e220441`,9902bytes, exit0/zero findings. These are author results, not independently rerun broad-test or scan certification.

All eight original declined judgments and Q1/Q2/Q3 gates remain unchanged, including run-specific history's inability to expose unrelated old-run expiry after fresh navigation and actual integrated HTTP/browser/ranking/quota acceptance. This closure establishes the specific frontend correction and preserves those limits; it does not certify efficacy, M1/M2 or the private release.
