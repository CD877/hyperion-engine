# U2 profile/preferences prefix — fresh spec and quality review

Current verdict after bounded closure review, 16 October 2026: **PASS for the profile/preferences prefix at `a6f24fccaa3faa4ea842260080745d69a2cddfe8`.** Both Important (P2) findings and the Minor (P3) issue below are resolved. Full U2 and the private release are not accepted by this review.

## Bounded closure review — 16 October 2026

Reviewed only `0e49edcc727665ec4e45b6c663c52851f7e50e33..a6f24fccaa3faa4ea842260080745d69a2cddfe8` against the three original findings and prior conclusions. Fix code commit: `55d454adb6e10fee0c8f68c6d3a54777c04bd54e`; final report commit/HEAD: `a6f24fccaa3faa4ea842260080745d69a2cddfe8`. Independently verified the same selected repository root and `codex/hyperion-profile-experience` branch, clean working tree, exact HEAD, bounded diff, documentation-only final commit and passing range `git diff --check`. No selected source/index/branch changes, helpers, provider calls or broad suite reruns.

- **P2 unsupported saved facet — closed.** `frontend/src/components/preference-editor.tsx:311` merges latest-only unsupported facets into the retained draft on deliberate reapply. Existing unknown-key blocking then prevents Save. The new regression checks that the user's known-facet edit survives, the unsupported key blocks replacement, and only deliberate Reset facet overrides permits an empty map at the latest revision.
- **P2 persisted declaration adoption — closed.** `frontend/src/components/preference-editor.tsx:334` invokes `onPersisted(latest)` only after the captured-scope/current-view check. `frontend/src/app/dna/dna-client.tsx:103` adopts the saved values, invalidates older preference reads and refreshes profile evidence. Save uses the same adoption path, while write-specific `onSaved` remains exclusive to actual save success. The new DNA regression proves conflict → Reload updates the confirmed timezone and available-time evidence with one total PATCH, two profile reads, no saved-write announcement and no recommendation request.
- **P3 numeric timezone offset — closed.** `frontend/src/lib/preferences-api.ts:56` rejects leading signed offsets before Intl validation. New contract cases cover four offset spellings and preserve Europe/London, UTC and Etc/GMT+1; the component case retains the invalid draft, shows named-zone guidance and sends no PATCH.

Read the updated implementation report and every changed production/test line in this closure range. Reused supplied final verification: **23 focused tests / 4 files; 79 full frontend tests / 9 files; typecheck, lint, build, touched-file formatting and diff checks pass.** Supplied report-inclusive final-head Gitleaks scan: **131 commits, zero findings**; the committed addendum separately records the preceding 130-commit fix-code scan. These supplied results were not independently rerun or promoted to backend/browser acceptance. The focused regressions directly address the original scenarios; no new concern requiring extra execution was found in this bounded diff.

**No unresolved findings in this scoped review. Ready to integrate this prefix.** D5 privacy controls, full-U2 acceptance, real persisted backend/browser journeys, two-page account switching and final release gates remain deferred exactly as listed below. The original review and findings are retained as an audit trail; their statuses are closed by this section.

## Reviewed identity and scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/profile-experience`.
- Branch: `codex/hyperion-profile-experience`.
- Base: `1d999bec5cbdc1ccbec7c91ab16885a7b8211d67`.
- Code: `dbc1a1b61cea706979911c06b08d203fa03d9a19`.
- Report/final HEAD: `0e49edcc727665ec4e45b6c663c52851f7e50e33`.
- Verified repository root, branch, exact HEAD, clean status, code diff and report-only final commit. The selected source, index, HEAD and branch were not changed.

Read the actual selected `CLAUDE.md`, U2 brief, execution amendments A1–A9, account-context amendment A10, coordinator seam decisions, experience plan through the preceding U1 interfaces and U2 task, implementation report, every changed source/test file, canonical producer fixtures and relevant actual producer/transport/account-shell source. Used the requesting-code-review reviewer template. Review scope is the profile/preferences prefix; no helpers, live APIs, providers, database provisioning or review expansion.

## Strengths

- Replaces the demo fallback and scalar personality/session claims with the canonical R1 evidence envelope. Preserves observed/declared/inferred/unknown distinctions, provenance, nullable coverage, real dates and inference limitations. The existing card has one actual-profile consumer; no demo-card caller remains.
- Uses the exact 21 producer facets with a source parity regression, complete replacement payloads, bounded finite weights, explicit timezone/time declarations and a truly neutral empty override map. Existing arbitrary valid weights survive ordinary editing.
- Save failures retain the draft; ordinary revision conflict requires an explicit reapply or reload and a separate Save. No recommendation generation or paid refresh is triggered.
- New helpers require explicit originating account scope. View loads have cancellation/consumption guards, draft scope is keyed by incarnation/epoch, checking disables actions, and successful saves invalidate older preference reads. The focused tests cover the supplied A/B and same-account races.

## Original Important findings — closed by the bounded review above

### P2 — Reapply can discard a newly discovered unsupported saved facet

