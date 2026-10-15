# Hyperion Experience and Delivery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver an honest, editable Steam-to-decision experience and evidence that the complete private application works, survives restart and can be restored.

**Architecture:** Keep the existing Next.js App Router, React local state, shared credentialed API transport, FastAPI service, PostgreSQL 16/pgvector and Redis. Extend the current pages through small focused components; `/decision-report` becomes the canonical decision surface and `/recommend` resolves to the same persisted run and settings. Browser tests run the actual API against an isolated database and Redis, mocking only external providers in a test-only application factory.

**Tech Stack:** Next.js 15, React 19, TypeScript, Tailwind, Vitest/Testing Library, FastAPI, Python 3.12, PostgreSQL 16/pgvector, Redis, Docker Compose, Playwright as a new development-only browser test dependency.

**Spec:** `docs/superpowers/specs/2026-10-15-trustworthy-hyperion-design.md`. Read that spec and the data/ranking plans before execution. Source inspected for this plan: `X:\Projects\Hyperion`; this planning file is an artifact in `C:\Users\owner\OneDrive\Documents\ChatGPT\Hyperion`, not a verified product checkout.

## Global Constraints

- PLAN ONLY in the current session. No product edits, installs, migrations, live-data writes, commits or pushes are authorized by this document alone.
- During execution, the master dispatcher identifies the actual selected checkout, revision and isolated test resources before any command. Do not silently switch verification to another checkout.
- No frontend overhaul or new state library; retain existing visual language, cover art and working reusable components.
- Canonical context: `available_minutes: 15 | 30 | 60 | 120 | null`; `energy: low | medium | high | any`; `social: solo | coop | competitive | any`; `discovery: familiar | balanced | adventurous`.
- Unsupported context is visibly `not_assessed`, never a fabricated filter or claimed fit. A game's total campaign length is not a minimum useful session length.
- Only a successful explicit `force_refresh: true` request consumes one of three daily refreshes. Navigation, GET retrieval, mode/context/correction changes, replay, idempotent retry, cache reuse and failed generation consume none.
- Main decision shows one lead pick and at most two alternatives; optional details expose at most 12 owned and 12 discovery candidates from one shared set of at most 24 unique items. Modes are secondary controls.
- Intent and reported outcomes are distinct. A button never claims a Steam wishlist, purchase, install or play action occurred unless the user separately reports it; do not imply Hyperion can perform unsupported external actions.
- Observed, inferred, user reported and unknown evidence remain distinguishable with provenance and freshness. Inferred achievement clusters are not actual session duration. No ranking score percentages or confidence badges presented as calibrated likelihood.
- Private local/Tailscale release first. Public ingress, Stripe, affiliate monetization, B2B and public DNA sharing remain gated roadmap work.
- Stored raw timestamps remain UTC; display uses the stored, explicitly confirmed IANA timezone. Missing timezone prompts confirmation rather than silently asserting an activity pattern.
- Existing reported baseline is 271 targeted backend tests and 16 frontend tests passing. The historical two full-suite failures are unresolved until rerun and classified; no browser flow has been validated. The May 11 data snapshot and absence of feedback cannot substantiate current product quality.
- `docs/SECURITY.md` remains authoritative. Q3 owns the final reconciled document; backend task owners supply concrete amendment requirements and Q3 serially incorporates them before release.

## Review Focus

1. Steam privacy hides playtime while returning an apparently empty library: U1 must explain missing evidence and preserve the previous successful snapshot.
2. Reload/StrictMode/double click/CSRF retry creates duplicate runs or charges: U3 and Q1 must prove one stable request ID per logical operation and unchanged entitlement for free retrieval.
3. An old request completes after a newer context selection: U3 must display only the selected context/run and label historical report context.
4. User corrects a profile while another tab writes a newer revision: U2 must retain the draft, show the conflict and require reapplication to the latest revision.
5. A click records intent while the user never plays: U4/Q3 must keep intent out of acted-on and enjoyment measurements and avoid inferred outcomes.

## Ownership and dependency graph

All paths below are relative to the selected product checkout. U tasks own only their listed frontend files; Q owns the listed delivery/test/doc files. Backend D/R source is consumed through contracts and remains owned by those plans.

| ID | Independent deliverable | Depends on | Typical focused effort |
|---|---|---|---|
| U1 | Account shell and truthful sync onboarding; common API transport | D1a contracts; integrated sync proof after D1b | 1–2 days |
| U2 | Evidence profile, corrections, privacy controls | U1, D1, D2, D5, R1 | 2–3 days |
| U3 | Canonical decision, context and free run reuse | U1, D3, R1–R4 | 2–3 days |
| U4 | Intent/outcome feedback and game state controls | U3, D2, D4 | 1–2 days |
| Q1 | Deterministic browser journey and blocking CI | U1–U4, D1–D5, R1–R4 | 2–3 days |
| Q2 | Repeatable private package, backup/restore and observability | D1–D5; final smoke after Q1 | 2–3 days |
| Q3 | Versioned evidence packet and release gate reconciliation | Q1, Q2, R6a baseline and R6b replay evaluation | 1–2 days plus real use |
| U5 | Optional private Gamer DNA PNG after core release | U2, M2 private technical gate, Q1 Chromium harness | 0.5–1 day |

U2 and U3 are eligible for concurrency after U1 and contract freeze, only under the central spec's explicit worktree/ownership scheduling decision. Q2 packaging can proceed alongside U2–U4 using existing health routes. Q1 harness can be prepared from the frozen contracts and fixtures before final integrated assertions. Do not assign U3 and U4 simultaneous edits to `decision-card.tsx`: U3 finishes card display first; U4 then integrates event/state controls. Review each task's deliverable once before dependent implementation; whole-system review follows integration. Timings are planning ranges, not deadline or cost promises. All commands referencing files, recipes, endpoints or exports created by these tasks are future execution commands; their existence or successful result is not claimed by this plan.

## U1 — Account shell and Steam sync onboarding

**Files**
- Modify: `frontend/src/lib/api.ts` (single common transport/CSRF/error owner); `frontend/src/app/page.tsx`; `frontend/src/app/layout.tsx`.
- Create: `frontend/src/lib/account-api.ts`; `frontend/src/lib/sync-api.ts`; `frontend/src/components/account-shell.tsx`; `frontend/src/components/sync-panel.tsx`; `frontend/src/components/actionable-error.tsx`.
- Create: `frontend/src/test-fixtures/private-api.ts`, the typed test adapter importing the D-owned checked-in `docs/contracts/fixtures/private-api-v1.json`; schema/fixture producers remain D/R owners, not U1.
- Test: `frontend/src/lib/api.test.ts`; `frontend/src/components/account-shell.test.tsx`; `frontend/src/components/sync-panel.test.tsx`.

