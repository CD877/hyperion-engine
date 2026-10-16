# U4 feedback and state frontend report — 16 October 2026

U4 is ready for the coordinator’s fresh combined independent specification/quality review. This is a frontend implementation against accepted producers, not actual HTTP/browser acceptance or private-release certification.

## Identity, scope and preservation

- Selected checkout: `X:/Projects/Hyperion-worktrees/feedback-state-ui`.
- Branch: `codex/hyperion-feedback-state-ui`.
- Exact accepted base: `6c2f4819a562c282d552ea80a521296dfadc37bc`.
- Implementation commit: `64fd831b2fe38235c3c1c716a1c53980db799656`.
- Final product/test commit: `4377f2887e132c10ce20291c4067c49ab4610e35` (confirmed-timezone correction).
- This report is a subsequent documentation commit. Its actual final HEAD and post-documentation committed-delta scan are supplied in the C report’s final attestation and coordinator handoff; a document cannot embed its own commit hash.

Created the explicitly requested isolated worktree/branch at the exact accepted base. C staging has no Git repository, so the requested Git worktree fallback was used against the actual X repository. Mapped-drive Git operations require the authorized scoped escalation; ordinary sandboxed Git reads reported “must be run in a work tree” and were repeated successfully at the same selected X checkout with escalation. No fallback checkout was used.

Original `X:/Projects/Hyperion` was checked after implementation: HEAD remains `94e5559f1c0a45e275d0f92435c24511aa4da71a`; `validation-log.md` and original untracked plan/spec/review files remain present. No reset, force operation, old worktree change, provider call, database operation/migration, credential provisioning, private payload/capture, external message, public publication or push occurred. No helper/reviewer agent was spawned. Manifests and lockfiles are unchanged. The only non-frontend implementation additions are the requested blank A3 worksheet and the local CLAUDE handoff note.

Read C U4 brief and activation handoff in full, A1–A10/current coordinator seams/account-context contract/review, accepted U3 review and correction report, accepted U2 privacy review/closure, accepted D2/D4 reports/contracts and actual producer schemas/read model/routes/shared fixture, and selected CLAUDE.md. Applied isolated-worktree, approved-design/brainstorming context, test-driven-development, systematic-debugging and verification workflows. The parent’s approved design and no-helpers instruction govern this delegated implementation; design was not restarted.

## Implemented behavior

`DecisionFeedback` offers play/buy/wishlist plans separately from the optional “I started it”, “I enjoyed it”, “I came back”, “I bought it” and “I added it to my Steam wishlist” self-reports. Play plans emit only `intended_play`. Wishlist copy explicitly says “Saved in Hyperion. Your Steam wishlist has not changed.” Steam navigation remains the accepted separate “Check on Steam” CTA. Unknown ownership is explicitly unknown and never exposes buy intent as if known unowned. No install, click, timer, sync delta or absent follow-up fabricates a report.

Each impression/kind action has one frozen scoped operation and event ID; duplicate in-flight invocation shares its promise. Uncertain network/manual retries and the central typed CSRF retry retain exact JSON/ID. Distinct later report kinds remain independent. Persisted event history marks previously saved plans/reports after reload. Checking may unmount cards: retained operations are discoverable only under the identical incarnation/epoch, so exact-ID retry remains reachable. Replacement accounts cannot replay/consume A actions, clear B, or trigger B corrections through an old callback. Session invalidation clears operation/draft caches. A receipt is required before saved copy or dismissal promotion.

Dismissal has optional bounded reason and explicit “Just this list / Until tomorrow” scope. This-run composes immutable saved items with caller-owned persisted event history, promotes the next saved eligible item in producer order and requests no ranking/generation/quota operation. Original run/impressions remain unchanged. Expired temporary dismissals become eligible again and a genuinely new dismissal can receive a new ID. Temporary dismissal retains and displays the exact server expiry, formatted in the confirmed `/preferences` timezone with explicit UTC fallback. Known server deadlines remain across a subsequent free run replacement; deadline firing revalidates current inputs through the existing free path. Natural eligibility is derived from the server expiry, never browser-local “tomorrow” arithmetic. Keyboard dismissal moves focus to the promoted card heading, or the suggested-next heading if empty.

