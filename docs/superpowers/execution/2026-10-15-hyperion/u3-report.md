# U3 saved-decision frontend report — 16 October 2026

The first independent review found two P2 issues. The original-author fixes below are ready for the same reviewer's scoped closure before exact integration. This is the frontend implementation prefix authorized against accepted RunEnvelope and frozen routes. Actual D3 HTTP/producer-error-fixture parity and integrated browser acceptance remain mandatory; full U3/M1/M2/private-release acceptance is not claimed.

## Selected checkout and ownership

- Checkout: `X:/Projects/Hyperion-worktrees/saved-decision-ui`.
- Branch: `codex/hyperion-saved-decision-ui`.
- Exact accepted base: `e700e588ff0b734db88627f80a1fa26e9797587e`.
- Exact implementation commit: `99b0294b88410c1457ccd9af08d2fe5b5af9785a`.
- This report is a subsequent documentation commit. Its final hash and post-documentation committed scan result are supplied in the parent handoff.
- Inspected the requested path/branch first; neither existed. The authorized Git worktree fallback created it at the exact reviewed base. No reset, force operation, original checkout change or untracked-file cleanup occurred.
- Original `X:/Projects/Hyperion` still has HEAD `94e5559f1c0a45e275d0f92435c24511aa4da71a`, with validation-log.md and the existing untracked plan/spec/review files preserved.

Only sixteen frontend source/test files changed in the implementation. No backend producer, ranking, score, policy, worker, service, provider, package manifest or lockfile changed. Privacy remains U2's later scope; attributable feedback remains U4's scope. No helper agents, live SQL/provider work, credentials, private library payloads, publication or push were used.

Read the current C U3 brief/coordinator seams, execution amendments and A10 account-context contract/review; accepted R4 report/task review, actual private_api_contract.py, producer fixture/contracts-index, D3 activation preparation and selected CLAUDE.md. The October amendments supersede old CLAUDE behavior/confidence/ranking guidance. Applied isolated-worktree, test-driven-development, systematic-debugging and verification-before-completion skills. Parent supplies independent review; this lane did not spawn a reviewer.

## Implemented behavior

`/decision-report` is the canonical current/history surface. `/recommend` redirects there, preserving only a validated run UUID. Canonical server-page query handling keys the client by current/history identity. Historical retrieval uses GET and shows saved mode, scope, context, versions, evidence and date. It never generates on mount/focus/correction; deliberate Use current profile sends a free POST with the historical selection and returns to current view.

Current mount, navigation back, focus, pageshow, visibility resume and the server quota-reset boundary revalidate through GET. Only exact404/no_saved_run causes initial free creation. Genuine freshness mismatch causes one deduplicated free regeneration per observed saved-version/reason/selection/UTC-day signature. Source-age notes with matches_current_inputs=true cause no regeneration. No saved-run sorting by created_at replaces the returned server current pointer. Failed generation preserves cards and labels a retained report when its scope/context/mode differs from the requested selection.

Default scope is My library; Discover and Either require deliberate selection. Scope participates in requests, dedup identity and saved/history presentation. Modes are secondary controls with the literal Similar games / Shared interests / Recent games labels. Social/discovery edits stage until Apply context. Time/energy appear only as secondary recorded preferences and explicit unavailable-fit limitations; no active unavailable time/energy filter is shown. Returned assessed/not_assessed/conflict reasons remain visible, with deliberate change-context/explore-anyway choices for conflicts.

Cards render the supplied lead and up to two supplied alternatives without client scoring or padding. Additional candidates retain producer order in optional details capped at12 per group; featured items are not duplicated. Unknown membership remains unknown, distinct from absence in the imported library. Cards carry immutable run/impression IDs. Source coverage is nullable and explicitly describes evidence availability rather than enjoyment probability. The server-authored why/risk/support fields are used; old ranking/confidence chips and retained legacy match/fit percentages are removed. Steam actions use fixed HTTPS app URLs derived only from positive safe numeric IDs, say Check on Steam, and have useful broken-cover fallback.

Live quota and freshness remain envelope siblings outside immutable run content. Every successful read/replay/generation applies its live quota; typed429 applies quota/reset/retry seconds while preserving the saved run. No browser-local midnight counters or upgrade claim are invented. Failure retains exact-operation Retry, including through focus revalidation.

`DecisionCardProps.onInputsChanged` is passed by the canonical client for U4 to use after a successful state/dismissal mutation. It performs current GET/free invalidation regeneration, or historical GET without generation. Its closure captures the originating render scope, so an old A callback cannot rebind to B. U4 attaches feedback to persisted identities; U3 does not submit legacy client score/rank/reason feedback.

## Consumer contracts and identity

`decision-api.ts` mirrors the actual producer RunEnvelope/RunOut/ItemOut/ContextAssessment/RunCreate fields. It validates saved identities, all four context fields, actual enums, bounded item/projection arrays, linked immutable item content and live metadata. Equivalent JSON object key ordering is accepted. The production module does not import test fixtures or create a backend endpoint/stub.

