# Focused review: account switch during CSRF retry

2026-10-15. Read only the relevant current files in `X:\Projects\Hyperion-worktrees\private-release`; parent identifies reviewed integrated producer revision `236e6c3339b59a79de40a82456df12bf041b20bf`. No product writes, tests, Git operations, database access, provider calls or subagents. This is a source-level race analysis, not a runtime reproduction.

## Finding: real cross-account intent race

**P1 before private mutation transport ships.** Existing CSRF authenticates the browser's current session, not the account whose UI originated the action. An A-tab can send A's action under a newly installed B cookie after automatically refreshing its token.

Evidence:

- [`frontend/src/lib/api.ts:3`](X:/Projects/Hyperion-worktrees/private-release/frontend/src/lib/api.ts:3) always includes browser credentials; `fetchCsrfToken` at line14 obtains `/api/csrf` without an account assertion and stores one module-global token.
- Three paths retry on any403: [`api.ts:103`](X:/Projects/Hyperion-worktrees/private-release/frontend/src/lib/api.ts:103), [`api.ts:228`](X:/Projects/Hyperion-worktrees/private-release/frontend/src/lib/api.ts:228), [`api.ts:331`](X:/Projects/Hyperion-worktrees/private-release/frontend/src/lib/api.ts:331). They reacquire CSRF then resend the original action.
- [`security/csrf.py:42`](X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/security/csrf.py:42) compares the header with an HMAC of the authenticated `session_id`. [`csrf.py:60`](X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/security/csrf.py:60) mints a token for whichever session cookie arrives.
- [`auth/routes.py:134`](X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/auth/routes.py:134) installs the newly authenticated session cookie. [`auth/session.py:105`](X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/auth/session.py:105) correctly checks that session's account generation against SQL; B's valid session passes. The server has no indication that the submitted action belongs to A.
- [`routes/me.py:20`](X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/routes/me.py:20) already exposes the UUID incarnation needed for the assertion.
- U1's planned focus/epoch checks and403 refresh at [experience plan:66](X:/Projects/Hyperion-worktrees/private-release/docs/superpowers/plans/2026-10-15-03-experience-delivery.md:66) and [line99](X:/Projects/Hyperion-worktrees/private-release/docs/superpowers/plans/2026-10-15-03-experience-delivery.md:99) reduce stale rendering but do not atomically bind a server mutation to its originating account.

Concrete sequence: A renders a preference draft; another tab logs in as B, replacing the shared cookie; A submits with its cached A token and B cookie; server returns403; A fetches B's token and retries the A draft; B's CSRF now passes. If optimistic revisions coincide, a preference update can succeed as B. Deletion would not even need coincident revisions. If A has no cached token, fetching B's token before the initial send reaches the same result without a403. Existing exclusions/feedback paths already exhibit the underlying transport behavior; new privacy routes would increase the consequence.

This is not an authentication bypass or an attacker's ability to choose another principal. B is genuinely authenticated. It is a failure to preserve the user's account-specific intent across an ambient-cookie change. Database incarnation fencing remains necessary for erase/recreate races, but cannot solve this browser-originated identity change on its own.

## Minimal server contract

Use `X-Account-Incarnation: <UUID>` as an **expected-account assertion only**. Always derive principal and incarnation from the authenticated server session. Compare the assertion with `CurrentUser.auth_generation`; never load/select a user using the header or silently replace it with the current generation.