`GameStateEditor` exposes independent status, enjoyment and exclusion, with optional bounded platform/note. Played elsewhere is a status correction and never invents imported playtime. Paused/dropped do not imply dislike. Explicit permanent `not_for_me` invokes the accepted successful-correction/current-GET/free-regeneration path for the server affinity projection. Revision conflicts retain the full draft and disable save until explicit “Reload revision, keep draft” or “Discard draft and reload”; reapply is deliberate. Drafts also survive same-account checking/unmount with the same revision. Late A state responses are fenced. The backend remains the owner of ranking and exclusion semantics.

`ExclusionsList` no longer uses ambient list/remove helpers or legacy DELETE/Undo. Existing D2 list GET provides discoverable excluded game IDs under an explicit captured scope; each edit uses D2 GET/PATCH revisioned state. Clearing only exclusion preserves status/enjoyment/platform/note. It does not claim the game is recommendable again: played_elsewhere, completed or not_for_me may still independently prevent admission. Users can deliberately edit those independent reports rather than silently erase them.

Visibility is a client interaction only: IntersectionObserver requires at least half the actual card continuously visible for one second; hidden/unmount cancels the timer, increasing ratio does not restart a qualifying interval, and missing observer support creates no inferred visibility. Why/store events follow only those explicit actions. Telemetry is nonblocking, bounded to two attempts under one event ID for uncertainty/server failure, and never automatically retries a definitive unrelated403. The sole account transport owns its recognized exact CSRF retry. Steam links retain native navigation even when telemetry fails. This is not proof that a human read a delivered card. Controls use native buttons/selects/details, with no motion dependency.

A3’s `u4-private-study-template.md` is a blank prospective private protocol/worksheet: known-before-action status, assignment/scope/run, choice/no choice/deferred/no opportunity, actual follow-up with unknown preserved, influence, satisfactory finish/return and unprompted reuse. It preserves the unexpected-discovery milestone separately from efficacy and describes an equal-scope comparison without claiming real-action superiority for paired-list-only evidence. Completed records stay outside Git. Q3 owns study administration; no new backend event kind was introduced.

## Contract parity and outbound JSON

Actual producers are `private_api_contract.py` EventCreate/EventReceipt/EventOut/RunOutcomeSummary, `preferences/contracts.py` UserGameState and `preferences/schemas.py` GameStateReplace, plus accepted route/read-model behavior. The sole shared fixture has `event_examples` as an array; the brief’s older named-example wording was not used to invent another fixture/DTO. All twelve actual event example requests/receipts are compared in frontend transport tests. D2 fixture parity is exercised directly.

- `submitRunEvent(runId,payload,scope,signal?)`, `fetchRunEvents(runId,scope,signal?)`, `executeFeedbackOperation(op,scope,signal?)`, `getGameState(appId,scope,signal?)`, `updateGameState(appId,input,scope,signal?)`, and `fetchExclusionEntries(scope,signal?)` all take explicit originating scope. There is no ambient mutation rebinding or second transport. The existing optional-signal `fetchPreferences` supplies only confirmed display timezone.
- Event POST JSON is strictly limited to event_id, impression_id, kind and optional note; optional reason/scope are permitted only for dismissed. Non-dismissal reason/scope are rejected even when null. Client rank/score/shown_reason, app ownership and identity are not accepted outbound event fields.
- PATCH JSON is exactly expected_revision/status/excluded/enjoyment/platform/note. It has no client-authoritative source/identity/imported-playtime field.
- Event GET consumes `RunOutcomeSummary.events`; it does not misclassify legacy ambiguous rows or temporally associated source observations as attributable reported outcomes. The local run view is derived rather than persisted back.

Actual fetch-boundary tests inspect byte-equivalent CSRF/manual retry bodies and account headers, separate later event IDs, producer receipt identities, server expiry around DST, request absence during old-scope actions, and rejection of hidden ranking fields. No backend contract, endpoint, fixture producer, scorer, loader, migration or production stub changed.

## Verification and failures

Selected Node is `v22.19.0`; pnpm is `9.15.9`. `pnpm install --offline --frozen-lockfile` reused all461 packages, downloaded0, and left the lockfile/manifest unchanged.

Initial RED command from selected frontend: `pnpm test -- src/lib/feedback-api.test.ts src/components/decision-feedback.test.tsx src/components/game-state-editor.test.tsx src/components/decision-card.test.tsx`: three new modules were absent (3 failed suites), while all3 existing card tests passed. Implementation then passed9/10 focused tests; the remaining temporary-dismissal test used an invalid null expiry receipt and was corrected to the actual server contract, not treated as a product RED.

