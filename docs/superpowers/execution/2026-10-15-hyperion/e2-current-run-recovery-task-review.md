# E2 current-run recovery — independent task review

Date: 16 October 2026. Scope: E2 only, against its brief and the top E2 coordinator ruling, read before implementation evidence. This is not the final whole-branch or private-release review.

## Reviewed identity and evidence

- Accepted base: `860a023082ef6f9cea0c11eea10704da7b91221f`.
- Submitted final head: `08e13f8da22babad0584c55735f79b4985db8e06`; selected checkout: `X:/Projects/Hyperion-worktrees/current-run-recovery`.
- Read the supplied extended-context patch once. Its measured length is 38,877 bytes and its independently calculated SHA256 is `f56417375ead9daabb535bc777f646d07ba511edb62f22b5aed78927b2e6df0a`, matching the handoff. No Git rediscovery or unrelated branch review was performed.
- Read the author report, including the deliberately C-only final committed attestation. Its extra attestation is not a source/report discrepancy finding.
- Inspected unchanged seams only for concrete risks: `decision-api.ts` operation construction/execution for immutable request identity and joining; `api.ts` scope assertions and typed CSRF handling for rebind/retry risk; `account-shell.tsx` checking/lifetime behavior for retention versus remount; existing client read/action/cleanup paths and original shell cases for selection, paid-work, and stale-read interactions. The helper retains the frozen request and joins `op.pending`; transport retains one exact-body typed-CSRF retry; shell replacement changes the keyed account lifetime.

## Spec verdict

**PASS for the bounded E2 implementation scope.** No actionable spec-compliance finding was identified. Integration/browser acceptance remains open.

The production delta is confined to the report client. It retains recovery state per originating RunOperation, permits automatic recovery only for a current-view free operation after matching incarnation/epoch revalidation, and reuses the original helper/request. An unfinished recovery is joined. A second automatic execute attempt requires a failed first attempt classified as typed409/account_context_changed while the originating lifetime is checking; the stored attempt count survives repeated checks and caps automatic attempts at two. Generic recovery failures remain manual.

Successful resolution clears pending work before the follow-up current read and existing stale-signature deduplication can issue a free current-input update. The follow-up read preserves the selected scope/mode/context. A later deliberate action changes sequence and prevents the older recovery from continuing into its follow-up read. Paid work is excluded from automatic recovery, and existing pending-paid guards and explicit Retry remain. Historical views are excluded. Account/epoch assertions, existing cleanup, and keyed shell replacement prevent A-to-B or same-Steam reincarnation consumption. No backend, dependency, contract, content-policy, timer, or polling expansion appears in the patch.

## Strengths

- The fix addresses the actual pending/interrupted lifecycle rather than clearing uncertain requests or creating replacement identities prematurely.
- The recovery budget is associated with the operation itself, and the narrow typed-checking condition preserves the unchanged transport retry contract.
- Added tests exercise the real AccountShell and transport with controlled response ordering. They cover settled and uncertain originals, joining, second-focus overlap, exhaustion, exact body/incarnation and CSRF replay, later selections, account replacement/logout, history, source age, unavailable reads, and failed updates. The eight prior shell cases remain intact.
- The report distinguishes the earlier 189-test broad run from the final 25-case shell run after status409 narrowing and the extra network-failure test. It does not claim a final broad190 run or a browser pass.

## Prioritized actionable findings

None. No P0–P3 code or specification defect was established in this scoped review.

## CannotVerify — coordinator follow-up required

1. **Real-browser/common-head integration:** Q1's retained delayed-response/checking reproduction, final common-head matrix, actual HTTP/backend idempotency and quota results, and broader private-release gates are not proved by this review or the synthetic shell cases. Root must retain and close those gates on the accepted integrated source; no waiver or all-Q1/M2 pass follows.
2. **Execution attestations:** The reported final25 shell pass, earlier189 broad pass, final type/lint/format/build checks, clean final head/diff, runtime/lock provenance and zero-leak committed scan are author evidence. They were not independently rerun or reconstructed here, as directed. Root must retain the underlying producer evidence and ensure it matches the submitted/integrated source. No focused rerun was warranted by an unresolved concrete code doubt.
3. **Reported build notices:** The author discloses existing caniuse-lite age and next-lint deprecation notices. Their exact output and cross-task disposition were not independently inspected. Root should retain their nonblocking disposition separately from security/runtime and release qualification; this review does not convert warnings into independently verified clean output.

## Code-quality verdict

**PASS within E2 scope.** The small per-operation recovery record keeps promise retention, failure classification, and retry budget together without altering the shared transport. Existing sequence/account fences remain the authority for consuming results. Tests target meaningful ordering failures rather than merely mirroring the new branches. No product edits, index changes, branch mutations, helpers, or suite runs were performed by this reviewer; this review artifact is the only write.
