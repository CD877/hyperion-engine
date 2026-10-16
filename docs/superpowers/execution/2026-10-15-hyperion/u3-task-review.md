# U3 frontend prefix independent spec/quality review

Review date: 16 October 2026. Initial result: changes required — two P2 findings. **Scoped closure: PASS at `8ce65b568832d3290499463b558615db8a55e3d9`; U3-R1 and U3-R2 closed**, with no remaining finding in the correction scope. This is one fresh independent review plus same-reviewer scoped closure of the authorized frontend prefix, not full U3/M1/M2 or private-release acceptance.

Selected checkout: `X:/Projects/Hyperion-worktrees/saved-decision-ui`, branch `codex/hyperion-saved-decision-ui`. Exact reviewed head: `661e644f5a6fae9504af1e93796d9e26e0990336`; implementation: `99b0294b88410c1457ccd9af08d2fe5b5af9785a`; base: `e700e588ff0b734db88627f80a1fa26e9797587e`. HEAD and clean tracked working tree independently checked before/after review. No product source, backend, manifest or lockfile was edited. Two synthetic reviewer tests and their config are retained only in ignored `frontend/.cache/u3-review/` for original-author reproduction/closure.

## Findings

### U3-R1 — P2: Preserve the unresolved applied selection during focus GET

Location: `frontend/src/app/decision-report/decision-report-client.tsx:110-117`.

After an applied scope/context/mode POST fails, `pending.current` correctly retains the exact operation. A subsequent focus GET nevertheless overwrites `selected.current` and `selection` with the previous current run: the revision guard only detects selections changed *during that GET*. The unresolved selection was applied before the GET started, so it passes that guard. This silently resets the controls, removes the retained-report selection warning, and makes a subsequent Apply/Refresh use the old selection, while Retry still targets the different pending payload. It contradicts the approved selection-preservation rule and the report's retained-selection claim.

Deterministic reproduction using the actual AccountShell, DecisionReportClient and U1 transport with sanitized producer-fixture responses:

1. Bootstrap the synthetic account and GET the saved library run.
2. Choose Discover; fail that POST with a network TypeError. The controls correctly show Discover and old library cards remain.
3. Fire window focus; let the real AccountShell complete its same-account `/me` check and GET current return the unchanged library run.
4. Expected Choose from = `discovery`; actual = `library`.

Focused test: `frontend/.cache/u3-review/review.test.tsx`, test `retains applied failed scope and context through real AccountShell focus`, failing at line41. Preserve the unresolved applied intent while accepting live envelope metadata; continue adopting a genuine server current selection when no newer unresolved local choice exists. Cover scope plus context/mode with a regression and retain exact-payload Retry.

### U3-R2 — P2: Restore an interrupted pending operation after same-account checking

Location: `frontend/src/app/decision-report/decision-report-client.tsx:176-188`, together with generation catch at `:80-81`.

The effect depends on `view.checking`, so a normal AccountShell focus/visibility recheck runs cleanup, advances the sequence, and clears `generating.current` even though account incarnation and epoch are unchanged. If the in-flight POST then fails, generation's sequence/scope guard discards that failure. On successful same-account bootstrap, GET current leaves `pending.current` retained but no error/Retry exists, because generation cleared the error at start and the discarded catch never restores it. The page now offers a fresh Refresh action instead of the same-ID retry; if the server committed before the network failure, that can consume another refresh unnecessarily. Pending state also suppresses free stale regeneration indefinitely until another user action replaces it. Existing fixed-view focus tests never exercise AccountShell's checking transition.

Deterministic reproduction:

1. Render real AccountShell + client with the synthetic saved run.
2. Click Refresh suggestions; hold its actual transport POST unresolved.
3. Fire focus and hold the real `/me` recheck, observing `Checking Steam connection…`.
4. Reject the held POST with a network TypeError; then release `/me` with the same identity and let GET current return the old saved run.
5. Expected visible Retry for the retained operation; actual no Retry/alert, with Refresh suggestions enabled.

Focused test: `frontend/.cache/u3-review/review.test.tsx`, test `keeps retry reachable when real account recheck interrupts a pending POST`, failing at line57. Keep the A10 hide/response fence during checking and actual incarnation/epoch changes; on successful revalidation of the same scope, recover or expose the exact pending operation rather than orphaning it. Add a real-shell synthetic regression proving Retry sends the identical request ID/body and that replaced-account work still cannot replay.

## Reviewer checks

Read current C U3 brief, coordinator seam rulings, A1-A10 execution/account-context requirements and D3 activation preparation. Read selected CLAUDE.md and U3 report, production state machine/transport, route convergence, context/mode/candidate/provenance/card rendering, changed legacy card behavior and focused authored tests. Compared actual `private_api_contract.py`, recommendation_runs schema re-exports, sole `private-api-v1.json` fixture, R4 run_adapter explanation construction and contracts-index. Used the systematic-debugging skill to isolate the two findings; did not implement fixes or spawn helpers.