Additional assertion-failing RED/GREEN pairs were observed for: expired dismissal locking out a genuine later action; continuous visibility being reset on a higher ratio; automatic retry of unrelated authorization403; keyboard focus lost after promotion; known expiry lost after free run replacement; and confirmed-timezone display always falling back to UTC. Each received its narrow fix and passed. Test setup diagnostics: an intermediate deadline test returned the obsolete original current pointer/versions after generation, correctly triggering U3’s no-loop dedup; its synthetic server response was corrected to the real replacement pointer/state version. This was not a product defect. A touched-file Python encoding mistake broke the existing Unicode cover-fallback assertion and was corrected using explicit UTF-8. The old global fetch-count history assertion was narrowed to the actual historical-run endpoint because U4 legitimately adds independent history reads; its zero-generation assertions remain. Eight accepted U3 real-shell tests retain their original assertions, with only the new events response added to their synthetic transport.

Final verification before the timezone-only correction:

```text
pnpm test
  169 passed /23files /11.29seconds; exit0.
pnpm typecheck
  tsc --noEmit; exit0.
pnpm lint
  No ESLint warnings or errors; exit0.
pnpm exec prettier --check [all18 owned/touched TS/TSX paths]
  All matched files use Prettier style; exit0.
pnpm build
  compiled, types/lint/static generation/trace collection succeeded; exit0.
git diff --check
  clean; exit0.
```

After the final confirmed-timezone correction, reran the complete affected report surface rather than repeating unrelated frontend suites:

```text
pnpm test -- src/app/decision-report/decision-feedback-account-recovery.test.tsx src/app/decision-report/decision-report-account-recovery.test.tsx src/app/decision-report/decision-report-client.test.tsx
  40 passed /3files /6.17seconds; exit0 (all8 original U3 recovery cases retained).
pnpm typecheck
  tsc --noEmit; exit0.
pnpm exec prettier --check src/app/decision-report/decision-report-client.tsx src/app/decision-report/decision-feedback-account-recovery.test.tsx
  both formatted; exit0.
pnpm build
  compiled successfully3.4seconds; types/lint/static generation/traces passed; exit0.
git diff --check
  clean; exit0.
```

The only tool notices are the existing Next lint deprecation and stale Browserslist dataset. No dependency-update churn was introduced. Three intermediate hook dependency warnings were resolved with stable explicit captured-scope values; final lint/build are warning-free apart from those tool notices. No required check or infrastructure failure was silently skipped. No SQL/backend/browser suite was warranted for unchanged backend code; actual integrated browser/API gates remain below.

One scoped author self-review covered every changed production file, actual outbound JSON/producer fields, exact operation recovery, immutable projection/deadlines, independent state/exclusion semantics, visibility conditions, keyboard recovery, A3 wording and retained U3 assertions. The parent owns the single fresh independent combined review; self-review is not its substitute.

## Secret scan and remaining gates

The approved temporary Gitleaks8.30.1 executable was rehashed to `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` before use. Explicit staged redacted scans and the enabled precommit hook both passed with zero findings: initial implementation89347bytes, timezone correction1240bytes. Protected scan JSON files are `u4-staged.json` and `u4-timezone-staged.json` in `C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/`. The documentation commit receives its own staged scan, and actual final committed delta from exact accepted base through report HEAD receives a fresh redacted scan. Final counters/hash are appended only to the C report after the actual head exists. Ignored/untracked private payloads are never directory-scanned.

Actual D3 activation and authenticated HTTP/browser parity remain coordinator/Q1 gates: cookie/CORS/CSRF behavior against the integrated server, real two-page account switching, actual IntersectionObserver/keyboard/native link behavior, real ranker consumption of corrections/temporary exclusions, and integrated free generation with live quota. Existing producer fixture status markers were not relabeled. No actual efficacy, real Steam outcome, or M1/M2/private-release completion is claimed.

Known server expiry deadlines observed in this mounted report survive free run replacement. The event endpoint is run-specific; a newly opened different run does not expose unrelated prior-run expiry metadata. Freshness/current GET, focus/visibility/pageshow and existing reset checks remain the authority for such changes; this prefix introduces no new account-wide expiry endpoint or polling service. Browser integration should verify the complete across-navigation workflow before acceptance.

The blank study worksheet is ready for Q3 handoff. No participant invitation, completed private record or real-outcome claim is included. Original baseline and old worktrees remain preserved. Final source tree is committed and clean for review.


## U4-R1 original-author correction — 16 October 2026