**Interfaces**
- Consumes D1a `GET /me -> {steam_id:string,account_incarnation:string}` (for example `{"steam_id":"76561198000001001","account_incarnation":"b4d49037-24a2-45ec-94ef-0d31500f2433"}`), `GET /auth/steam/login` redirect, CSRF-protected `POST /auth/logout -> 204`, `GET /api/csrf -> {token:string}`; D1b `GET /sync/status`, `POST /sync {request_id:UUID} -> 202 {job_id,status,coalesced}`. Database/Python Steam IDs remain integers; browser-facing Steam IDs are decimal strings and must never pass through `Number`, `parseInt`, floating-point comparison or client-supplied identity payloads. `account_incarnation` is a server-issued UUID string identifying this account lifetime; erasure followed by login creates a different incarnation even for the same Steam ID. Other public provider IDs exceeding JavaScript safe-integer precision are strings or omitted.
- D1 `SyncStatus` is `{status:'never_synced'|'queued'|'running'|'succeeded'|'partial'|'blocked'|'failed',job_id:string|null,requested_at,started_at,finished_at,next_retry_at,last_success_at,stages:{library,recent,achievements,profile},profile_version:string|null,versions:{ingestion_revision,preferences_revision,state_revision,catalog_version,profile_version},freshness:'missing'|'fresh'|'stale'|'partial'}`. Timestamp fields are ISO strings or null. Each stage is `{status:'not_started'|'running'|'succeeded'|'partial'|'blocked'|'failed',last_attempt_at,last_success_at,error_code:string|null,completed_count:number|null,total_count:number|null}`. Safe errors are `private_or_unavailable`, `malformed_response`, `provider_rate_limited`, `provider_unavailable`, `credentials_unavailable`, `worker_lease_expired`, `profile_build_failed`. Do not guess counts from elapsed time or call `private_or_unavailable` confirmed private; explain both possibilities and offer privacy checks/retry.
- `SyncAccepted` is `{job_id:string,status:SyncStatus['status'],coalesced:boolean}`. U1 defines client types matching the producer fixture and tests them against backend fixture JSON; nullable stage counts remain nullable.
- Produces `jsonRequest<T>(path:string, init?:RequestInit):Promise<T>`, `invalidateClientSession():void`, and `ApiError {status:number; code?:string; message:string}` from `api.ts`; `getMe():Promise<{steam_id:string;account_incarnation:string}>`, `logout():Promise<void>`, `steamLoginUrl():string` from `account-api.ts`; `fetchSyncStatus(signal?:AbortSignal)` and `startSync(requestId:string)` from `sync-api.ts`. Preserve all older exports until their callers migrate. `invalidateClientSession` clears cached CSRF and notifies AccountShell; successful logout, DELETE /me and an authenticated transport 401 invoke it. A plain CSRF 403 reacquires only CSRF and does not invent an account change.
- `account-shell.tsx` exports `useAccountScope():{steamId:string|null;accountIncarnation:string|null;epoch:number;checking:boolean}` via React context. Steam-ID or incarnation changes increment epoch, hide old account data, abort/ignore in-flight requests from the previous epoch and clear descendant drafts/results. `/me` revalidates on focus/pageshow and before resuming interactions after tab visibility; checking disables mutations until resolved. Client caches use incarnation plus session epoch, never Steam ID alone; logout/session expiry clears them even when the next login has the same incarnation. Never use a rounded numeric ID as an account/cache key, expose the session cookie, or infer user identity from URL parameters.
- `AccountShell` wraps children, loads `/me`, renders Steam connection/reconnection and sign-out, and links `/decision-report` and `/dna`. `SyncPanel` works on home and decision pages and calls an optional `onReady():void` after observing a successful newer profile version.

- [ ] Write tests for logged-out home, safe `?error=auth_failed` text, login URL, signed-in first sync, progress, stale successful snapshot, private/missing game-details data, upstream timeout, retry and logout. Include no false progress percentage and no lost prior successful data.

```tsx
it("keeps the last successful snapshot visible when playtime becomes private", async () => {
  fetchSyncStatusMock.mockResolvedValue(syncFixture({
    last_success_at: "2026-05-11T10:00:00Z",
    status: "partial", freshness: "partial",
    stages: { ...syncFixture().stages, library: {
      ...syncFixture().stages.library, status: "blocked", error_code: "private_or_unavailable",
    } },
  }));
  render(<SyncPanel />);
  expect(await screen.findByText(/last successful sync/i)).toBeVisible();
  expect(screen.getByRole("link", { name: /steam privacy settings/i })).toBeVisible();
  expect(screen.queryByText(/0 games owned/i)).not.toBeInTheDocument();
});
```

`syncFixture` is exported by `frontend/src/test-fixtures/private-api.ts`, clones the producer's shared JSON fixture and applies typed explicit overrides; a contract test rejects incompatible producer fields. This same adapter exports `identityFixture` from producer `.identity`, plus the preferences/game-state/run fixtures used below. `.identity.steam_id` is the exact string `"76561198000001001"`; incarnation is a UUID string. The producer `.run` and client `runFixture` represent a `RunEnvelope`: immutable content is at `.run.run`, with live `.run.quota` and `.run.freshness` siblings. It does not invent a second wire schema.

```ts
import wireFixtures from "../../../docs/contracts/fixtures/private-api-v1.json";
// The adapter validates required fields/enums before returning typed clones.
// It must fail when the producer fixture changes incompatibly, not coerce bad values.
const sourceSyncFixture = structuredClone(wireFixtures.sync_status);
```

- [ ] Run red: from `frontend`, `pnpm test -- src/components/account-shell.test.tsx src/components/sync-panel.test.tsx src/lib/api.test.ts`.
- [ ] Add an identity regression to `account-shell.test.tsx`: first `/me` fixture uses `steam_id:"76561198000001001"`, then `steam_id:"76561198000001002"`, with distinct UUID-string incarnations; trigger focus revalidation and assert exact string identity, increased epoch, cleared prior account result/draft and no numeric coercion. Delay an A-account response until after B is active and assert it cannot render. Repeat erase→relogin with the same Steam ID but a new incarnation; old profile/run/CSRF/in-flight responses must not be reused. Separately assert successful logout clears CSRF/scope even when the next login has the same incarnation, rejected logout does not pretend success, and a real 401 hides old data and exposes reconnect. Producer fixture tests reject numeric `steam_id`, including an already-rounded JSON number; converting that number to a string cannot recover the original ID.
- [ ] Consolidate the existing three CSRF paths into `jsonRequest`; merge headers through `new Headers(init.headers)`, include credentials, and parse structured errors. A 403 retries once after reacquiring CSRF, preserving request body and request/event ID. An unexpired 403 authorization failure remains actionable and is never silently treated as successful auth.

```ts
export async function startSync(requestId: string): Promise<SyncAccepted> {
  return jsonRequest<SyncAccepted>("/sync", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ request_id: requestId }),
  });
}
```

- [ ] Implement home progression: connect Steam → observe D1's automatically enqueued first-login sync → phase/status and freshness → profile ready with “Review my profile” and “Help me choose”. Offer manual “Sync my library” when no job is pending and deliberate retry/resync actions; do not enqueue a second job merely because the page mounted. Show “Some Steam data is unavailable” with a safe Steam privacy-settings link, which evidence is missing, privacy checks and “Try sync again”; never claim privacy is confirmed when the provider only says private_or_unavailable. Label queued/running/succeeded/partial/failed directly from D1. Show library and achievement freshness separately, stale after 24 hours, and no present-tense Mood claims beyond seven days. Poll only active work, every 2 seconds initially and 5 seconds after one minute; pause while hidden, stop on unmount/terminal status; abort obsolete fetches. Progress counts may be absent and then render phase text alone.
- [ ] Make auth failure and session expiry recoverable from the current page. Keep auth failure detail generic; no callback parameters in copy or analytics. Do not add arbitrary auth return URLs. On successful login the existing backend returns home; home resumes the next step. Retain keyboard focus on actionable errors and expose asynchronous status with `role="status"`/`aria-live="polite"`.
- [ ] Run green plus `pnpm typecheck`, `pnpm lint`. Fresh review checks cancellation, privacy semantics, CSRF retry identity and whether the default page actually offers Steam sign-in and canonical decision navigation.

**Acceptance:** A new user can connect, request sync and understand readiness/privacy/freshness without command-line instructions; prior data is never relabeled empty after an incomplete sync.

**Rollback:** Revert this frontend task; preserved API exports let older pages run. Do not erase synced data or weaken auth/CSRF. A feature flag may hide incomplete onboarding while keeping explicit sign-in and status navigation available.

## U2 — Editable evidence profile and private data controls

**Files**
- Modify: `frontend/src/app/dna/dna-client.tsx`; `frontend/src/components/dna-card.tsx`.
- Create: `frontend/src/lib/profile-api.ts`; `frontend/src/lib/preferences-api.ts`; `frontend/src/components/profile-evidence.tsx`; `frontend/src/components/preference-editor.tsx`; `frontend/src/components/privacy-controls.tsx`.
- Test: `frontend/src/components/profile-evidence.test.tsx`; `frontend/src/components/preference-editor.test.tsx`; `frontend/src/components/privacy-controls.test.tsx`; `frontend/src/app/dna/dna-client.test.tsx`.

