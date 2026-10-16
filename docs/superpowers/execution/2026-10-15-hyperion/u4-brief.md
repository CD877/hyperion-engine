# Hyperion u4 implementation brief

Prepared only: dispatch supplies the actual reviewed base SHA, worktree and cleared dependencies. Do not choose another checkout or start dependent work prematurely. User authorized full delegated private-release development and routine reversible checks without approval stops. Read approved design and execution-amendments.md; A1-A9 override conflicting older section text.

Implement honest intention versus actual self-report, dismissal scopes and state corrections using reviewed D2/D4. U3 must hand decision-card ownership before edits. A3 distinguish known-before-action, actual choice/no-choice/deferred/no-opportunity and later tried/enjoyed/return as study evidence; no click becomes an outcome, unknown followup stays unknown. A5 not_for_me visibly updates current affinity via server correction/regeneration. Preserve run/impression attribution and account generation across retries/tabs. No external study invitations or messages. Complete touched baseline formatting failures.

Consume actual sole-producer typed contracts and docs/contracts/fixtures/private-api-v1.json; no divergent DTOs. No helpers/subagents, unrelated refactors, raw-data commits, public publication, provider provisioning, or live-data tests. Use meaningful focused tests and one self-review; commit only owned changes. Write full report with commands/results/exact base/head/contract changes/limitations at docs/superpowers/execution/2026-10-15-hyperion/u4-report.md. Parent supplies independent scoped review and integration.

## Binding global constraints