1. Add one shared assertion validator and a strict `require_account_context` dependency layered on `require_session`. New private read routes use the strict dependency. New mutations use a strict combined account-context/CSRF dependency. Keep final service write fencing with the authenticated generation unchanged.
2. Missing required header: typed409 `account_context_required`. Present malformed UUID: typed400 `invalid_account_context` (a consistent422 is also acceptable if frozen in the contract). Present valid mismatch: typed409 `account_context_changed`. Missing/expired/invalid session remains401. Do not return B's identity or incarnation in the mismatch response; the client deliberately re-bootstrap through `/me`.
3. Check supplied/required account assertion **before CSRF validation and before domain reads/writes, job enqueue, quota spend or run generation**. Scope mismatch therefore cannot enter the CSRF retry path. Token mismatch under a matching account returns403 with an explicit `csrf_failed` code; retain the existing HMAC mechanism.
4. Do not require the header globally in `require_csrf` immediately. For compatibility, existing session/CSRF paths can permit an absent header but **must validate it when supplied**. Implement the optional comparison at the shared authenticated dependency/helper rather than individually in each legacy route. Strict new dependencies then add the missing-header requirement.
5. `/api/csrf` may retain absence compatibility for legacy clients. U1 always sends its captured assertion there, and a supplied mismatch must return409 without a token. Making absence globally invalid is not necessary to protect upgraded U1/new strict routes and would needlessly break old clients/tests. No second CSRF endpoint is needed.

The response shape should follow the producer's existing structured error convention; the codes above, not English message parsing, control retries. Add the custom header to an explicit CORS allowlist if one is introduced later; current [`main.py:41`](X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/main.py:41) already allows headers. The incarnation is not a secret and does not replace CSRF or authorization.

### Route coverage

| Route family | Required policy |
|---|---|
| New `GET /sync/status`, `POST /sync` | Strict account assertion; POST additionally CSRF |
| New `GET/PATCH /preferences`, `GET/PATCH /library/games/{app_id}/state` | Strict account assertion; mutations additionally CSRF |
| New `POST /recommend/runs`, `GET /recommend/runs/current`, `GET /recommend/runs/{run_id}` | Strict account assertion; POST additionally CSRF |
| New run events GET/POST | Strict assertion; POST additionally CSRF; retain existing owned-impression authorization |
| New `GET /me/export`, `DELETE /me` | Strict assertion; DELETE additionally CSRF; no legacy no-header exception |
| `/profile`, `/profile/snapshots/status` | U1/new canonical consumer supplies assertion; validate when present. Tighten absence when these routes are explicitly migrated, not accidentally through a global breaking change |
| Existing `/recommend`, `/recommend/narrate`, `/recommend/decision-report`, `/recommend/feedback`, `/exclusions` GET/POST/DELETE | Validate any supplied assertion; preserve absence compatibility temporarily. All upgraded in-app consumers send assertion, including adapters |
| `POST /auth/logout` | Upgraded client sends assertion; reject supplied mismatch before destroying B's session or clearing B's cookie. Absence compatibility may remain explicitly documented |
| `GET /api/csrf` | Validate supplied assertion; U1 always supplies; absence allowed only for legacy compatibility |
| `GET /me` bootstrap, Steam login/callback, health/readiness and CORS OPTIONS | No mandatory assertion. Bootstrap helper must omit stale automatic account headers; `/me` is how the client discovers the new account |

A headerless legacy client still lacks intent fencing. Do not claim all historic browser bundles are protected by this compatible rollout. Remove legacy automatic retry or migrate/reload active UI entrypoints; retire the no-header allowance deliberately. New privacy routes never inherit that allowance.

## Minimal client contract