**Interfaces**
- Consumes D1/R1 profile evidence and provenance/freshness envelope from `GET /profile`; D2 `GET /preferences -> {revision,declared_input_revision,facet_weights,timezone,typical_available_minutes}` and `PATCH /preferences {expected_revision,facet_weights,timezone,typical_available_minutes}`; D5 authenticated `GET /me/export` and CSRF-protected `DELETE /me`. `declared_input_revision` changes with timezone/profile declarations, while facet/state revisions invalidate ranking without needless evidence-profile churn; the frontend respects the returned version contract instead of inventing one revision for everything.
- `facet_weights` is the full explicit override map; no override is different from a zero/dislike. `timezone` is an IANA identifier or null, confirmed by the user and stored by D2. `typical_available_minutes` is 15, 30, 60, 120 or null, an explicit declaration independent of measured session duration. Seed context defaults from this declaration only when creating a new user selection, never rewrite historical run context. Use the frozen D2 patch semantics for omitted fields and null resets.
- Produces `fetchEvidenceProfile()`, `fetchPreferences()`, `updatePreferences(input)`, `exportMyData():Promise<Blob>`, `deleteMyData():Promise<void>` in their listed modules. `PreferenceEditor` exposes `onSaved(revision:number):void` so callers mark the previous run historical; saving does not trigger a paid refresh.
- Profile display consumes R1 evidence states, not heuristically inferred frontend truth. The profile header shows computation time, last source observation, versions, coverage and an “inferred from achievements” explanation where applicable. The frozen R1 envelope is `evidence:{schema_version:'evidence-v1',profile_version:string,observations:Observation[],interests:Interest[],unavailable:string[]}`. `Observation` is `{id,label,value:number|string|null,unit:string|null,source_class:'observed'|'declared'|'inferred'|'unknown',sample_size:number,eligible_count:number|null,coverage:number|null,source:string,observed_at:string|null,time_coverage:{from:string|null,to:string|null},computation_version:string,limitations:string[]}`; `Interest` is `{facet,source:'observed_play'|'explicit',supporting_title_count:number,evidence_ids:string[]}`. R1 owns `docs/contracts/fixtures/evidence-v1.json`; D's `.profile.evidence` projection follows exactly that schema. The view maps declarations to “You told us”, observed fields to “Observed”, supported server-generated inference to “Inferred”, and unknown to “Not known”; it never infers a new metric from unrelated observations.

- [ ] Write failing tests with observed playtime, inferred trait, unknown session duration, no recent observations, an empty trait vector, timezone unconfirmed, changed preference and revision conflict. Remove the implicit `DEMO_PROFILE` fallback from `GamerDNACard`: require a real profile prop; demo fixtures belong only in tests.

```tsx
it("shows unknown session duration without promoting the achievement estimate", () => {
  render(<ProfileEvidence profile={evidenceProfileFixture({ evidence: {
    schema_version: "evidence-v1", profile_version: "profile-v2",
    observations: [{ id: "measured_session_duration", label: "Session duration",
      source_class: "unknown", value: null, unit: "minutes", sample_size: 0,
      eligible_count: null, coverage: null, source: "no_session_telemetry",
      observed_at: null, time_coverage: { from: null, to: null },
      computation_version: "profile-v2",
      limitations: ["Unlock bursts do not measure play sessions"] }],
    interests: [], unavailable: ["session_duration"],
  } })} />);
  expect(screen.getByText(/session duration.*not known/i)).toBeVisible();
  expect(screen.queryByText(/average session:.*hours/i)).not.toBeInTheDocument();
});

it("retains a correction draft on a revision conflict", async () => {
  updatePreferencesMock.mockRejectedValue(new ApiError(409, "Profile changed in another tab"));
  render(<PreferenceEditor initial={preferencesFixture({ revision: 3 })} />);
  await userEvent.selectOptions(screen.getByLabelText("Competitive games"), "prefer_less");
  await userEvent.click(screen.getByRole("button", { name: "Save corrections" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/changed.*review/i);
  expect(screen.getByLabelText("Competitive games")).toHaveValue("prefer_less");
});
```

The typed fixture factories import D/R-owned shared JSON and include the frozen required fields. R1 supplies the evidence fixture, D supplies private API envelopes, and U owns only test adapters. Test user choices against server-provided allowed facets and the mapped values frozen in D2; do not create hidden ranking controls in the browser.

- [ ] Run red: `pnpm test -- src/components/profile-evidence.test.tsx src/components/preference-editor.test.tsx src/components/privacy-controls.test.tsx src/app/dna/dna-client.test.tsx`.
- [ ] Replace current `deriveArchetype` personality assertions with evidence-qualified summaries. Show “Observed”, “Inferred”, “You told us” and “Not known”; explain an individual trait via its sources and observation time. Show a trait index only if documented as an index, never a completion percentage or likelihood. A missing metric is `null`/unknown rather than a zero-width trait. Avoid weekday/time preference claims until timezone is confirmed. Display stale data with exact observation dates.
- [ ] Implement corrections with explicit “Prefer less / No override / Prefer more” options using D2's supported facet range, plus confirmed IANA timezone and declared typical time; save the complete map and revision. On 409 refetch latest alongside the retained draft, show which values changed, and provide deliberate reapply/save against the new revision. On failure keep the draft. Save confirmation explains that the next free version-key run uses the correction and historical reports retain their original evidence.
- [ ] Implement private JSON export with a download from `/me/export`, no public URL; implement clearly named “Delete my Hyperion data” confirmation that describes scope and backups' retention policy from D5. Confirmation is a product destructive-action control, not an agent permission gate. After success clear local account/run state and show signed-out home; on failure retain state and provide retry. Do not promise Steam account deletion or immediate erasure from retained backups.
- [ ] Run green, `pnpm typecheck` and `pnpm lint`. Review checks evidence state, semantic copy, revision conflict behavior, UTC/IANA handling, secrets/IDs absent from downloaded filenames and unauthorized export/delete errors.

**Acceptance:** The user can see what is known, inferred or missing; correct supported preferences; confirm display timezone; export their own private data; and delete it without false claims about Steam or backups.

**Rollback:** Revert display/editor changes, preserving stored corrections and exports/deletion backend. Never reconstruct user choices from old inferred profile fields. Public/share features remain absent.

## U3 — Canonical decision, context and persisted runs

**Files**
- Modify: `frontend/src/app/recommend/page.tsx`; `frontend/src/app/decision-report/decision-report-client.tsx`; `frontend/src/components/decision-card.tsx`; `frontend/src/components/recommendation-card.tsx` (remove misleading score/confidence display from any retained rendering).
- Create: `frontend/src/lib/decision-api.ts`; `frontend/src/components/decision-context.tsx`; `frontend/src/components/decision-options.tsx`; `frontend/src/components/run-provenance.tsx`.
- Test: update `frontend/src/app/decision-report/decision-report-client.test.tsx`; create `frontend/src/components/decision-context.test.tsx`, `frontend/src/lib/decision-api.test.ts`.

**Interfaces**
- Consumes D3 `POST /recommend/runs` with the exact request below; `GET /recommend/runs/current`, `GET /recommend/runs/{run_id}`. Every successful POST/GET/replay returns `RunEnvelope={run:RunOut;quota:QuotaOut;freshness:RunFreshnessOut}`. `RunOut` contains immutable `run_id`, `created_at`, `impression_id`s, `as_of`, mode/context, versions and R1–R4 decision data. Ranker output is at most 24 unique items plus `lead_app_id`, `alternative_app_ids` (at most two), `owned_app_ids` and `discovery_app_ids` (at most 12 each), all referencing that shared set; D3 projects persisted identities without a second ranking. Context assessment is `{field,requested_value,status:'assessed'|'not_assessed'|'conflict',reason,evidence_ids}` at run/item level. Only `404 {code:'no_saved_run'}` from current permits initial free creation; other failures remain errors, not reasons to create a new run.
- `QuotaOut={limit:number;used:number;remaining:number;resets_at:string}` is live server UTC-day entitlement on all successful responses, including historical retrieval, cache reuse and request-ID replay. `RunFreshnessOut={matches_current_inputs:boolean;stale_reasons:string[]}` is also live; invalidation reason codes are `account_changed|profile_changed|catalog_changed|policy_changed|preferences_changed|game_state_changed|as_of_day_changed|dismissal_changed`. Source age alone never changes input freshness or appears as an invalidation reason: stale unchanged source data is disclosed in notes/sync status with sync guidance. Never store quota/freshness as immutable run content, reuse old envelope counters as current truth, or calculate a quota reset from browser local midnight. A 429 body is `{code:'daily_refresh_quota_exceeded',quota:QuotaOut,retry_after_seconds:number}` with the same Retry-After integer; apply its quota and preserve the visible run.
- Produces `getCurrentRun(signal?:AbortSignal):Promise<RunEnvelope>`, `getRun(runId:string,signal?:AbortSignal):Promise<RunEnvelope>`, `createRun(request:CreateRunRequest,signal?:AbortSignal):Promise<RunEnvelope>`. `CreateRunRequest` is `{request_id:string;mode:Mode;context:DecisionContext;force_refresh:boolean}`. `DecisionContext` has exactly the four globally specified fields. Profile corrections affect the server version key, not client-supplied profile values. `ApiError` preserves typed quota/retry metadata for 429 alongside the generic fields from U1.
- GET current points to the most recently successfully POST-requested run, including cache reuse and idempotent replay. Failed POST and any historical GET do not move it. Immutable `created_at` ordering is not the current-run rule. U3's UI adopts the current response's saved mode/context only if the user has not already applied a newer selection.
- `DecisionCard` receives persisted item+impression identity. U4 later adds the feedback component; U3 owns layout and evidence display. URL `?run=<uuid>` opens that historical run and displays its saved context without re-ranking or charge. `/recommend` redirects to `/decision-report` preserving only validated `run` query; other settings live in the same canonical client/run, not duplicated route state.

