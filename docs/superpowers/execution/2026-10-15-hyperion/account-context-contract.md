# A10 — Bind browser account intent across session changes

Binding coordinator amendment, 15 October 2026. Applies to the approved continuous private-release implementation. Evidence: [focused source review](account-context-review.md). This extends the existing incarnation fence; it adds no database schema, service or user approval gate.

Ruling: Use a captured X-Account-Incarnation UUID assertion on upgraded account-bound client requests, mandatory on new private routes and validated whenever supplied on legacy authenticated routes — source review confirmed that ambient B cookies plus an automatic CSRF refresh can apply an old A draft to B when revisions overlap — cost if wrong: new private API callers must bootstrap /me and send one header; temporary headerless legacy compatibility remains an explicitly limited rollout debt, retired before public exposure.

## Server contract

- Identity always comes from the server session. The header asserts the account incarnation intended by the originating view; it never selects an account. Compare to CurrentUser.auth_generation before CSRF checks or domain work. Keep final SQL account-generation fencing.
- A valid supplied mismatch returns HTTP409 with structured code account_context_changed. Return no other account identity/incarnation. Missing or malformed assertion on strict routes returns HTTP400 with structured code account_context_required. Missing/expired session remains401. These status/code choices are the coordinator's final selection from the review alternatives.
- Add one optional-present validator at the shared authenticated boundary and a strict account-context dependency for new private reads; strict mutations add CSRF. New strict CSRF failure is HTTP403 with code csrf_failed. Preserve existing legacy CSRF detail compatibility where necessary; upgraded retries are controlled by a recognized CSRF code, never generic403.
- All new sync, preferences/game-state, runs/current/history, events, export and DELETE/account-data routes are strict. D1b's refactored canonical profile route is strict when migrated; profile/snapshot legacy adapters validate a supplied assertion. Existing recommend/narrate/report/feedback/exclusions/logout validate a supplied assertion and may temporarily accept absence. Wrong-context logout must not revoke B or clear its cookie.
- GET /api/csrf validates a supplied assertion; U1 always supplies its captured value. Absence may remain compatible for legacy callers. GET /me bootstrap intentionally omits the header to discover identity; Steam login/callback, health/readiness and OPTIONS require no account assertion.
- Use the existing structured error envelope and publish the exact producer examples/helper names. Do not add a competing body identity or silently substitute the current generation.

## Client contract

- Capture {accountIncarnation, epoch} from the originating view/draft before asynchronous work. A stale callback must not capture the latest global B context when finally invoked. New mutation functions accept the captured scope explicitly.
- Check scope before initial send, after token fetch, before a retry and before response consumption. Send the captured assertion on account-bound reads, mutations and CSRF fetch. Scope CSRF/token-in-flight caches by incarnation plus epoch. Normalize headers and prevent callers overriding the assertion.
- One retry is permitted only for actual csrf_failed403 under the same current captured scope. Preserve method, path, replayable body, operation ID and assertion. Account-context mismatch, generic403 and401 are not mutation retry signals. Re-bootstrap hides/discards stale scoped state and requires a new user action; never replay the old draft/delete confirmation under B.
- Keep AccountShell focus/visibility/pageshow revalidation and delayed-response epoch fencing. A stale A failure must not clear a newer B context or token. Bootstrap /me uses an explicitly unscoped helper.

## Required evidence and owners

D1b owns auth/session assertion helpers, typed CSRF/error contract, strict sync/canonical-profile wiring and server tests. D2-D5 apply strict dependencies to all new routes; U1 owns captured-scope transport/shell; U2-U4 pass view/draft scopes; Q1 owns a real isolated two-page browser regression. The focused review contains the full route/test matrix.

At minimum prove: A assertion with B cookie and either A or valid B token returns409 before domain execution; CSRF fetch with B cookie/A assertion returns409 without token; strict missing/malformed context fails; same-incarnation session rotation permits one exact retry; same Steam ID/new incarnation rejects old assertions; delayed token/responses cannot rebind or clear B; A/B overlapping preference revisions do not conceal the error; DELETE guard runs before erasure and logout mismatch does not clear B.

The current private package supports the upgraded UI. Q2/Q3 document closing/reloading pre-upgrade tabs. Headerless legacy callers retain only existing session/CSRF protection; do not claim those old bundles have account-intent fencing. New privacy endpoints never allow headerless access. Retire compatibility deliberately before public release.