Ruling: the brief's old unscoped signatures are superseded by A10 and accepted U1/U2 transport. Actual helpers are `getCurrentRun(scope, signal?)`, `getRun(runId, scope, signal?)`, and `createRun(request, scope, signal?)`; all require explicit originating-view `{accountIncarnation, epoch}` before asynchronous work. Cost if wrong: a small consumer-call adjustment; no identity rebinding or new authoritative body identity.

`runOperation(selection, scope, intent, forceRefresh=false)` freezes the request and its context/scope. Its module map keys incarnation/epoch, scope, mode, normalized four-field context, force flag and intent. Initial/invalidated intent shares concurrent work; a changed payload/action has a new request ID. The exact immutable body/ID survives uncertain network Retry and the existing one permitted typed CSRF retry. `executeRunOperation` refuses a different scope. Session invalidation/logout clears operations; a changed scope clears prior map entries before a new operation. U1's assertion guards remain before send, after token work, retry and JSON consumption. Component sequence/abort/account checks prevent late GET/POST replacing a newer selection. The client sends no authoritative Steam ID or incarnation in run bodies.

`api.ts` changes are limited to validated typed quota/retry and frozen no-eligible error metadata parsing. Existing U1 retry/invalidation behavior and U2 APIs remain intact. Frozen no_eligible_candidates scope/reason_code/reason/suggested_scope is a consumer of the coordinator ruling, not a second backend producer. Its empty-library test uses a synthetic error example matching that ruling because D3 has not yet published the actual typed error fixture. Existing RunEnvelope and quota/error tests clone the actual sole producer fixture, with synthetic overrides for cases. Final parity must replace/check that no-eligible example against D3's published fixture. Empty or unknown library never silently switches to shopping; a suggested scope is an explicit button.

## Verification and self-review

From the selected frontend cwd, `pnpm install --offline --frozen-lockfile` reused all458 packages, downloaded0 and changed neither package nor lockfile. Baseline `pnpm test` passed79 tests/9files.

RED evidence includes missing run transport/context modules, incompatible legacy card fields, old duplicate route behavior, missing typed429 metadata, old score/fit percentages, JSON-order rejection, stale U4 callback rebinding, lost uncertain Retry on focus and misleading retained-scope presentation. Test setup problems were corrected separately: Response instances must not be reused after body consumption; historical draft effect assertions require waitFor; deferred React responses use act. Route RED initially exposed that the old client component cannot satisfy the new server redirect boundary. These failures were not reported as passing verification.

Self-review inspected every owned production diff for session intent, live/immutable separation, free/forced paths, source age, saved projections, error preservation and history. The callback/focus/retained-selection issues above received failing regressions before their fixes. No unresolved scoped correctness finding was retained; independent review remains required.

Final commands/results on the implementation:

```text
pnpm test
  104 passed /13files /8.87s; no failures, skips or test warnings.
pnpm typecheck
  exit0.
pnpm lint
  No ESLint warnings or errors.
pnpm exec prettier --check <all16 touched .ts/.tsx paths>
  All matched files use Prettier code style.
pnpm build
  exit0; optimized build, types/lint, page generation and traces passed.
  /decision-report dynamic116KB first-load JS;
  /recommend redirect dynamic102KB first-load JS.
git diff --check; git diff --cached --check;
git diff e700e588ff0b734db88627f80a1fa26e9797587e..HEAD --check
  clean.
```

The build notes existing six-month-old caniuse-lite data; lint prints the Next15 next-lint deprecation notice. No dependency/framework update was made for those notices. Full affected frontend checks were not repeated after passing without a new concern. Backend suites were outside this frontend-only mutation scope and were not run.

Tests exercise actual U1 transport under synthetic fetch responses cloned from the producer fixture: current reuse, exact missing-current creation, StrictMode once, unrelated GET failures, scope/context/mode/free/forced request bodies, stale inputs/no-loop/source age, navigation correction, older-created replay-current pointer, live history/next-day quota,429, exact network/CSRF retry, expired/replaced accounts, late GET/POST, history isolation, no candidates/fewer picks, ownership/coverage/cover URLs, producer alternatives, legacy convergence and U4 correction closure binding. The real card remains rendered in seam tests; a wrapper observes its callback boundary only. No mock endpoint was shipped.

Official Gitleaks8.30.1 executable reverified at the C preflight path, SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Process GITLEAKS overrides were cleared; no added baseline/config/allowlist. Actual staged protect plus the normal pre-commit hook each scanned71003B with0findings. Actual committed detect at99b0294 scanned256commits/~6.30MB with0findings. Fully redacted JSON reports remain ignored in `.cache/u3`; the documentation commit gets its own staged/final committed scans. Scanner PATH was process-local only.

## Required remaining integration

D3 must publish/activate the actual frozen run routes and NoEligibleCandidates409 producer fixture after D5, then U3 must verify real producer parity and the actual authenticated browser journey. Final checks include two-tab/reload account/selection races, actual free corrections/current pointer behavior, retained historical content with live quota, source-age/no-loop behavior, UTC reset, real429 and deliberately chosen empty/unknown scope correction. Unit synthetic fetch tests and a successful Next build do not prove those HTTP/browser gates or visual acceptance.

