# U1 independent combined specification and quality review

Date: 2026-10-15. Verdict: **PASS with one Minor display finding; no Critical or Important findings in the reviewed U1 scope.**

## Frozen review target

- Selected checkout: `X:\Projects\Hyperion-worktrees\account-sync-ui`, branch `codex/hyperion-account-sync-ui`.
- Base: `e8ab68bb1d7784e04eb1b27e5be1e14951dc095c`.
- Product implementation: `dc446f4ce0b239b121a04170c11c6c950e55f5ab`.
- Reviewed report HEAD: `f7971d14036dbb795b7cd6da2a171dfa0ff80c89`.
- Git status/index were clean before and after read-only source inspection. No product, producer fixture, backend, dependency, or source-worktree changes were made by this reviewer.

Read the full coordinator U1 brief including appended producer/count/activity corrections, A1–A9, A10 `account-context-contract.md`, the actual `private_api_contract.py` and shared JSON consumer, implementation/report, changed frontend files, focused tests and the current legacy consuming views. Reviewed source and actual assertions rather than relying on test titles.

## Finding

**Minor — Replace damaged status separators.** `frontend/src/components/sync-panel.tsx:179` and `:183` contain literal Unicode replacement characters (`U+FFFD`, rendered `�`) between the freshness text and the library/achievement stage status. Every signed-in home status that renders these lines exposes the damaged glyph. Replace both with an intentional separator such as ` · ` or an ordinary dash. This is a display defect; it does not alter freshness, polling, account safety or readiness.

## Reviewed behavior

- `jsonRequest(path, init, scope)` / `accountRequest(path, init, scope)` require the originating captured scope. New logout/sync helpers accept it explicitly; SyncPanel and sign-out capture before awaiting. Headers normalize through `Headers` and the transport overwrites any caller-supplied incarnation assertion.
- Initial sends, CSRF acquisition, retries, response/error parsing and JSON consumption check incarnation plus monotonic epoch. Token and in-flight token entries use that same key; stale A responses cannot populate or clear B state. Checking blocks sends and descendants are hidden/inert. Shell remounts and same-ID/new-incarnation changes receive fresh epochs.
- Only actual structured `403/csrf_failed` permits one retry for replayable JSON/string or absent bodies. The owned callers preserve method/path/body/request ID/assertion. Generic403,401,409 and stream bodies are not replayed. A mismatch invalidates scoped state and reboots identity, requiring fresh user intent. A delayed old401 cannot expire a newer account.
- `/me` bootstrap is deliberately unscoped; sequence ownership and abort/ignore handling cover overlapping focus/pageshow/visibility responses and logout. Browser Steam IDs remain decimal strings, including adjacent large values. No activity heartbeat or identity inference from URL/callback data was introduced.
- Home observes first-login sync without enqueueing on mount. SyncPanel polls active visible work, aborts obsolete/hidden requests, stops on terminal status/unmount, and uses the requested two/five-second cadence. Read failures retain the previous snapshot and expose a focused retry action.
- Last-good timestamps/profile version survive later incomplete/failed refreshes. Zero counters are not displayed as 0/0 or an owned-library claim; positive totals are labeled checks. Profile readiness can notify while overall achievements remain active. Per-source freshness, uncertain privacy/provider copy, canonical navigation and `/dna#preferences` limited-data route are present.
- The fixture adapter uses the checked-in producer and actual synthetic identity `76561198000000001`, integer stage counts and expanded VersionsOut. It preserves run content/quota/freshness envelope shape. No competing profile schema or backend fixture edits were introduced.

## Exact compatibility boundary and declined judgments

The retained API adapters capture global scope **at helper invocation**, not when a view/draft originally formed. They fence the resulting request and response, but cannot establish the intent of a delayed old closure invoked only after B is current. This is explicitly temporary A10/U2–U4 rollout debt, not public-ready account-intent protection:

- `recommend` (`api.ts:249`) and `narrateRecommendation` (`:270`); current narration and add-exclusion actions remain in `components/recommendation-card.tsx:67,80`. `/recommend` currently uses its existing sample-card page rather than a canonical run implementation.
- `fetchProfile` (`api.ts:315`) → `app/dna/dna-client.tsx:115`.
- `listExclusions` / `addExclusion` / `removeExclusion` (`api.ts:333,337,352`) → `components/exclusions-list.tsx:30,52` and the recommendation-card action above.
- `fetchDecisionReport` / `submitFeedback`, via `postWithCsrf` (`api.ts:410,418,447`) → `app/decision-report/decision-report-client.tsx:48` and `components/decision-card.tsx:116`.
- `apiFetch` remains raw for the health consumer; it is not a scoped private-request API. `unscopedJsonRequest` is used for `/me` bootstrap only in current source.

Existing legacy read effects do not necessarily reload after a request is rejected while same-account identity checking is in progress. U2/U3 must handle their view lifetimes/revalidation and migrate the helpers to explicit originating scopes. Their present profile trait claims, recommendation copy/authority, feedback contract, editors and destination implementation were not judged as completed U1 delivery. Likewise, the `/dna#preferences` link is the agreed U1 seam; U2 owns a functional preferences editor there, and U3 owns mounting SyncPanel on the canonical decision page. These boundaries remain release-integration work rather than a finding against this bounded U1 patch.

Declined backend/worker endpoint correctness, real Steam first-login execution, actual provider privacy/failure behavior, browser cookies/CORS, two-page browser races, real keyboard/browser rendering, genuine-use activity SQL and full private-release acceptance: those require the pending D1b integrated source/runtime and Q1/Q3 proof. Frontend source/unit evidence cannot establish them. Pending canonical profile fixture will be an outer envelope with nested `.evidence` matching R1; U2 owns rendering and no placeholder profile contract was accepted as final here. No actual provider, migration, authentication bypass or external product operation was run.

## Evidence used

Reused the frozen author's evidence: 40 focused tests; 56 full frontend tests; typecheck, lint, production build, all13 touched frontend formatting checks and whitespace checks passed. Parent supplied final-head Gitleaks evidence: 115 commits, approximately2.95MB, zero findings. These are attributed existing results, not independently rerun claims. Direct review checked the race/retry/privacy/polling assertions against source. No broad verification was repeated and no new test was needed to establish the literal-glyph finding.

The Minor finding is suitable for an original-author correction; any changed head should receive targeted separator/whitespace inspection and its normal final-head secret-scan handoff. No source-level blocker was found for U1 integration with the stated consumer/backend/browser boundaries retained.

## Scoped cosmetic closure — PASS

Independently inspected clean final HEAD `c4707b1cc6047f3bd3104e11ab7ee9b3fa0e6dfa` against prior reviewed HEAD `f7971d14036dbb795b7cd6da2a171dfa0ff80c89`. The bounded diff changes only the two damaged status separators and adds the original author's report note. Direct UTF-8/codepoint inspection confirms `sync-panel.tsx:179,183` now contain intentional U+00B7 middle dots and no U+FFFD replacement characters. **The sole Minor finding is closed; final U1 verdict is PASS, with no open findings in this review's scope.**

Reused the supplied successful touched-file Prettier, exact-diff and whitespace checks, plus zero-findings staged/frozen-final-head Gitleaks evidence (116 commits). No tests or broader transport/backend review were repeated for this cosmetic correction. All earlier legacy migration, pending profile envelope/rendering, integrated backend and Q1/Q3 browser/provider boundaries remain unchanged. Parent separately confirmed `/sync/status` is the frozen U1 path and any server path correction is D1b-owned; it is not a U1 defect.
