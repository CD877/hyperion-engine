# E2 current-run recovery — author report (16 October 2026)

## Selected source and scope

- Exact accepted base: `860a023082ef6f9cea0c11eea10704da7b91221f`.
- Selected checkout: `X:/Projects/Hyperion-worktrees/current-run-recovery`.
- Branch: `codex/hyperion-current-run-recovery`.
- Initial implementation: `ac42b83b1dc9d95490296a27b77889eb60e6afea`.
- Final implementation: `99053b9792570c17c7ebb045efae61a486f40990`.
- This report is a subsequent documentation commit; its exact clean final HEAD and committed scan are attested in the C copy and parent handoff.

Read the binding E2 brief, Q1 reproduction, coordinator seams, U3 report and U4 recovery requirements before changes. The authorized native Git fallback created the absence-checked branch/path at the exact clean accepted base. The default sandbox could not read X:, so commands used scoped escalation; no approval rejection occurred. Original `X:/Projects/Hyperion`, private-release, Q1, Q2 and other peer files/resources were not modified. No helper agents, backend/model/audit suite, SQL/provider, private corpus, browser factory, public push or external messages were used.

Production scope is only `frontend/src/app/decision-report/decision-report-client.tsx`. Tests extend its existing actual AccountShell regression file. Transport/helpers, backend, contracts, dependencies and locks are unchanged. Systematic debugging, test-first and verification-before-completion workflows were applied. Parent supplies independent review and closure; this author does not certify integration or M2.

## Root cause and final behavior

The original free operation remains in `pending` when AccountShell checking fences its completion. Revalidation made that operation manually retryable, while the current reader refused automatic free regeneration while any operation remained unresolved. A settled original201 therefore could leave a stale current report indefinitely.

On genuinely revalidated identical incarnation/epoch, the current view automatically resolves an interrupted free operation using its original RunOperation, exact ID/body and scope. It joins an existing in-flight operation or replays the saved operation through the unchanged helper/U1 transport. No blind pending clear or replacement ID occurs. Only successfully consumed resolution permits a current GET and the existing deduplicated free stale-input update. That GET preserves the latest applied selection. The same sequence/account checks prevent late recovery from overriding later actions or another account.

Repeated checking can also fence the automatic replay. U1 rejects response consumption with typed409/account_context_changed while checking, before an envelope can be retained. The client retains each recovery promise/result across rechecks and permits one additional recovery attempt only if that exact typed rejection was observed while the same originating incarnation/epoch was checking. Two automatic recovery operation attempts maximum per saved operation; the budget is not reset by repeated checking. Generic network/server failures do not receive this second allowance. A failed attempt or exhausted allowance retains issued content and explicit exact-operation Retry.

The existing U1 one typed csrf_failed retry remains unchanged inside each execute attempt. Thus recovery normally sends at most two POSTs, or at most four HTTP POST sends if both attempts independently receive the permitted CSRF rejection. Joining an existing promise sends none. The subsequent current-input update is a distinct free operation, normally one POST and at most two with its existing CSRF retry. These counts exclude the original pre-interruption operation. No path adds a forced request or paid quota spend.

Paid interruptions retain manual recovery and original pending-paid guards. Historical views never automatically generate. Invalidated lifetimes unmount/clear their existing state; cached results cannot rebind A to B, including same-Steam new incarnations. No poller, timer, source-age trigger or new scheduler was added. Immutable issued run content is still server-authored and unchanged.

## Deterministic evidence and failures

Tests render actual AccountShell and actual U1 transport, using sole producer fixtures with synthetic fetch outcomes. They do not replace the account hook or ship synthetic production clock/backend behavior.