- [ ] Add failing tests for current run reuse, missing current run initial creation, legacy route convergence, context save, secondary mode changes, explicit refresh, 429 quota, failed refresh retaining old run, abort/race response, historical report, unknown coverage and fewer than three valid picks.

```tsx
it("changes context for free and charges only an explicit refresh", async () => {
  getCurrentRunMock.mockResolvedValue(runFixture());
  createRunMock.mockImplementation(async body => runFixture({
    run: { ...runFixture().run, context: body.context },
    freshness: { matches_current_inputs: true, stale_reasons: [] },
  }));
  render(<DecisionReportClient />);
  await screen.findByText("Suggested next");
  await userEvent.selectOptions(screen.getByLabelText("Time available"), "30");
  await userEvent.click(screen.getByRole("button", { name: "Apply context" }));
  expect(createRunMock).toHaveBeenLastCalledWith(expect.objectContaining({
    context: expect.objectContaining({ available_minutes: 30 }), force_refresh: false,
  }), expect.anything());
  await userEvent.click(screen.getByRole("button", { name: "Refresh suggestions" }));
  expect(createRunMock).toHaveBeenLastCalledWith(expect.objectContaining({ force_refresh: true }), expect.anything());
});
```

- [ ] Run red: `pnpm test -- src/app/decision-report/decision-report-client.test.tsx src/components/decision-context.test.tsx src/lib/decision-api.test.ts`.
- [ ] Add correction/navigation tests: GET current returns a saved run with `freshness:{matches_current_inputs:false,stale_reasons:['preferences_changed']}`; StrictMode mount performs exactly one deduplicated `force_refresh:false` POST for the selected mode/context, renders corrected output and unchanged live quota. Repeat after a correction in another tab then focus, after game-state save, and after reload/navigation back from `/dna`; there must be an actual free regeneration, not merely a new label on the old list. If regeneration fails, retain the old report with visible stale reasons and Retry using the same nonforced operation ID, and prevent late old output from replacing a newer selection.
- [ ] Add live-envelope tests: replay request A after another tab's successful forced request B returns A's unchanged immutable run with live `used:2,remaining:1`; update visible counters without altering A's historical context. On the next UTC day GET/replay returns `used:0,remaining:3` and a new reset date, with the immutable run unchanged. A live historical freshness mismatch must never auto-generate; only “Use current profile” sends the free POST. Test a quota 429 updates remaining/reset/Retry-After while preserving cards and gives no upgrade claim.
- [ ] Add the no-loop source-age regression: current run was generated today from unchanged >7-day-old source data, `matches_current_inputs:true`, no stale reasons, source warning present. Repeated GET/focus/navigation must show sync guidance and cause zero automatic POSTs. A later successful sync increments the captured version, returns `matches_current_inputs:false` once and produces one deduplicated free regeneration. Assert cached reuse/replay may make an older-created run the current server pointer; the client renders that returned run and does not sort saved reports by creation date to override it.

```tsx
import { StrictMode } from "react";

it("regenerates changed inputs once and keeps live quota outside immutable content", async () => {
  const saved = runFixture();
  getCurrentRunMock.mockResolvedValue({ ...saved,
    freshness: { matches_current_inputs: false, stale_reasons: ["preferences_changed"] },
  });
  createRunMock.mockResolvedValue(runFixture({
    run: { ...saved.run, run_id: NEXT_RUN_ID },
    quota: { limit: 3, used: 2, remaining: 1, resets_at: "2026-10-16T00:00:00Z" },
    freshness: { matches_current_inputs: true, stale_reasons: [] },
  }));
  render(<StrictMode><DecisionReportClient /></StrictMode>);
  await waitFor(() => expect(createRunMock).toHaveBeenCalledTimes(1));
  expect(createRunMock).toHaveBeenCalledWith(expect.objectContaining({ force_refresh: false }), expect.anything());
  expect(await screen.findByTestId("run-provenance")).toHaveAttribute("data-run-id", NEXT_RUN_ID);
  expect(screen.getByText(/1 refresh remaining/i)).toBeVisible();
});
```

`NEXT_RUN_ID` is a synthetic UUID constant in this test. Unit test setup mocks `useAccountScope` with the shared synthetic `.identity`, epoch 1 and checking false, so it exercises the real current-run state machine without requiring a browser login. Q1 separately exercises real account context/auth. The fixture adapter receives envelope overrides, not a bare context/score object; `RunOut` and quota/freshness are asserted independently.
- [ ] Implement `decision-api.ts` using U1 transport. Generate one request ID at user action/initial-run intent, retain it across network retry and CSRF retry. Deduplicate initial-run creation across StrictMode effect replay using a module-level in-flight map keyed by exact `accountIncarnation`, session epoch, mode and normalized context; clear this map on scope invalidation/logout/deletion. Capture incarnation+epoch for each operation and ignore a response if either now differs, even if its network request could not be aborted. An uncertain network failure retries the same ID/payload only within the same account scope; account switch/recreation requires a new operation ID and fresh authenticated GET. A changed payload gets a new ID. A 409 payload mismatch is a surfaced client defect, never an automatic paid replacement. No Steam ID or incarnation is sent as authoritative identity to run/event creation; the server session remains authoritative.

```ts
const body: CreateRunRequest = {
  request_id: crypto.randomUUID(), mode: selectedMode,
  context: draftContext, force_refresh: false,
};
// Keep `body` with the pending operation; Retry sends this exact object again.
await createRun(body, controller.signal);
```

- [ ] Build context controls with “Any”/no limit defaults and an Apply button so every keystroke does not generate. Put modes in “How suggestions are ranked” details. Every applied field shows the returned assessed/not_assessed/conflict result with a reason; “Social preference not assessed: no reliable mode evidence” is visible even when results exist. A conflict is not styled as a match and offers a deliberate change-context/explore-anyway choice. Minutes and energy are not_assessed in V1; discovery controls mix, and social assesses only supported mode compatibility. A time choice cannot be called “fits 30 minutes” based solely on HLTB campaign hours.
- [ ] Render R's lead then two alternatives with owned/discovery labels and compact why/risk/evidence. Show explicit “No supported lead yet” if no valid candidates; never pad with random or disallowed games. Candidate lists remain optional expandable details, capped at 12 each. Remove `{score}%`, `HIGH` and “High confidence”; display evidence completeness as source coverage with caveats, not probability. Link only fixed HTTPS Steam app URLs derived from numeric app IDs; broken covers have a useful fallback.
- [ ] Separate viewing from generation. Current mount/revisit/focus first uses free GET; if no current run, create once for free; if the envelope reports actual changed versions/digests/day/policy inputs, perform one deduplicated `force_refresh:false` POST for current selected mode/context. Context/mode changes and explicit correction callbacks use the same free path. Unchanged stale source data shows its warning and sync action and never triggers regeneration by itself. Bound automatic regeneration to once per observed invalidated input signature and account scope until inputs genuinely change or the user retries; no GET→POST loop is allowed. Explicit `?run=` history always displays the saved report plus live freshness warning unchanged until “Use current profile”; never auto-regenerate it on mount/focus. The named refresh button alone sends true. Render remaining refreshes/reset from the latest live quota response; after visibility resume/UTC reset refetch rather than locally inventing counters. While generating retain prior cards with pending/stale status, and preserve them with actionable failure text if generation fails. A sequence token plus AbortController and account scope ensure late responses cannot replace selected context. Historical reports retain original versions, context, explanation and date.
- [ ] Pass `onInputsChanged():void` from the canonical client to U4 card/state controls so successful game-state/dismissal changes invoke U3's current free revalidation path. A user viewing explicit history keeps that historical report until deliberate “Use current profile”. U2 preference saves are caught by current-page mount/focus/navigation revalidation; no hard refresh or paid button is needed for corrections to take effect.
- [ ] Run green and type/lint. Review checks an actual two-tab/reload race and the visible entitlement copy against D3. Confirm all old route/card tests are updated for truthful behavior, not simply deleted.