- Capture immutable `{accountIncarnation, epoch}` from the **originating view/draft**, before any asynchronous work. Do not take whichever global account happens to be current when an old callback finally invokes transport. A request closure or required scope argument is sufficient; no new state framework is needed.
- The transport refuses to start if that scope is absent, checking, or no longer current. Attach its incarnation to ordinary account-bound reads, mutations and CSRF fetches. `/me` uses an explicit unscoped bootstrap helper.
- Preserve method/path/body/request or event ID/**account assertion** across the one permitted CSRF retry. Refreshing CSRF must never mean refreshing/rebinding the action's account. Only a typed `csrf_failed`403 may retry; generic403,401, context409, and malformed-header errors do not.
- Check captured scope before initial send, after awaiting a token, before retry and before consuming/committing a response. Key token/in-flight-token caches by incarnation+epoch. A late A-token result must not populate B's cache. Clearing A's failed refresh must not clear a newer B token entry.
- On context mismatch, cancel the action, clear/hide its scoped data and draft, invalidate appropriate local auth state, and revalidate `/me`. After B appears, require a new deliberate user action; never replay A's draft/delete confirmation automatically. A mismatch from an old epoch must not wipe a newer B scope indiscriminately.
- Keep focus/pageshow revalidation and response epoch checks: a server comparison guards request identity, while client checks guard delayed responses and same-account logout/login epochs. UUID identity does not encode a session rotation; legitimate same-incarnation rotation can still refresh CSRF once while the local epoch is unchanged.
- Normalize headers with `new Headers(init.headers)` and overwrite the transport-owned assertion from captured scope so callers cannot accidentally override it. Keep existing replayable JSON-body rules; do not reuse a consumed arbitrary stream body.

## Required focused tests

These are implementation requirements, not tests run during this review.

**Server dependency and route wiring tests:**

1. A session + A assertion + valid A CSRF succeeds; same with malformed/missing assertion fails correctly on strict routes. Anonymous remains401 even with a supplied UUID.
2. B session + A assertion + stale A CSRF returns `account_context_changed`409 **before CSRF failure**; B session + A assertion + valid B CSRF also returns409. Assert the domain handler/service is not invoked and neither A nor B is mutated.
3. CSRF GET with B cookie + A assertion returns409/no token. B cookie + B assertion returns the B-session token. Legacy no-header CSRF remains compatible if that rollout choice is retained.
4. Same account/incarnation, new session ID: old CSRF gets typed403, guarded token refresh succeeds, retry succeeds once. This proves the fix does not prohibit ordinary same-account rotation.
5. Erase A then recreate the same Steam ID with incarnationA2: A1 assertion + new valid A2 session/token fails409. Old invalid A1 session remains401 through existing generation validation.
6. Parameterized coverage test verifies every new route family above requires the strict dependency, including read/export/current-run and DELETE. Legacy routes reject supplied mismatch but preserve agreed absence behavior; `/me` bootstrap works without header. Logout mismatch does not revoke B or send a cookie-clearing response.

**Client transport and one actual isolated browser regression:**

1. Start an A action; switch browser cookie to B before initial CSRF fetch (no cached token). Assert A assertion is sent, context mismatch aborts, and zero mutation retry occurs.
2. Start with cached A token; initial action gets typed CSRF403; change cookie to B before refresh. Assert refresh carries A assertion, returns409, and no second mutation request is sent. A/B optimistic revisions deliberately overlap so revision checking cannot conceal the defect.
3. Rotate the same account session. Assert one refresh/one retry with byte-equivalent method/path/body/request ID/account header, and successful response consumed only in the captured epoch. Generic authorization403 does not retry.
4. Switch account/epoch while token fetch is pending, including a delayed successful A token response. Assert it cannot update B token cache, clear B scope, trigger an A retry or render A results. Call an old A-draft handler after global B scope exists; assert it is cancelled rather than rebound to B at invocation.
5. Mutation409 triggers re-bootstrap and clears/hides old UI; no queued draft/delete confirmation is reissued under B. Same Steam ID/new incarnation and same incarnation/new local logout epoch both invalidate old work.
6. Use two pages in one isolated browser context with the existing test-only auth facility: A draft in page1, switch login to B in page2, submit from page1 before focus revalidation completes. Assert B preferences unchanged. Repeat for DELETE/account-data state, or combine with a server-level deletion wiring test proving the same guard runs before erasure. No production auth bypass or live-provider login is required for this synthetic race.

## Ownership and conclusion

D1b owns the small shared auth assertion/CSRF error contract and focused dependency tests. D2–D5 use strict dependencies on their new routes. U1 owns captured-scope transport and consolidation of the three retry paths; Q1 adds the two-page integration case. No schema, service or provider change is needed. The parent proposal is sound with two refinements: capture the originating view's scope rather than a fresh global identity, and use strict new-route enforcement plus optional-present validation for legacy compatibility instead of breaking `require_csrf` globally.