The fresh combined review identified one Important/P2 lifecycle finding, U4-R1. It was reproduced before edits using the unchanged C reviewer test/config on clean reviewed `d7b95599ea5ea3369f7314a1cfc0f263277166ce`:1failed, current GET1/generation0,4.59seconds. The underlying correction PATCH succeeded but the editor’s mounted-UI guard suppressed the surviving report notification after a this-run dismissal removed that card. No backend or contract defect was assumed.

Correction code commit: **`bb171f698f0798676d075c8290492daab84404c2`**, directly after reviewed `d7b95599ea5ea3369f7314a1cfc0f263277166ce`. Original accepted task base remains `6c2f4819a562c282d552ea80a521296dfadc37bc`; selected checkout/branch remain unchanged. Only GameStateEditor, DecisionReportClient and the owned real-shell feedback recovery test changed in the code commit (98 additions/2 deletions). This appended report is a following documentation commit; final exact HEAD/scan attestation is supplied in C and the coordinator handoff for same-reviewer bounded closure.

The editor still awaits the real update helper and asserts its captured originating incarnation/epoch before cache or notification. Mounted-editor state updates remain guarded, while successful `onSaved` notification now occurs independently of card lifetime. DecisionReportClient has a separate mounted-owner guard on its existing correction callback, so a still-mounted report revalidates, while a report removed by navigation cannot issue obsolete reads/generation. Existing active-scope/checking fencing, pending-operation protection and exact retry behavior are unchanged. There is no new notification bus, API, DTO, backend event kind, ranking logic or schema. Exclusions continue independent revisioned state semantics.

Added four owned cases for the exact pending-not_for_me-PATCH → this-run dismissal → card/editor unmount → late successful PATCH sequence. RED on the reviewed implementation was2failed/10passed: surviving-report free invalidation and pending-paid-operation readback were missing. GREEN after the correction was12passed/1file. The four cases prove: surviving same-origin report receives exactly one current GET and one nonforced free generation; navigation away receives no late request; replacement account receives no A notification; and an unresolved paid failure permits correction readback without replacement generation, preserving disabled Refresh and the identical original paid Retry body. The actual AccountShell, report, cards, editor and sole transport run under synthetic producer-derived HTTP responses.

Final affected verification, all from the selected frontend:

```text
pnpm exec vitest run --config C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/u4-review/vitest.review.config.mts --reporter=dot
  Original unchanged reviewer reproduction:1passed/1file,4.53seconds,exit0.
pnpm test -- src/app/decision-report/decision-feedback-account-recovery.test.tsx src/app/decision-report/decision-report-account-recovery.test.tsx src/app/decision-report/decision-report-client.test.tsx src/components/game-state-editor.test.tsx src/components/exclusions-list.test.tsx
  47passed/5files,8.91seconds,exit0. Includes all8 unchanged accepted U3 real-shell recovery assertions.
pnpm typecheck
  tsc --noEmit,exit0.
pnpm exec eslint src/components/game-state-editor.tsx src/app/decision-report/decision-report-client.tsx src/app/decision-report/decision-feedback-account-recovery.test.tsx
  No warnings/errors,exit0.
pnpm exec prettier --check src/components/game-state-editor.tsx src/app/decision-report/decision-report-client.tsx src/app/decision-report/decision-feedback-account-recovery.test.tsx
  All matched files formatted,exit0.
git diff --check / git diff --cached --check
  Clean,exit0.
```

The original reviewer reproduction and the owned exact sequence both failed before the fix and passed afterward. No intermediate product check failure remained. The first read command accidentally prefixed frontend twice while already in that directory; it read no file, and did not affect the unchanged original reproduction, which ran and failed at its expected product assertion. The correct source files and complete C review/reproduction/config had already been read from their actual locations. No redundant full169-test suite/build, SQL/browser/provider run, helper, new reviewer or dependency work was performed for this two-file lifecycle change. Original actual HTTP/browser and other declined acceptance gates remain unchanged.

The approved Gitleaks8.30.1 binary was rehashed to `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Explicit redacted staged scan and enabled precommit hook both passed with zero findings over4569bytes. Protected report: `C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/u4-r1-staged.json`. The report commit receives its own staged scan; the exact two-commit correction delta is scanned after final HEAD exists, with actual counters/head supplied in C. No private payload directory scan or source substitution occurred. One scoped original-author correction self-review inspected the production diff and all four boundary assertions. Independent same-reviewer U4-R1 closure remains pending.