**Acceptance:** A user gets one lead and two relevant alternatives, understands ownership/evidence and context coverage, returns to the same run for free, and pays quota only for one deliberate successful refresh.

**Rollback:** Revert U3 behind canonical navigation if necessary, but do not restore the charged-on-mode-change behavior. Preserve run IDs/historical records; a safe fallback is read-only current-run display with refresh disabled until fixed.

## U4 — Honest intent, reported outcomes and library corrections

**Files**
- Modify: `frontend/src/components/decision-card.tsx` and `frontend/src/app/decision-report/decision-report-client.tsx` (serial integration after U3); `frontend/src/components/exclusions-list.tsx`; update `frontend/src/components/decision-card.test.tsx`.
- Create: `frontend/src/lib/feedback-api.ts`; `frontend/src/lib/game-state-api.ts`; `frontend/src/components/decision-feedback.tsx`; `frontend/src/components/game-state-editor.tsx`; `frontend/src/components/reported-outcome.tsx`.
- Test: `frontend/src/components/decision-feedback.test.tsx`; `frontend/src/components/game-state-editor.test.tsx`; `frontend/src/lib/feedback-api.test.ts`.

**Interfaces**
- Consumes D4 `POST /recommend/runs/{run_id}/events {event_id,impression_id,kind,note?,reason?,scope?}`; strict server-bound impression identity; D2 `GET/PATCH /library/games/{app_id}/state` revision/state contract. `reason` and `scope` are valid only for `dismissed`. Reason is `not_tonight|not_interested|wrong_subgenre|wrong_combat_style|too_old|already_known|already_played_elsewhere|other|null`; scope is `this_run|until_tomorrow`, default `this_run`.
- Event kinds: `intended_play`, `intended_buy`, `intended_wishlist`, `started_reported`, `enjoyed_reported`, `returned_reported`, `bought_reported`, `wishlisted_reported`, `dismissed`, `why_opened`, `store_opened`, `impression_visible`. No client score, displayed ranking explanation, rank or verdict; the optional dismissal reason is a distinct bounded user declaration.
- `GET /recommend/runs/{run_id}/events` returns caller-owned persisted events including dismissal reason/scope/expiry; the immutable run itself never changes its original lead. U4 composes run+event history to derive the current visible subset on reload. Cross-user event read returns 404. Shared fixture `.event_examples.dismissed_this_run` and `.dismissed_until_tomorrow` are D4-owned.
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

## Q1 — Isolated browser journeys and blocking CI

**Files**
- Modify: `.github/workflows/ci.yml`; `frontend/package.json`; `frontend/pnpm-lock.yaml` (single dependency/lockfile owner).
- Create: `frontend/playwright.config.ts`; `frontend/tests/e2e/onboarding-decision.spec.ts`; `frontend/tests/e2e/ownership-privacy.spec.ts`; `frontend/tests/e2e/dna-card-xss.spec.ts`; `backend/tests/e2e_provider_app.py`; `backend/tests/test_e2e_isolation.py`; `scripts/e2e.sh`; `infra/docker-compose.e2e.yml`; `docs/testing.md`.
- Consumes early P0/D1a `scripts/test-data-up.sh`, `scripts/test-data-down.sh`, `infra/docker-compose.test-data.yml`, strict DB guard/fixture seeding, D2–D5 API and U1–U4 UI contracts. The early provisioning seam exists before Q1 and unlocks D1a/other required SQL tests; D1a never depends on a completed Q1 browser harness. Q1 orchestrates the same seam later and does not replace its ownership or create a competing DB fixture.

**Interfaces**
- Produces `pnpm test:e2e` and `bash scripts/e2e.sh`. The runner calls the early P0/D1a test-data provisioning scripts to create the guarded per-run PostgreSQL/Redis project; `infra/docker-compose.e2e.yml` supplies only browser/API/worker test overlay configuration and never duplicates datastores. Generate a cryptographically random 12-character lowercase hexadecimal run ID and matching project/run metadata; DB name must match `^hyperion_test_[0-9a-f]{12}$`. Worker/API/test processes use that same run DB, synthetic credentials and isolated Redis. No fixed test DB name, production `.env`, volume names or external Steam/LLM credentials are used. Network provider access is disabled/mocked. Cleanup delegates to the matching early teardown seam with verified run/project metadata.
- `backend/tests/e2e_provider_app.py:create_test_app()` imports the real `create_app()` and installs a test-only HTTP transport for the outbound Steam `check_authentication` response plus deterministic provider ingestion. The actual `steam.verify_callback` function, signed-field/return-to/endpoint/timestamp validation, callback nonce verification/consumption, actual Redis-backed session creation, real DB ownership, cookies, CORS and CSRF remain exercised. No route accepting `steam_id`, production environment switch or auth bypass enters `backend/src`. The test application import refuses a database failing D1's test-DSN guard.
- Freeze the concrete mock OpenID contract against `auth/steam.py`: only outbound provider validation is mocked; malformed nonce, wrong return URL and replay still fail. To avoid browser dependence on an actual Steam page, the test fixture redirects login to a local mock provider and back with a structurally valid synthetic signed response. The fixture must not change production URL validation rules.

- [ ] Add red isolation tests before browser setup. Attempt production-like DB name/host, empty DSN and missing explicit test sentinel; assert factory/runner refuses before a connection. Assert production application routes exclude every test mock-provider route.

```python
def test_e2e_factory_refuses_non_test_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@db/hyperion")
    with pytest.raises(RuntimeError, match="isolated test database"):
        create_test_app()

def test_production_has_no_test_login():
    paths = {route.path for route in create_app().routes}
    assert not any(path.startswith("/__test") for path in paths)
```

- [ ] Run red: from `backend`, `uv run pytest tests/test_e2e_isolation.py -q`; implement test-only provider and runner only after confirming guard ownership with D1a. D1a must have replaced the unsafe broad-skip/drop-all fixture in `backend/tests/ingestion/conftest.py` before any complete ingestion suite executes. API/data/ingestion/E2E consume that same strict disposable-DB guard; Q1 does not create a permissive parallel fixture.
- [ ] Add pinned-compatible Playwright development dependency using the existing pnpm lockfile in execution, Chromium setup in CI, deterministic fixtures with at least two users, partial privacy, stale data, missing evidence, Unicode/malicious titles, owned/discovery games and empty candidate pool. The test runner explicitly upgrades only its disposable DB. It traps cleanup for its own uniquely named project/volumes after validating the project name; it never runs a broad Docker prune or removes existing Hyperion volumes.
- [ ] Start the test factory from `backend` with `uv run uvicorn e2e_provider_app:create_test_app --factory --app-dir tests --host 127.0.0.1 --port 18000`; configure only synthetic env with `FRONTEND_URL=http://127.0.0.1:13000`, matching OpenID callback/realm, test-only local provider endpoint and secure-cookie false for loopback HTTP. Build frontend with `NEXT_PUBLIC_API_URL=http://127.0.0.1:18000` and serve port 13000; set Playwright `baseURL` to that origin. The runner checks both readiness URLs and refuses port collisions rather than attaching to an existing service. The HTTP mock rejects every unmatched outbound provider request. Test token is attached only to the test evidence request, not browser navigation or artifacts.
- [ ] Add browser journey assertions over actual HTTP/database state, not mocked frontend methods:

```ts
test("connects, syncs, corrects and chooses without incidental quota", async ({ page, request }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Connect Steam" }).click();
  // D1 automatically enqueues first-login sync. Mount only observes it.
  await expect(page.getByText("Profile ready", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Help me choose" }).click();
  await expect(page.getByTestId("lead-pick")).toBeVisible();
  const original = await page.getByTestId("run-provenance").getAttribute("data-run-id");
  await page.reload();
  await expect(page.getByTestId("run-provenance")).toHaveAttribute("data-run-id", original!);
  await page.goto("/recommend");
  await expect(page).toHaveURL(/\/decision-report/);
  await expect(page.getByText(/3 refreshes remaining/i)).toBeVisible();
  await page.getByRole("button", { name: "Playing tonight" }).first().click();
  await expect(page.getByText(/plan saved/i)).toBeVisible();
  await page.getByRole("link", { name: "Review my profile" }).click();
  await page.getByLabel("Competitive games").selectOption("prefer_less");
  await page.getByRole("button", { name: "Save corrections" }).click();
  await expect(page.getByText(/corrections saved/i)).toBeVisible();
  await page.getByRole("link", { name: "Help me choose" }).click();
  await expect(page.getByTestId("run-provenance")).not.toHaveAttribute("data-run-id", original!);
  await expect(page.getByText(/3 refreshes remaining/i)).toBeVisible();
  // Test-only readback queries isolated fixture DB; it does not invent a production route.
  const evidence = await request.get("http://127.0.0.1:18000/__test/evidence");
  expect(await evidence.json()).toMatchObject({ intent_count: 1, reported_start_count: 0 });
});
```

`/__test/evidence` exists only in the guarded test factory, requires its random test-run token, returns counts for the synthetic test user and is excluded from the production app. Browser code never includes real cookie values in assertions/artifacts.

- [ ] Add cases for keyboard-only context/correction/feedback, 375px and 1280px widths, reduced motion, privacy-settings recovery, failed generation with no charge, duplicate explicit refresh with one charge, CSRF retry with identical IDs, current-run 404 vs 503, session expiry, another user's run/export/event access denied, schema-rejected context, visibly unsupported context and explicit conflicts, unknown session duration, timezones crossing midnight, no score/confidence probability, harmful title rendered as text and no JavaScript external URL. Capture a screenshot of lead, profile and privacy states; assert no horizontal overflow.
- [ ] Add an erasure/relogin browser regression: retain the synthetic old cookie only in test-process memory, inject a Redis session-cleanup failure through the guarded test fixture, erase the account, and log in again as the same synthetic Steam user. New `/me` must return a fresh account incarnation and the new login must work; replaying the old cookie must fail even though a stale Redis session record survived. The browser must show no old profile/preferences/run/events when the identity string is the same but incarnation differs. Confirm backend D5 directly tests the database account-generation fence; an empty browser cache alone is not evidence of server protection. Do not attach cookies or test fault tokens to traces/reports.
- [ ] Add actual API/browser envelope regressions: same-session tab B spends a refresh, tab A replays its earlier request and then displays live remaining/reset with the same original run; use the test-only injected clock to cross UTC midnight and prove live counts reset without changing historical content. Test a saved-run GET with changed preference/state followed by exactly one free POST and materially corrected output, then reload/focus with unchanged old source data and assert zero automatic POSTs. Historical `?run=` never regenerates automatically even when stale. Clock control exists only inside the guarded test factory and does not change host/production time.
- [ ] Extend CI frontend job with `pnpm test`; add PostgreSQL16/pgvector and Redis integration/browser job running `bash scripts/e2e.sh`, plus the full backend suite. Expand path triggers to `infra/**`, `scripts/**`, `docs/SECURITY.md` and browser configuration. On failure upload sanitized Playwright report/screenshots (short retention); traces remain disabled around auth and no cookies/storage state or request headers are uploaded. Preserve security workflow gates. Use `uv run mypy` from configured `backend` packages, not the stale `mypy hyperion` Justfile spelling.
- [ ] Run `uv run pytest -q`, lint/format/mypy and frontend `pnpm test`, `pnpm lint`, `pnpm typecheck`, `pnpm build`, then `bash scripts/e2e.sh`. Record exact totals and failures; reproduce/classify the historical two failures and fix any blocking regression in its owning task before release. Do not call the full suite green from the targeted baseline.

**Acceptance:** CI blocks regressions in the complete happy path, ownership/privacy, quota idempotency, race recovery and truthful evidence. Mock login proves the application's flow only; live Steam verification is separately required in Q3.

**Rollback:** Revert the new CI/harness changes if tooling fails without changing application auth. Browser verification remains an open release gate until repaired; do not silently mark it waived.

## Q2 — Repeatable private launch, restore and operational signals

**Files**
- Create: `backend/Dockerfile`; `frontend/Dockerfile`; `backend/.dockerignore`; `frontend/.dockerignore`; `infra/docker-compose.private.yml`; `scripts/private-up.sh`; `scripts/private-down.sh`; `scripts/restore-drill.sh`; `scripts/private-smoke.sh`; `docs/private-operations.md`.
- Create: `scripts/tests/assert_private_config.py`.
- Modify: `scripts/backup.sh`; `scripts/restore.sh`; `Justfile`; `backend/src/hyperion/observability/logging.py`; `backend/src/hyperion/observability/middleware.py`.
- Test: `backend/tests/security/test_no_secret_leak.py`; `backend/tests/observability/test_operation_fields.py`; `scripts/tests/private_package.sh`.

**Interfaces**
- Consumes real `/healthz`, `/readyz`; D1 worker entrypoint and job status; D3/D4 immutable operation IDs; existing datastore baseline digests. Produces `just private-up`, `just private-down`, `just private-smoke`, `just restore-drill` and documented per-version env/build inputs. Use an explicit production baseline+private compose invocation, never the dev override implicitly.
- API/web default bind `127.0.0.1:8000` and `127.0.0.1:3000`; datastores have no host ports. Tailnet exposure uses an explicit operator-selected Tailscale serve configuration/origins. Steam `return_to`, frontend origin, cookie Secure/SameSite and CORS must match the actual private endpoint. No public 0.0.0.0 bind/DNS/firewall change.
- Separate `worker` container runs D1's actual queue consumer, with same code image and DB/Redis access; one explicit one-shot migration command precedes API/worker launch. App startup never runs migration automatically.

- [ ] Write red package test checks before launch scripts: compose config has no datastore published ports; API/web only loopback; no dev bind mounts; Docker build contexts cannot include `.env`, `.git`, backups or logs; app image uses non-root user, frozen lockfile install and a clear revision label. Test with synthetic env only and redact interpolated secrets from output.

```bash
# scripts/tests/private_package.sh uses synthetic, isolated env values.
docker compose --env-file infra/.env.test-private \
  -f infra/docker-compose.yml -f infra/docker-compose.private.yml config --format json \
  | python scripts/tests/assert_private_config.py
# assert_private_config.py is created by Q2 alongside this test and checks service bindings,
# read-only secret mounts, required worker/readiness conditions and absent datastore ports.
```

The config assertion script consumes synthetic resolved config and prints assertion names only, never the config body. File presence alone is insufficient: its checks must reject deliberate bad published-port/context/worker fixtures.

- [ ] Package backend with `uv sync --frozen --no-dev`; package web with `pnpm install --frozen-lockfile`, build and `pnpm start`, preserving build-time `NEXT_PUBLIC_API_URL`. Pin image revisions/digests consistently with repository policy; do not weaken existing digest pins. Include sentence-transformer model artifact preparation in build/controlled setup with a pinned model revision and checksum, or fail with an explicit missing-artifact message before serving decisions; do not depend on an undocumented first-request download. Build on target architecture and record image digests; set stop grace period so accepted worker jobs are resumable after restart.
- [ ] Implement explicit operations recipes with no auto-install/decrypt/production migration. `private-up` validates prerequisites and secrets presence without printing them, checks migration head and fails with the exact one-shot migration command if behind, starts DB/Redis/API/web/worker, waits readiness and prints private URLs. `private-down` stops only this project without removing volumes. `private-smoke` checks readiness and sanitized sync/run availability without creating a paid run or external write. Document Windows Git Bash and Linux commands against the selected checkout.
- [ ] Parameterize backup/restore target container/database/project explicitly; retain conservative defaults for existing callers but require a named target for drill. Add `pipefail` inside container shell dump/restore pipelines as well as outside; the current scripts can hide `pg_dump`/`gunzip` failures. Validate archive filename stays in `/backups` (no absolute user path or `..`), fail hard on database/table-check errors instead of treating them as an empty DB, forbid nonempty restore unless an exact target-specific confirmation is supplied, and avoid logging secrets. A dry-run displays resolved target identity only.
- [ ] Implement restore drill with separate generated 12-lowercase-hex IDs for source and target, databases `hyperion_test_<sourceid>` and `hyperion_test_<targetid>` in dedicated Compose projects tagged `purpose=restore-drill`, matching D1a run/project metadata. Refuse source=target or any nonmatching database name. Seed synthetic user/preferences/run/impression/events, write an actual compressed dump, checksum, restore into the clean target and check semantic row counts+FKs; compare run/report versions and confirm events still bind to restored impressions. Restart API/worker against this isolated restored target and verify authenticated retrieval. Never use `FORCE=1` against the existing Hyperion database. Destructive cleanup is limited to the verified generated project names.