1. Before production edits, the two new settled201/uncertain free-checking cases failed: expected exact resolution plus current update (three POSTs) but observed only the original POST. All eight original U3 recovery cases passed. RED: 2 failed /8 passed /14.09s.
2. Initial narrow fix passed those cases and 22 actual-shell cases, plus 187 frontend tests and build. A stale-signature test initially conflated a deliberately different returned server selection with unchanged inputs; its fixture was corrected to test the existing normal selection-adoption behavior separately from deduplication.
3. Author self-review caught the explicit second-focus overlap in Q1. A strengthened regression failed with Refresh still disabled after the automatic replay itself settled during checking (21 passed /1 failed). Retaining only its promise also failed because the unchanged U1 transport rejects that response before JSON consumption. This was not reported as a completed fix.
4. After the narrow typed-checking-only second-attempt change, the actual-shell cases passed. A retained cap test repeatedly fences both attempts and proves only original + two recovery POSTs, exact identical bodies/incarnations, visible Retry and no further POST on later focus. The second-focus successful case proves final stale-current free generation preserves Discover selection and removes stale status.
5. Final owned suite: 25 passed /1 file /9.79s, including all original8. Seventeen new cases cover settled/uncertain resolution, existing-promise join, applied selection, later action fencing, exact CSRF retry, generic failure exclusion, bounded repeated checking/focus, old source age, unavailable current reads, update failure, history, logout, A-to-B and same-Steam reincarnation.

## Runtime and commands

Process-only PATH prepended Q1's verified runtime directory:
`C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q1-node-22.23.3-20261016/node-v22.23.3-win-x64`.
Actual Node `v22.23.3`, executable SHA256 `9c9245166b4a8e182e0b797da9c20136117ff24368eaff1fec8343a123c8db0e`; actual pnpm `9.15.9`. Q1's official archive checksum proof is in the reproduction. No global runtime or peer modules changed.

From selected `frontend`, `pnpm install --frozen-lockfile --store-dir .cache/e2-pnpm-store` installed460 packages into task-owned modules/store. Accepted lock SHA256 `09358dedc4f6f3c80395fcc836d7d108cb1618722c4d28b3cef609931269c705`; package/lock Git diff empty.

Final relevant checks:

- `pnpm test`: 189 passed /23files /17.58s after bounded second-focus implementation. This preceded the final explicit status===409 narrowing and the additional generic-network-during-checking test; no claim of a full190 test rerun.
- `pnpm test -- src/app/decision-report/decision-report-account-recovery.test.tsx`: final25 passed /9.79s after that refinement. Broad prior189 includes U4 feedback/account and all existing transport/paid/history cases.
- `pnpm typecheck`: exit0 on final source.
- `pnpm lint`: exit0, no ESLint warnings/errors on final source.
- `pnpm exec prettier --check src/app/decision-report/decision-report-client.tsx src/app/decision-report/decision-report-account-recovery.test.tsx`: pass.
- `pnpm build`: final exit0, compilation/types/lint/all7 pages/traces complete; decision-report13.7kB, first load123kB. Existing caniuse-lite age and next-lint deprecation notices only. Build was repeated solely because the second-focus implementation changed after the first build.
- `git diff --check` and staged diff checks: clean. Reviewed complete production delta against the exact accepted base, including account/sequence fences, paid guards, failed-attempt classification, original operation identity and current-selection continuation.

## Actual secret scanning and remaining gates

Reverified Gitleaks8.30.1 executable at `C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe`, SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Process GITLEAKS_CONFIG/GITLEAKS_CONFIG_TOML were cleared. No baseline/allowlist/config was added.

Actual `gitleaks protect --staged --redact=100 --no-banner` and normal hooks passed both code commits. Actual `gitleaks detect --source . --log-opts='860a023082ef6f9cea0c11eea10704da7b91221f..HEAD' --redact=100 --no-banner --no-color` at implementation99053b9 scanned2commits/~20009bytes, exit0, zero leaks. The documentation commit receives its own staged and final committed-delta scan; final attestation follows in the C copy/handoff.

Required remaining gate: parent fresh combined independent review/scoped closure, integration, then Q1's retained real-browser diagnostic and final common-head full30-case matrix. No browser gate or prior reset500 classification is waived. These deterministic frontend checks do not prove actual browser HTTP, SQL quota or private-release readiness. No owned app process or datastore was started; only the isolated checkout, ignored task-owned dependencies/store/build cache remain.