- Source checkout is `X:\Projects\Hyperion`, baseline `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Reconcile a newer selected head before execution; never silently switch to another checkout.
- Preserve the existing untracked `validation-log.md` and any later user changes. No implicit resets, force pushes or production-data cleanup.
- Private Steam-first release; public ingress, payments, marketing email and B2B export remain separately gated.
- Keep the existing application/database stack and lockfiles. No additional broker, service split or frontend state framework.
- Identity comes from the server session. Mutations require CSRF. Steam IDs are strings over HTTP; `/me.account_incarnation` projects the internal `User.auth_generation` UUID. Fence sessions, jobs, in-flight runs and frontend caches by that account lifetime. Client score, rank, reason, user ID and observation source are never authoritative.
- Unknown values remain unknown. No invented session duration, inactivity-as-dislike, half-HLTB-as-completion, or score-as-confidence.
- All recommendation surfaces share candidate policy, preference/state inputs, ranking and evidence generation.
- First implementation work freezes contracts and baseline evidence. Production migrations have one owner and run only through an explicit command.
- Test databases are isolated and disposable. Required SQL tests must fail on infrastructure/setup/assertion errors; they must never silently skip.
- No private library, credential, raw personal export or model secret is committed to Git or sent to a reviewer unnecessarily.
- Product code and code fixes are delegated to subagents. Parent owns task readiness, contract decisions, integration and verification records.
- Four total agent slots: parent plus at most three children. Use focused briefs and bounded review; no worker spawns helpers or duplicate reviewers.


## Exact approved task section

## U4 — Honest intent, reported outcomes and library corrections

**Files**
- Modify: `frontend/src/components/decision-card.tsx` and `frontend/src/app/decision-report/decision-report-client.tsx` (serial integration after U3); `frontend/src/components/exclusions-list.tsx`; update `frontend/src/components/decision-card.test.tsx`.
- Create: `frontend/src/lib/feedback-api.ts`; `frontend/src/lib/game-state-api.ts`; `frontend/src/components/decision-feedback.tsx`; `frontend/src/components/game-state-editor.tsx`; `frontend/src/components/reported-outcome.tsx`.
- Test: `frontend/src/components/decision-feedback.test.tsx`; `frontend/src/components/game-state-editor.test.tsx`; `frontend/src/lib/feedback-api.test.ts`.

**Interfaces**
- Consumes D4 `POST /recommend/runs/{run_id}/events {event_id,impression_id,kind,note?,reason?,scope?}`; strict server-bound impression identity; D2 `GET/PATCH /library/games/{app_id}/state` revision/state contract. `reason` and `scope` are valid only for `dismissed`. Reason is `not_tonight|not_interested|wrong_subgenre|wrong_combat_style|too_old|already_known|already_played_elsewhere|other|null`; scope is `this_run|until_tomorrow`, default `this_run`.
- Event kinds: `intended_play`, `intended_buy`, `intended_wishlist`, `started_reported`, `enjoyed_reported`, `returned_reported`, `bought_reported`, `wishlisted_reported`, `dismissed`, `why_opened`, `store_opened`, `impression_visible`. No client score, displayed ranking explanation, rank or verdict; the optional dismissal reason is a distinct bounded user declaration.
- `GET /recommend/runs/{run_id}/events` returns caller-owned persisted events including dismissal reason/scope/expiry; the immutable run itself never changes its original lead. U4 composes run+event history to derive the current visible subset on reload. Cross-user event read returns 404. The actual shared fixture `.event_examples` is a D4-owned array; consume its examples and sole producer schemas rather than assuming named object properties from older drafting.
- D2 state: `status:unknown|unplayed|playing|paused|completed|dropped|played_elsewhere`, independent `excluded:boolean`, `enjoyment:enjoyed|not_for_me|null`, `revision:number`, `source:user_report`, optional note/platform metadata. No duplicate `played_elsewhere` boolean or `want_to_play` state: wanting to play is an intent event. PATCH includes `expected_revision`; 409 keeps local draft. Dropped/paused never automatically imply dislike.
- Produces `submitRunEvent(runId,payload):Promise<EventReceipt>`, `fetchRunEvents(runId):Promise<RunEvent[]>` with stable event ID replay; `getGameState(appId)` and `updateGameState(appId,input)`; feedback takes `{runId,impressionId,appId,ownership,onDismiss}` and does not receive mutable ranking internals. `onDismiss(impressionId:string,scope:'this_run'|'until_tomorrow'):void` updates the canonical client view only after the server receipt; the parent promotes from the original saved items or requests a free nonforced run for the temporary exclusion.

- [ ] Write failing behavior tests for “Playing tonight” recording only intent, later “I started it” recording reported start, wishlist intent clearly internal, unavailable external action, duplicate click/network retry, two independent outcomes and a corrected exclusion. Include dismissal without negative enjoyment.

```tsx
it("does not turn a plan to play into a play outcome", async () => {
  render(<DecisionFeedback runId={RUN_ID} impressionId={IMPRESSION_ID} appId={730} ownership="owned" />);
  await userEvent.click(screen.getByRole("button", { name: "Playing tonight" }));
  expect(submitRunEventMock).toHaveBeenCalledWith(RUN_ID, expect.objectContaining({
    impression_id: IMPRESSION_ID, kind: "intended_play",
  }));
  expect(submitRunEventMock.mock.calls.flat().some(value =>
    typeof value === "object" && value?.kind === "started_reported")).toBe(false);
  expect(await screen.findByText(/plan saved.*tell us after/i)).toBeVisible();
});
```

- [ ] Run red: `pnpm test -- src/components/decision-feedback.test.tsx src/components/game-state-editor.test.tsx src/lib/feedback-api.test.ts src/components/decision-card.test.tsx`.
- [ ] Add clear intent actions and separate optional outcome section: “I started it”, “I enjoyed it”, “I came back”, “I bought it”, “I added it to my Steam wishlist”. “Save wishlist plan” confirms “Saved in Hyperion. Your Steam wishlist has not changed.” Provide separate “View on Steam” link. Only confirmed server receipt shows saved; errors preserve the same event ID for retry. Allow a later outcome after intent, unlike the current single-submitted-action lockout. Never auto-fill outcomes from clicks, installation, elapsed time or sync playtime deltas.
- [ ] Add game-state editor to card details and exclusions view. Explicit exclusion removes a game from future runs, not historical impressions. Separate completed/dropped/enjoyed from exclusions; already played elsewhere offers a correction without inventing playtime. Surface revision conflict with reload/reapply and keep draft, as in U2.
- [ ] For “Not for me tonight”, offer optional reason and an explicit “Just this list / Until tomorrow” scope. Default this run hides the item from the current view and promotes the next saved eligible item without rewriting the original run/impressions, requesting fresh ranking or spending quota. Until tomorrow shows the server expiry at next midnight in confirmed timezone (UTC fallback), invalidates the free version key and excludes only this app until expiry; one dismissal never changes a genre weight. Offer separate explicit permanent game exclusion/facet correction controls. Tests assert `reason`/`scope` are absent on non-dismissal events, correct across DST/unknown timezone and respected after reload according to D4's view projection.
- [ ] Emit `why_opened` and `store_opened` only on those actions. `impression_visible` fires once when at least half the card is visible for one second using IntersectionObserver; cancel timer if hidden/unmounted. The event is client observation, not proof that a human read it. No server-delivery event is represented as viewed. Disabled/reduced-motion/keyboard behavior remains usable; store link opens even if telemetry fails, with telemetry error nonblocking and retry bounded.
- [ ] Run green and type/lint. Review actual outbound JSON for the absence of score/displayed-ranking-explanation/rank and compare copy against persisted event semantics. Dismissal reason/scope remain permitted only for the dismissed event.

**Acceptance:** Intent, actual user-reported start/return/enjoyment and internal vs Steam actions are distinguishable in both UI and storage. Duplicate network delivery creates one event and independent later outcomes remain possible.

**Rollback:** Hide event controls if needed while retaining history and state corrections. Never remap legacy ambiguous `played`/`wishlisted` rows into verified outcomes; label them legacy/ambiguous in analysis.



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.

A10 is binding: read C execution/account-context-contract.md and account-context-review.md. D1b owns expected-incarnation/CSRF helpers, D2-D5 use strict new private dependencies, U1 transport captures originating-view scope, U2-U4 pass it, Q1 verifies two-page account switching, and Q2/Q3 document the limited legacy compatibility. New privacy endpoints never permit missing account context. Do not auto-rebind an old action after re-bootstrap.