Other inspected prefix behavior is consistent with the authorized contracts: scope participates in requests and normalized operation keys; original view scopes are explicit; invalidation clears module operations; old callbacks/responses are fenced; only exact404/no_saved_run creates initially; only explicit Refresh supplies force=true; uncertainty retains exact operation payload; history reads saved mode/context/versions and only Use current profile creates; source age alone does not regenerate; live quota is outside saved content; ownership unknown stays distinct; cards use server-issued identities/reasons and fixed HTTPS numeric Steam links; evidence coverage remains unknown when absent; literal ranking labels and unsupported time/energy limitations are truthful. These checks do not negate the two findings above.

Reviewer command (selected frontend cwd):

```text
$env:DEBUG_PRINT_LIMIT='0'
pnpm exec vitest run --config .cache/u3-review/vitest.review.config.ts --reporter=dot
  1 file / 2 tests / 2 failures, both expected assertions above; exit1; 4.89s.
```

An initial reviewer config used mergeConfig and inadvertently merged the original include array, running the existing104 tests alongside the two repros. That run produced104 passed /2 failed. The config was corrected before the focused confirmation above. No further full suite, build, browser, Docker, SQL, provider or private-data test was run. The two deterministic failures were reproduced on both runs.

## Author claims, not repeated reviewer certification

The author reports104 tests/13files green, typecheck, lint with zero warnings, formatting16 files, build, whitespace and actual final-hash Gitleaks zero findings. The initial config mistake incidentally confirmed the104 original tests pass on this head; reviewer did not repeat or independently certify the other author commands. A clean build and synthetic tests do not establish HTTP or browser acceptance.

## Remaining gates and closure scope

D3's actual typed NoEligibleCandidates409 fixture/routes and authenticated HTTP/browser parity remain required integration gates, already acknowledged by the approved prefix clearance. Their pending status is not a new finding and does not require premature HTTP activation, a fake backend or a second producer DTO. U4 feedback remains a later owner. Original author should address U3-R1/R2, then return exact head and focused evidence to this same reviewer for scoped closure; no fresh broad re-review is requested.

## Same-reviewer scoped closure — 16 October 2026

Exact final head: `8ce65b568832d3290499463b558615db8a55e3d9`; correction implementation: `b23078b40277bc2274d7e3d571014268abfd872f`, directly after original reviewed `661e644f5a6fae9504af1e93796d9e26e0990336`. Base remains `e700e588ff0b734db88627f80a1fa26e9797587e`. Independently inspected the complete correction diff: one production file (DecisionReportClient), one owned eight-case real-shell recovery test, and the author report. No other dependency adoption or transport/backend/package changes. Tracked checkout is still clean; reviewer product edits remain zero.

**U3-R1 closed:** GET current continues applying its live envelope but adoption of saved controls now additionally requires no unresolved pending operation. Scope/context/mode choices and exact Retry payload remain coherent through focus. Normal server current selection adoption without an unresolved local operation is preserved.

**U3-R2 closed:** cleanup records the actual interrupted operation while retaining sequence/abort fences. Recovery requires the identical confirmed incarnation and epoch; checking and replaced accounts cannot expose/replay the old operation. Same-scope recovery exposes Retry even when the original success/failure was correctly discarded. Retry uses the original operation and immutable body/ID. Another forced request cannot replace unresolved work; uncertain paid work also prevents selection replacement. A definitive429 remains distinct, allowing deliberate free corrections. Late prior-account responses remain fenced, and GET404 cannot start a new initial operation over an unresolved one.

Independent closure commands from the selected frontend cwd:

```text
pnpm exec vitest run --config .cache/u3-review/vitest.review.config.ts --reporter=dot
  2 passed /1file /3.73s; exit0. Both original reviewer repros.
pnpm test -- src/app/decision-report/decision-report-account-recovery.test.tsx
  8 passed /1file /7.22s; exit0. Actual AccountShell + transport under synthetic responses.
git diff 661e644f5a6fae9504af1e93796d9e26e0990336..8ce65b568832d3290499463b558615db8a55e3d9 --check
  clean; exit0.
git status --short; git rev-parse HEAD
  clean tracked tree; exact final head above.
```

The eight owned cases cover failed scope/context/mode preservation with live quota, interrupted failure and successful-but-fenced POST recovery, identical scoped replay, no extra paid operation, replaced-account/late-response isolation, legitimate server selection adoption, and definitive429/free-correction availability. Read their assertions independently before running them. No full-suite/build/browser/Docker/SQL/provider rerun was performed in closure. The author separately reports112/14files green, type/lint/format/build and actual-head verified Gitleaks zero; these broader claims were not repeated as reviewer certification.

**Final scoped result: PASS; no remaining U3-R1/R2 or correction-diff finding.** Exact integration may proceed under the existing prefix clearance. Actual D3 typed error-fixture/routes parity and authenticated browser/two-tab acceptance remain future required gates before full U3/M1/M2 acceptance.