File: `X:/Projects/Hyperion-worktrees/profile-experience/frontend/src/components/preference-editor.tsx:310` (related lines 127–130, 173 and 343).

Scenario: the draft starts at revision 3 with only known facets. Another app version saves revision 4 containing an additional `future_facet`. The old draft's save conflicts; `readLatest()` accepts and displays revision 4 including the unknown key. Clicking **Reapply my draft to revision 4** changes `base` only, clears the conflict, and leaves `weights` without that key. The unknown-key safeguard checks only `weights`, so Save is enabled and the next full replacement silently omits the unsupported saved override. Although the generic conflict copy says a full draft replaces saved values, this bypasses the specific policy that unsupported keys block saving until an updated app or deliberate reset; the user never performs that reset.

Fix: retain/block unsupported keys discovered in the latest saved state across reapply, or require the same explicit reset decision before permitting their removal. Add the conflict regression with a latest-only unknown facet, asserting that reapply cannot produce a replacement that drops it without the deliberate reset.

### P2 — Deliberate reload leaves the evidence view on old persisted declarations

File: `X:/Projects/Hyperion-worktrees/profile-experience/frontend/src/components/preference-editor.tsx:323` (consumer: `frontend/src/app/dna/dna-client.tsx:92` and 103–108).

Scenario: the DNA page loaded an unconfirmed timezone (or Europe/London). Another tab saves a different timezone and/or available-time declaration. After a revision conflict, **Reload saved preferences** sets the editor's `base` and draft to the latest persisted values but never invokes `onPersisted` or refreshes the evidence. The editor now shows the new saved declaration/revision while `DnaClient.preferences` still supplies the old timezone to the profile; it can continue saying “Timezone not confirmed” or formatting in the wrong confirmed zone. The evidence can also retain the prior available-time declaration without a stale-corrections warning. A successful Save already has the necessary propagation, but deliberately adopting the server's saved state does not.

Fix: propagate an accepted reload to the parent and refresh/invalidate the evidence under the same captured scope, without issuing another PATCH or recommendation refresh. Prefer a callback that describes adoption of persisted preferences rather than claiming a new write. Add a DNA integration regression for conflict → changed saved timezone/declaration → Reload, checking the presentation updates while PATCH count stays one.

## Original Minor finding — closed by the bounded review above

### P3 — Intl acceptance is broader than the backend IANA timezone contract

File: `X:/Projects/Hyperion-worktrees/profile-experience/frontend/src/lib/preferences-api.ts:58`.

The local validator treats any value accepted by `Intl.DateTimeFormat` as an IANA name. A focused probe in this checkout's frontend runtime confirmed `+01:00` is accepted and retained as `+01:00`. The producer uses `ZoneInfo(value)`, which requires a named database key and rejects that offset form. The client therefore sends an invalid declaration and renders the generic ApiError save/connection message instead of its valid-IANA guidance. The server prevents persistence, so this is a recoverable validation/copy defect rather than bad stored data.

Fix: reject numeric UTC-offset forms in the named-zone validator and/or translate the backend timezone validation response into actionable timezone guidance. Add a focused offset rejection regression alongside the valid Europe/London and UTC cases.

## Evidence and limitations

Reused the supplied author evidence rather than rerunning broad suites: focused **19 tests / 4 files**, full frontend **75 tests / 9 files**, typecheck, lint, optimized build, touched-file Prettier and diff checks passed. Supplied final-head Gitleaks evidence is **129 commits, zero findings**; the committed report separately records the preceding 128-commit code-head scan. These remain supplied execution results, not independently rerun browser/backend proof.

This review independently checked `git diff --check` for the exact base/final range and clean status. The additional runtime check was limited to the concrete Intl validation concern above. The first `pnpm exec` probe was issued from repository root and failed because it has no package manifest; it was rerun from `frontend` and succeeded. No extra suite was run and no test pass is inferred from source inspection. The two Important findings are deterministic source/control-flow findings; the current focused tests do not cover these conflict variants.

## Declined to judge / future boundaries

- D5 export/delete controls, retention copy and post-erasure state: explicitly deferred, with no production placeholders in this prefix. Full U2 remains incomplete.
- A2 end-to-end blocked-sync/zero-history journey: U1 already links blocked/limited users to `/dna#preferences`; this prefix supplies a real editor, empty-evidence guidance and explicit skip/explore links. The canonical decision scope/run behavior and real neutral-fallback journey require later U3/D3/Q1 integration; the existing link is not proof of that journey.
- Real persisted backend/browser interaction, isolated two-page account switching, provider/Steam behavior and release verification: Q1/Q3 work, not established by simulated HTTP component tests or this read-only review.
- Broader generic preference taxonomy: A2 requires it before M4; the coordinator explicitly permits the frozen 21-facet vocabulary for this prefix. No endpoint was invented.
- Baseline exclusions/legacy decision consumers outside the changed prefix: remain existing separately owned surfaces; no approval of their full A10 migration or decision behavior is implied.

Original assessment before closure: with the two Important fixes and focused regressions, followed by bounded review. That bounded review is complete; the current prefix verdict is **PASS**, with the deferred gates above retained.