```bash
just restore-drill
# Must report: source=hyperion_test_<sourceid>, target=hyperion_test_<targetid>, archive checksum,
# users/preferences/runs/impressions/events counts, migration revision, retrieval PASS.
# Exit nonzero on corrupted archive, wrong target, missing rows or failed foreign keys.
```

- [ ] Extend log processors to mask Cookie, Set-Cookie, Authorization, CSRF and provider key/query fields, nonce/callback URLs and free-text feedback notes; current query-key masking alone is insufficient for new events. Emit operation ID, pseudonymous user reference, run/job ID, version key, duration, terminal status and bounded error category. Do not emit recommendation payloads or whole settings. Test fake secret sentinels across login failure, sync retry, event note and narrator failure.
- [ ] Expose private operational summaries through structured logs and existing status surfaces: queued/running/failed/stalled sync counts, oldest job age, last-success freshness, provider retry/error categories, cache-hit/generation duration, duplicate request/event replay count, successful quota spend and failure-without-spend. Define “stalled” as no heartbeat for more than D1's lease timeout, not an arbitrary user-visible progress percentage. Record counts with no user ID metric labels. A private runbook gives commands to inspect each and the action to retry/coalesce/rollback; no external monitoring service is required for Stage A.
- [ ] Execute package config test, isolated restore drill, cold start, process restart during sync, persisted-run retrieval after restart and deliberate provider outage. Fresh review checks the deployment has not inherited host dev ports or production-default credentials, and backup data is not shipped inside artifacts. Document local backup volume is not host-loss recovery; require an encrypted operator-owned off-host copy before relying on a private remote host for irreplaceable data, and rehearsal from that copied archive before public release.

**Acceptance:** One documented private command starts the whole fixed-revision stack; failures are diagnosable without secrets; migrations are deliberate; prior runs survive restart; an isolated restore is proven with retrieval and recorded duration/size. Local package success alone does not prove the deployed Tailnet origin/cookie/login setup.

**Rollback:** Retain previous image digests and explicit compose inputs. Stop worker/API, back up before migration, deploy compatible previous images only if schema compatibility is demonstrated; otherwise roll forward or restore the verified backup to a separate target and deliberately repoint. Never run automatic migration downgrades or overwrite production to “test rollback”. Preserve all raw data and backups.

## Q3 — Versioned evidence, live operator proof and release gates

**Files**
- Modify: `docs/SECURITY.md`; `README.md`; `docs/PM_BRIEF.md`; `docs/hyperion_master_execution_plan.md`.
- Create: `docs/releases/private-release-checklist.md`; `docs/releases/private-study.md` (template only, then handed serially to R6c); `docs/releases/report-schema.json`; `scripts/release-report.py`; `backend/tests/test_release_report.py`; per-run `docs/releases/reports/<UTC-date>-<revision>.json` and sanitized evidence attachments.
- Consumes R6a frozen pre-change baseline and R6b replay evaluation, Q1 exact full-suite/browser results, Q2 packaging/restore report, D task security-amendment requirements and real user-reported outcomes. No task completion fabricates pilot evidence.

**Interfaces**
- Report schema version 1 requires `revision`, `dirty`, `generated_at_utc`, `environment`, `test_totals`, `known_failures`, `browser_mock_provider`, `steam_operator_proof`, `versions:{profile,catalog,scorer,config,schema}`, `evaluation_artifact`, `data_as_of`, `backup_restore`, `private_network_checks`, `security_claims`, `product_outcomes`, `limitations`. Raw account IDs, cookies, provider keys and feedback text do not enter shareable reports. `release-report.py` validates supplied structured evidence; it cannot turn missing fields into passes.
- `product_outcomes` separates intended picks, user-reported started/bought/returned/enjoyed and legacy ambiguous events. Acted-on gate counts only evidenced user-reported actions with run/impression references and date, plus whether the user says the recommendation was useful/new to them. A click is never the author's successful outcome.
- Gate results are separate: `M2_private_technical`, `M3_personal_efficacy`, `M4_friend_transfer`, and `public`, each with passed/failed/not_assessed plus evidence references. `private_release_ready` means M2 only; it does not require two weeks or three real outcomes. Q1 proves the outcome UI's capability with synthetic data, not actual efficacy. `public_release_ready` is an informational assessment of all required later evidence, never permission to deploy, bill or invite. Public scope remains a separate user decision even if technical checks pass.

- [ ] Write red report validation tests proving missing live Steam proof, test failures, expired/stale data disclosure, absent restore proof and ambiguous outcomes produce `private_release_ready:false` or `public_release_ready:false` as applicable. Record unknown as unknown, never false green.

```python
def test_intention_does_not_satisfy_acted_on_gate():
    report = complete_private_report_fixture()
    report["product_outcomes"] = [{"kind": "intended_play", "run_id": "fixture-run"}]
    evaluated = evaluate_release(report)
    assert evaluated["acted_on_count"] == 0
    assert evaluated["public_release_ready"] is False
```

`evaluate_release(report:dict)->dict` belongs to `scripts/release-report.py`; fixtures live in its test and satisfy all other mandatory schema fields so the test isolates the gate.

- [ ] Reconcile SECURITY.md line by line against actual code and planned changes. Mark each cited defense implemented+test path, missing+blocking, or explicitly deferred with the stage gate. Replace nonexistent SafeText/OG/CSP/share assertions with truthful current state and implemented mitigations; do not lower requirements by documenting absence as acceptance. Reconcile export/delete with D5, dynamic tenancy/sync with D1, persisted runs/events with D3/D4, auth test isolation with Q1, new logging/packaging/restore with Q2. Update private/public roadmap checklists without claiming completion from old PM prose.
- [ ] Run integrated verification at the selected exact revision. Record every command and result, test totals, full-suite failures and a link to CI artifacts. Compare R6a/R6b fixed-corpus before/after ranking metrics, candidate diversity/coverage and prohibited-case regressions with configured gates. Include the existing real-library top-20 read demanded by the roadmap, using a fresh authorized snapshot and safe report redaction; it is qualitative evidence with date/version, not calibration. If fresh Steam data is unavailable, label the old May snapshot and block freshness claims.
- [ ] Complete the live private Steam operator proof: actual private origin → Connect Steam → real Steam login → return/session/cookie → sync → profile evidence/correction → canonical decision → intent → logout invalidation. Automate application-side checks and screenshots. Ask the operator only to complete real credentials/2FA/captcha when necessary; never request or record those secrets. Record proof time/origin/revision and sanitized outcome. A test-only mock-provider pass is insufficient, and no production auth bypass may be added to finish this gate. Real started/enjoyed/returned outcomes are collected when they happen during the study, not fabricated to close the technical gate.
- [ ] Check private deployed binding/perimeter with read-only inspection: expected Tailnet/local API/web reachability, no public datastore/API ports, Redis unauthenticated rejection and authenticated success (secret via protected env, not command output), `/readyz`, correct origin/cookie flags and rotation away from example values. No public DNS or firewall changes are performed as part of this private release.
- [ ] Generate private release report using `python scripts/release-report.py --input <sanitized-evidence.json> --output docs/releases/reports/<date>-<revision>.json`. Validate against `report-schema.json`. Mark private release ready only when complete UI/core/security tests, actual browser flow, live Steam proof, useful current data, package smoke, no known blocking failures and restore rehearsal all pass. If an operator-only step remains, deliver the exact pending evidence checklist and keep the flag false.
- [ ] Create the two-week private study worksheet template: for each selected run/impression fields capture whether the game was already known, whether Hyperion influenced the choice, actual tried/bought date, enjoyment, later return, and factual reasons when a pick was wrong or too obvious. Hand execution, actual outcome collection, day-14 analysis and conclusions to R6c; Q3 only consumes its versioned report. Preserve zero outcomes honestly. R6c assesses the three attributable unexpected acted-on picks gate and separate enjoyment/return; failure triggers focused diagnosis rather than billing or recruitment. M4's invite-only transfer study targets 3–5 different-taste users after M2/M3, using editable preferences, their own sync and privacy/export/delete path, per-user transfer results and a support contact. No reminders, invitations or external messages are sent merely because this study document exists.
- [ ] Preserve roadmap gate distinction: engineering completion permits private validation, not public signups. Public launch additionally requires the existing at-least-three acted-on recommendations gate and every SECURITY.md §7 condition, including public ingress/proxy hardening, rate/load isolation, export/erasure, XSS/CSP/HSTS and relevant observation period, dependency scans and second-pair security review. Do not invent finance/business approvals. Stripe/paid entitlements are scoped separately after the gate; B2B requires explicit consent/provenance/aggregation design and actual customer validation, not telemetry accumulation alone.
- [ ] Record U5 as optional post-core private PNG scope, separately from D5 JSON export already shipped in U2. Public share route/OG card requires explicit per-artifact user consent, revocable links, authorization and hostile/XSS fixtures and its own public exposure/privacy review. It is not silently enabled by the private package or PNG export.