U4 feedback and U2 post-D5 privacy work remain separate. No full U3/M1/M2 or private-release completion claim follows from this report. No raw frozen corpus/private profile data is needed for this frontend review.


## Original-author review fix — U3-R1 / U3-R2

Supersedes the pre-review completion/check figures above. Exact unchanged accepted base remains `e700e588ff0b734db88627f80a1fa26e9797587e`. Fix work started from the requested clean reviewed HEAD `661e644f5a6fae9504af1e93796d9e26e0990336`, without adopting any other branch/dependency. Exact fix commit: `b23078b40277bc2274d7e3d571014268abfd872f`. This report update is a separate documentation commit; its exact final HEAD and final committed scan are supplied in the handoff. Original source checkout remains unchanged.

Read the full C u3-task-review.md and retained ignored sanitized real-shell reproductions before changing code. Applied receiving-code-review and the existing test-first/debugging/verification process. Both findings were verified. The original fixed-hook tests omitted AccountShell's checking transition, which is why they did not catch these behaviors. No helper or new broad reviewer was spawned; the parent will request scoped closure from the same reviewer.

U3-R1 fixed: a current GET accepts its latest run/quota/freshness but cannot adopt saved controls over an unresolved applied local operation. Scope, social context and mode remain the applied values, the retained-report warning stays accurate, and Retry retains its original exact JSON body/ID. With no unresolved operation, a genuine returned server current selection still adopts normally.

U3-R2 fixed: effect cleanup records the actual interrupted operation while retaining sequence/abort fences and hiding during checking. On confirmed identical incarnation and epoch, that same operation becomes reachable through Retry, even if its old catch or success was intentionally discarded by the checking fence. Its original body/ID/scope is replayed; no action is rebound to ambient identity. Refresh cannot create another paid ID while an operation is unresolved, and other selection controls cannot replace an uncertain paid operation before it is resolved. Different scope clears/discards old recovery state; old responses remain fenced. A definitive quota429 stays distinct from an interrupted/uncertain request, so free corrections remain available after a subsequent account check. Successful exact retry clears the recovery state and unlocks normal actions. Pending operations also prevent a new initial create if a revalidation GET reports404.

No transport seam or U1 auth change was needed. Production edits are limited to DecisionReportClient; the only new source file is its owned real-shell recovery test. No backend, provider, framework, package/lockfile, U4/privacy or other product scope changed. The ignored reviewer artifact/config were run as evidence and not committed.

Owned test `decision-report-account-recovery.test.tsx` uses the actual AccountShell, actual U1 transport and sole producer run/quota fixtures with synthetic fetch responses. Initial RED: five failing assertions out of seven cases, reproducing scope/context/mode reset and missing Retry for failed or successful-but-fenced POST during checking. Two already-correct boundary cases passed: replaced-account response fencing and genuine current selection adoption. An additional meaningful quota429/free-edit test then failed against an overbroad recovery lock, and the final fix tracks actual interruption separately. Final owned eight cases all pass. Tests assert exact request JSON and incarnation across retry, no extra paid send while unresolved, live quota refresh, new operation ID/assertion only for a deliberately new account action, and no late old-account replacement.

Final verification from the same selected frontend cwd:

```text
pnpm test -- src/app/decision-report/decision-report-account-recovery.test.tsx
  src/app/decision-report/decision-report-client.test.tsx
  32 passed /2files /4.45s.
pnpm test
  112 passed /14files /7.61s; no failures, skips or test warnings.
pnpm typecheck
  exit0.
pnpm lint
  No ESLint warnings or errors.
pnpm exec prettier --check src/app/decision-report/decision-report-client.tsx
  src/app/decision-report/decision-report-account-recovery.test.tsx
  All matched files use Prettier code style.
pnpm build
  exit0; optimized build, types/lint, page generation and traces passed.
pnpm exec vitest run --config .cache/u3-review/vitest.review.config.ts --reporter=dot
  2 passed /1file /2.82s: both original independent reviewer reproductions.
git diff --check; git diff --cached --check
  clean.
```

The full suite includes the preserved history/source-age/StrictMode/free/forced/quota/stale-U4-callback invariants. The two reviewer tests were additionally confirmed after the final production fix, not substituted for owned regression tests. Existing Next lint-deprecation and caniuse-lite-age notices remain informational; no dependency update was made. No broad suite was repeated after passing absent a new change/concern.

Gitleaks executable SHA256 was reverified as `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Actual fix staged protect plus normal pre-commit each scanned12473B with0findings; committed-code detect atb23078b scanned262commits/~6.47MB with0findings. Process GITLEAKS overrides were cleared and PATH modification was process-local. Redacted scan results stay ignored in .cache/u3/review-fix-*.json. This report commit receives staged/pre-commit and final committed scans as well.

Pending: same reviewer's scoped R1/R2 closure, then exact integration; actual D3 typed error-fixture/routes parity and authenticated HTTP/browser/two-tab acceptance remain the existing required gates. This fix does not claim full U3/M1/M2/private-release acceptance.