**Acceptance:** A reader can determine exactly what was verified, against which code/data/model versions, what remains unknown and whether private/public gates are met. The release narrative no longer treats stale tests, a generic error message, intent or attractive DNA copy as product proof.

**Rollback:** Report regressions as a new versioned report; never edit prior evidence to erase a failed result. Pause private distribution when a blocking issue is found; use Q2's image/data rollback procedure and keep public gates closed.

## U5 — Optional private Gamer DNA PNG after the core journey

**Priority/dependencies:** After U2, M2 private technical gate and Q1's Chromium harness; may be scheduled after the two-week study if it would delay core use. This M3 optional task does not depend on human study conclusions or pilot model/provider credentials and cannot delay M2. It is part of the DNA vision, not a first-private-release blocker. Public sharing remains excluded.

**Files**
- Create: `frontend/src/lib/profile-png.ts`; `frontend/src/components/profile-download.tsx`; `frontend/tests/e2e/profile-download.spec.ts`.
- Modify: `frontend/src/app/dna/dna-client.tsx` (serial integration after U2; no concurrent owner).
- Test: `frontend/src/components/profile-download.test.tsx`.

**Interfaces**
- Consumes the corrected U2 evidence display model, not the old `DEMO_PROFILE` or hidden raw account record.
- Produces `renderProfilePng(profile:ExportableProfile):Promise<Blob>` and `<ProfileDownload profile={profile}/>`; `ExportableProfile` contains only visible factual summaries, supported traits, source-as-of date, limitations and an optional user-entered display label. Default label “My Gamer DNA”; no raw Steam/account ID or private note.
- Exact export model in `profile-png.ts`: `type ExportableProfile={displayLabel?:string;asOf:string|null;facts:Array<{label:string;value:string;sourceClass:'observed'|'declared'|'inferred'|'unknown'}>;limitations:string[]}`. The U2 evidence adapter supplies it; `asOf:null` prints “Source date not known”. Export contains no archetype, source ID, account incarnation, event note or hidden raw metric. Canvas layout wraps text, limits the label to 80 visible characters, and if content exceeds the card shows “More detail in your private profile” rather than clipping or inventing abbreviated values.
- Uses browser Canvas 2D/system fonts for a fixed 1200×1600 factual card preserving existing colors/type hierarchy. No remote image/font fetch, screenshot of the whole application, new state library or image-generation service. `canvas.toBlob` errors become a clear retryable message. Include a date and “Observed / inferred / not known” legend; unknown values remain textual, not zero bars. The output is a local download, never an upload or public link.

- [ ] Write a red component test: while generation is pending the button is disabled; a null/toBlob error reports failure; retry succeeds; untrusted display label stays text and filename is a fixed safe `hyperion-gamer-dna.png`.

```tsx
it("downloads locally only after explicit selection", async () => {
  renderProfilePngMock.mockResolvedValue(new Blob(["fixture"], { type: "image/png" }));
  render(<ProfileDownload profile={exportableProfileFixture()} />);
  expect(renderProfilePngMock).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Download my DNA as PNG" }));
  expect(renderProfilePngMock).toHaveBeenCalledTimes(1);
  expect(await screen.findByText(/download ready.*stays on this device/i)).toBeVisible();
});
```

`exportableProfileFixture` derives the R/D-owned evidence JSON through U2's display adapter; it never supplies production demo personality claims.

- [ ] Run red: `pnpm test -- src/components/profile-download.test.tsx`; implement the renderer and explicit download button, create/revoke object URLs, keep errors accessible, preserve visible facts and limitations without raw identifiers.
- [ ] Add a real Chromium download test: capture the PNG, decode with browser `createImageBitmap`, assert 1200×1600 and `image/png`, and visually inspect a saved artifact for text clipping/unknown legend/Unicode. Test a long display label and an empty/unknown profile. Intercept network and assert the click sends no upload request; malicious text cannot execute. Screenshots/exports use only synthetic fixtures in CI.

```ts
test("exports a real private PNG without an upload", async ({ page }, testInfo) => {
  await page.goto("/dna");
  const uploads: string[] = [];
  page.on("request", req => { if (["POST", "PUT"].includes(req.method())) uploads.push(req.url()); });
  const filePromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my DNA as PNG" }).click();
  const download = await filePromise;
  expect(download.suggestedFilename()).toBe("hyperion-gamer-dna.png");
  expect(await download.failure()).toBeNull();
  const stream = await download.createReadStream();
  expect(stream).not.toBeNull();
  const chunks: Buffer[] = [];
  for await (const chunk of stream!) chunks.push(Buffer.from(chunk));
  const base64 = Buffer.concat(chunks).toString("base64");
  const size = await page.evaluate(async encoded => {
    const bytes = Uint8Array.from(atob(encoded), char => char.charCodeAt(0));
    const image = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
    return { width: image.width, height: image.height };
  }, base64);
  expect(size).toEqual({ width: 1200, height: 1600 });
  await download.saveAs(testInfo.outputPath("synthetic-gamer-dna.png"));
  expect(uploads).toEqual([]);
});
```

The fixture preloads the synthetic profile before installing the upload assertion; the test uses Node's standard `Buffer` typings already present in the project. Visually review the saved synthetic artifact for readable source date, limits and unknown labels as well as dimensions. The unit mock Blob is not accepted as proof of a valid PNG.
- [ ] Run green plus `pnpm typecheck` and the new `pnpm test:e2e -- profile-download.spec.ts`; fresh review checks fidelity to the underlying corrected profile, absence of ungrounded archetypes and no hidden public endpoint. Record extension result separately in the Q3 versioned report.

**Acceptance:** The user can deliberately download a readable, truthful private card with its data date and unknowns. No external storage/share state is created.

**Rollback:** Remove/disable the download control and renderer; profile reading and private JSON export remain usable. Existing user-downloaded files are not remotely revocable and copy must not imply they are.

## Execution and plan self-review

- [ ] Confirm D/R contract names and frontend TypeScript types from the central spec before first code change; dependent task examples above must use the frozen names, never parallel guesses.
- [ ] Each U/Q task runs its red/green checks, records exact file diff and has an independent review before integration. Shared ownership locks are U1 `api.ts`, U3→U4 `decision-card.tsx`, Q1 dependency lockfiles and Q3 `SECURITY.md`.
- [ ] Re-run only affected checks while iterating; run the complete integrated suite once at Q3 and again only for changes or unresolved failures that justify it. No mocked frontend unit test substitutes for an API/browser/database acceptance test.
- [ ] Stage/commit during a later authorized execution only, using a task-specific commit after green verification and review. This planning session performs no such operations. No push, migration against existing data, deployment or external publication is inferred from the existence of a plan.
- [ ] Self-review coverage: onboarding/privacy/freshness→U1; observed/inferred/unknown/corrections/timezone/export/delete→U2; lead+alternatives/ownership/context/free run identity→U3; separate intent/outcome→U4; isolation/auth/cross-user/E2E/CI→Q1; package/restore/logging/operability→Q2; stale evidence/live proof/stage gates/DNA extension→Q3. No public monetization or new cross-platform engine work is hidden in these tasks.

**Handoff:** The master dispatcher assigns these tasks to implementation/review agents after the user reviews the consolidated plan. This subplan does not authorize implementation now.
