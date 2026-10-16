# Hyperion Trustworthy Private Release — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Dennie has selected delegated execution. The parent coordinates; implementation and independent reviews are assigned to subagents.

**Goal:** Ship a usable private Hyperion that gives defensible recommendations, remembers corrections, and records enough evidence to establish whether it helps people choose games.

**Architecture:** Retain the existing modular application. Add durable per-user sync, versioned evidence profiles, a shared candidate/ranking pipeline, immutable recommendation runs, and distinct intent/outcome events. Deliver one coherent frontend and a reproducible private package before adding small validated semantics/franchise pilots.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy async, Postgres16/pgvector, Redis, Alembic, Next.js15/React19, TypeScript, Tailwind, pytest, Vitest; Playwright is the only planned new development tooling dependency for browser checks.

**Spec:** [Trustworthy Hyperion design](../specs/2026-10-15-trustworthy-hyperion-design.md). Read the design first. This index and the three workstream plans below form one complete implementation packet.

## Global Constraints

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

## Review Focus

1. Private/partial/stale Steam data must preserve prior good records and never masquerade as a new empty library: D1 and U1.
2. Concurrent tabs, duplicate requests and expired worker leases must not duplicate runs/events, lose corrections or charge twice: D1–D4 and Q1.
3. Sparse history and missing catalog metadata must produce unknowns and usable fallbacks, not confident personality labels: R1/R2/R4 and U2.
4. Explicit minority interests, franchise ambiguity and user exclusions must survive every retrieval channel and both old/new surfaces: R2/R3/R5/R6.
5. Erasure during in-flight work, backup restoration and app rollback must not resurrect private records or silently invalidate historical evidence: D5/Q2/Q3.

## 1. Packet map and execution status

| Document | Owns | Start here when |
|---|---|---|
| [Design](../specs/2026-10-15-trustworthy-hyperion-design.md) | Product behaviour, pipeline, shared constraints and release gates | Resolving scope or contract decisions |
| [Data and feedback](2026-10-15-01-data-feedback.md) | D1–D5: sync, schema, preferences, runs, events, privacy | Implementing backend state and provenance |
| [Recommendation intelligence](2026-10-15-02-recommendation-intelligence.md) | R1–R6: evidence, candidates, common ranker, reasons, pilots, evaluation | Implementing or assessing recommendation behaviour |
| [Experience and delivery](2026-10-15-03-experience-delivery.md) | U1–U5 and Q1–Q3: UI, tests, packaging, release proof | Implementing the user journey or checking release readiness |
| [Execution board](2026-10-15-hyperion-execution-board.md) | Task state, dependencies, assignments and results | Resuming after a context reset or handing off |
| [Independent plan review](../reviews/2026-10-15-delivery-plan-review.md) | Cross-workstream contract and dependency review, with closure evidence | Checking the packet before execution |

The user approved continuous delegated implementation through the private technical release. The baseline, sync, profile, preferences, retrieval, events and reviewed ranking/persistence prefixes are integrated; explanations and privacy are in implementation. Follow the current execution board and coordinator checkpoint for exact selected heads and open gates. M1 and M2 remain unproven. Do not request approval between ordinary reversible implementation tasks. Credentials, actual human play outcomes and a later public release are external dependencies, not work that an agent can claim complete.

Planning verification: a separate reviewer raised six concrete contract/dependency gaps (two high, four medium); all six were closed after targeted rereading. The coordinator checked requirement coverage, producer/consumer names, placeholder patterns and local document links. The actual source still matched the recorded baseline when the packet was saved. These are plan checks; the proposed implementation tests have not been run and no product release is claimed.

The design is authoritative for cross-document conflicts. Within implementation detail, the owning producer's typed contract and its shared fixture are authoritative. A contract discrepancy blocks the dependent change until the parent records one decision and updates both consumers; it does not justify two incompatible implementations.

## 2. Release slices

| Slice | Deliverable | Included | Excluded until later |
|---|---|---|---|
| M0 — Reliable baseline | Reproducible source/data/test baseline, safe DB test fixture, frozen API contracts and initial evaluation data | P0; D1 contract/schema prefix; R6 baseline capture | No recommendation-policy promotion |
| M1 — Usable local preview | Sign-in/sync/profile and one saved recommendation, truthful labels, explicit correction path | Vertical portions of D1/D2/D3/R1/R3/R4/U1/U2/U3 | Not a release-readiness claim; incomplete gates remain visible |
| M2 — Private release | Complete core pipeline, events, privacy controls, E2E, package/restore proof, baseline comparison | D1–D5, R1–R4, R6 baseline/replay, U1–U4, Q1–Q3 technical gate | No public signup/billing; no unvalidated pilot influence |
| M3 — Prove usefulness | Two-week study, truthful outcome ledger, optional factual DNA export, pilot evidence | R6 personal study, optional U5, R5 pilot data/evaluation | Pilot flags stay off until gates pass |
| M4 — Test transfer | Invite-only 3–5-player study, generic preferences and per-user operational checks | R6 friend study after personal/technical gates | No code-edited preferences per tester; public launch remains separate |

Finish and demonstrate M1 early, without rebranding it as M2. Visible progress should be a working journey, not a count of branches or tests. M2 is the first distributable private build. M3's two weeks cannot be compressed by more agents.

## 3. Task IDs, dependencies and independently reviewable units

Subtasks marked a/b are scheduling phases of the owning task, not duplicate implementations. Each phase commits a coherent seam and records its tests before dependent work starts.

| ID | Deliverable and sole owner | Required predecessors |
|---|---|---|
| P0 | Baseline, selected checkout, isolated worktrees, evidence/ledger setup — integration agent | Owner review of packet |
| D1a | Early disposable test infrastructure/strict shared guard, schema/contract prefix, profile/preferences/run producer contracts — data agent | P0; R2a contract collaboration; R6a before any live migration/sync |
| R2a | Pure ranking DTO contracts and JSON contract examples — ranking agent | P0; D1a agreement before either contract commit |
| R6a | Standalone schema-0009 read-only exporter and preserved old-engine baseline; private corpus, sanitized fixtures and dataset manifest — evaluation agent | P0; never wait for D5/new ranking/migrations |
| D1b | Durable sync worker, freshness, source versions, profile persistence/invalidation — data agent | D1a; R1 final builder wiring before completion |
| R1 | Evidence profile and removal of fabricated behavioural metrics — ranking agent | R6a, D1a/R2a contracts |
| D2 | Editable preferences, explicit game states, revision conflict and legacy-exclusion compatibility — data agent | D1a |
| R2b | Canonical multi-channel retrieval and bounded candidate provenance — ranking agent | R1, D2 contracts, R2a |
| U1 | App shell, Steam entry, sync states and common API transport — experience agent | D1a shared API fixtures; integrated proof after D1b |
| R3 | Shared policy/ranker/preferences/exclusions, legacy-adapter parity — ranking agent | R2b, D2 |
| R4 | Evidence-based decisions and typed reasons — ranking agent | R3 |
| D3 | Immutable runs, current/history retrieval, idempotency, successful-refresh quota — data agent | D1a/D2/R2a; stub generator permitted in tests; final integration requires R3/R4 |
| D4 | Honest events, dismissal scopes, observations and outcome readback — data agent | D3 |
| D5 | Complete private export/erasure/retention and in-flight fencing — data agent | D1b/D2/D3/D4 |
| U2 | Truthful editable profile and private data controls — experience agent | U1/R1/D2; privacy controls integrate after D5 |
| U3 | Lead pick, alternatives, context, mode and saved-run behaviour — experience agent | U1/D3/R4 |
| U4 | Intention, actual self-report, scoped dismissal and state corrections — experience agent | U3/D2/D4 |
| R6b | Replay baseline comparisons, ablations and explanation/preference checks — evaluation agent | R1–R4/D3/D4 |
| Q1 | Deterministic two-user E2E/CI and integration gate — quality agent | D1–D5/R1–R4/U1–U4; harness scaffolding may start after contracts |
| Q2 | Full private app package, health/readiness, logs, restart and restore proof — delivery agent | D1b/D3/D5; final smoke after Q1 |
| Q3 | Evidence packet, security-document reconciliation and live login proof — release reviewer | Q1/Q2/R6b |
| U5 | Optional factual private DNA PNG — experience agent | U2, M2 core complete, Q1; does not delay M2 |
| R5a | Achievement-semantics pilot with held-out labels — intelligence agent | M2, R6 harness; schema lane supplies pilot migration |
| R5b | Series/edition pilot with verified relations — intelligence agent | M2, R6 harness; pilot IGDB capability or reviewed local fixtures |
| R6c | Personal study and subsequent invite-only transfer evaluation — evaluation agent | M2; final conclusions require actual human use |

No circular dependency is allowed: R1 uses D1a immutable contracts, not the completed worker; D1b calls R1 only at final integration. D3 develops persistence against the frozen generator interface, not a copy of the scorer. Producer-contract tests gate the handoff, then final integration tests prove both sides together.

## 4. Agent execution pipeline and pace

Use two bounded implementation lanes only when they have isolated worktrees, disjoint file ownership and already-reviewed producer contracts. Reserve the third child slot for scoped review or test preparation. When the next tasks share files, use one implementation writer and spend the other slots on read-only review, baseline evaluation or preparing the next brief. Parallelism is a scheduling tool, not a quota to fill.

Suggested ready-queue order:

1. P0 selects the source, captures baseline and creates the ledger. R6a snapshots the untouched engine immediately. D1a/R2a establish contracts with one writer for each file.
2. D1b and R1 can progress independently after contracts. U1 may be prepared against generated fixtures while their reviews run.
3. D2 and R2b unlock the shared engine; U1 follows the real sync seam. Avoid starting ten partial tasks at once.
4. D3 persistence and R3/R4 ranking can be implemented in separate worktrees against the frozen seam, then integrated with a single vertical contract test.
5. D4→D5 backend work proceeds alongside U2→U3→U4 frontend work. Q1 prepares isolated tests; Q2 packaging can proceed once process contracts stabilise.
6. R6b, Q1 and Q2 converge on a pinned integration head. Q3 performs one broad final review and release-evidence pass.
7. After M2, run the real study. R5a/R5b may develop as isolated, disabled pilots while outcomes accrue. Do not promote them or claim efficacy early.

Default routing (verify availability at dispatch; these are capability choices, not pricing guarantees):

| Work | Model / effort | Rule |
|---|---|---|
| Normal multi-file implementation and scoped review | `gpt-6.1-sol`, high | Default for D/R/U/Q tasks |
| Small fully specified mechanical edits after contracts | `gpt-6-luna`, medium | Batch related copy/fixture edits; no architecture, security, migrations or ranking judgement |
| Contract/schema/concurrency/erasure design and final whole-branch review | `gpt-6-astra`, high | Short focused packet, escalation for unresolved structural issues |
| Existing implementer fix round | Same original agent/model first | Send findings and affected tests; preserve context |

Workers receive isolated context (`fork_turns="none"`), one task brief, the relevant contract files/fixtures, a base SHA, allowed files, and a report path. They do not read the whole accumulated chat, spawn more agents, ask for routine permissions, or make unrelated refactors. Parent answers routine integration questions using the approved design and records the decision.

One fresh task reviewer checks spec compliance and code quality together. Do not run separate redundant review agents for the same diff. Reviewers inspect existing test evidence and run additional checks only for a concrete unresolved risk. One final whole-branch review checks cross-task integration. One combined fix wave follows if needed; residual blockers remain visible and prevent release.

### Forecast and work-in-progress limits

The workstream estimates are engineering effort, not elapsed promises: data roughly 46–76 focused hours; ranking/evaluation core roughly 10–15 focused developer-days; experience/quality roughly 12–18 focused developer-days. Some phases overlap, and some are shared contract/integration work rather than additive effort. Use them to size work, not claim a three-day full rewrite.

Reforecast after P0 plus the first integrated vertical slice using measured agent time, review churn and actual dependencies. Target a demonstrable M1 in the first delivery tranche; a defensible initial M2 planning window is approximately 2–4 focused development weeks with two implementation lanes, excluding credentials and human study time. This is a planning range, not a commitment. If the critical path expands, trim optional U5/pilot scope first; keep integrity, privacy and truthful output gates.

At most two active production-writing tasks and one queued completed task awaiting review. If reviews accumulate, stop starting more implementation and drain the queue. Prefer a 4–8-hour independently reviewable slice; split larger tasks at their already-named seams rather than making a single 30-hour unreviewed branch. Avoid speculative scaffolding for M4/B2B.

## 5. P0 — Baseline, worktrees and evidence setup

**Files:** Create `docs/superpowers/execution/2026-10-15-hyperion/{ledger.md,contracts-index.md}` at execution time; private evidence goes under the single ignored `backend/evaluation/local/2026-10-15/` path, never Git. Modify no ranking or user data during baseline capture. R6a's standalone `backend/evaluation/export_baseline.py` reads existing schema 0009 in a consistent read-only transaction; it must not depend on the future D5 export route or new models. Preserve the original engine/adapter and full necessary retrieval corpus, not only its winning candidates.

**Interfaces:** Produces selected base SHA, clean integration worktree, owned child worktrees, baseline test result list, safe test database URL, and exact task/contract references. Consumes the reviewed design and plans.

- [ ] Read actual source and local instructions; capture exact state:

```powershell
git -C 'X:\Projects\Hyperion' status --short --branch
git -C 'X:\Projects\Hyperion' rev-parse HEAD
git -C 'X:\Projects\Hyperion' log -5 --oneline
git -C 'X:\Projects\Hyperion' worktree list --porcelain
```

- [ ] Compare the selected SHA with this packet baseline. Inspect any changes in affected areas; update the ledger with concrete deltas. Preserve `validation-log.md` and other existing work. A tracked source change since the review is not permission to overwrite it.
- [ ] Use the native worktree tool only if it targets this exact repository. This chat's empty staging folder cannot be used as the source. If the native tool cannot target it, use a verified CLI worktree under a newly created, clearly named Hyperion worktree directory and the chosen local SHA. Example after verifying paths/branch absence:

```powershell
git -C 'X:\Projects\Hyperion' worktree add -b codex/hyperion-private-release 'X:\Projects\Hyperion-worktrees\private-release' HEAD
```

The example is an execution-time choice, not a branch already created. Workers branch from the current reviewed integration head. Do not copy `.env` into commits or reset another active worktree. Record the resolved absolute path and base SHA for each worker.
- [ ] Run targeted existing checks using locked dependencies. Full SQL integration waits until D1a fixes the unsafe fixture. Initial safe commands from the selected checkout:

```powershell
Push-Location backend
uv sync --frozen
uv run pytest tests/decision tests/recommender tests/profile -q
uv run ruff check .
uv run ruff format --check .
uv run mypy
Pop-Location
Push-Location frontend
pnpm install --frozen-lockfile
pnpm typecheck
pnpm lint
pnpm test
pnpm build
Pop-Location
```

Record real exits and counts. Historical known failures are neither automatically waived nor silently reclassified as new regressions. Classify baseline failures with reproduction and decide their owner before release. Do not run `Base.metadata.drop_all()` against the live database.
- [ ] R6a runs the old engine read-only on the current source data and stores bounded private evidence. Only after that baseline may D1 perform a real sync; store the changed data version and compare engines on identical snapshots so data freshness is not mistaken for algorithm improvement.
- [ ] D1a provisions the early disposable database infrastructure and shared parsed-DSN guard before its migration/SQL tests. Names are exactly `hyperion_test_<12 lowercase hex digits>` inside the matching generated Compose project, with the explicit test sentinel. Replace the old destructive `tests/ingestion/conftest.py` fixture before any full ingestion suite. Later Q1 consumes this setup and owns orchestration; D1a must not wait for the final Q1 task.
- [ ] Establish the contract index with exact producer file, JSON fixture and consuming tests. D1a/R2a contract commits are reviewed before consumers diverge.
- [ ] Begin ledger entries with `task_id`, owner, base/head SHA, worktree, state, dependencies, files, checks, review verdict and concerns. P0 is complete only when execution can resume from those files without reconstructing chat history.

## 6. Ownership and integration rules

| Shared surface | Sole writer | Other tasks hand over |
|---|---|---|
| Alembic revisions and ORM schema | D1 schema lane, including later pilot schema work | Required fields/invariants and migration tests |
| `profile/contracts.py` | D1 | R profile schema compatibility requirements |
| `preferences/contracts.py` | D2 | R/U required fields and fixtures |
| `recommender/contracts.py` | R2a | D serialization and U rendering requirements |
| `routes/profile.py` | D1 | R1 public projection function and version contract |
| Run routes and legacy HTTP adapters | D3 | R generator and U transport needs |
| `main.py` router registrations | Data/integration agent at serial integration | Small registration patch per task |
| `frontend/src/lib/api.ts` | U1, handed serially to later U tasks | Backend-generated fixtures and schema changes |
| CI/test harness, shared fixtures | Q1 after D1a's DB guard | Task-specific test additions remain with task owner |
| `SECURITY.md` and final release notes | Q3 | Exact factual amendment notes from every task |
| PM brief, old master plan, CLAUDE handoff | Release documentation agent during Q3 | Verified state, explicit superseded decisions, gate results |

Each isolated worker commits only owned files. Parent requests a delegated integration agent to cherry-pick reviewed commits onto the integration branch; the parent does not silently fix product code during conflict resolution. Conflicts go back to the owning implementer with the chosen contract. Re-run tests for the changed integration surface, not every suite after every typo.

No reviewer claim transfers across an unreviewed head. Record the reviewed SHA. No stale report is a completion signal. Archive/clean only task-created worktrees after preserving evidence and recoverable commits; never recursively delete the original checkout or the planning packet.

## 7. Definition of done per task and per release

Task done requires the implementation contract, targeted behavioural tests, appropriate lint/type checks, a scoped independent review and a recorded integration head. Tests should exercise failure behaviour and contracts, not mirror loops or assert arbitrary constants merely because they exist.

Ranking task done additionally requires a saved before/after comparison on the same frozen library/catalog snapshot, inspection of the top 20 per mode, explicit-preference compliance and reason validity. If a ranking change worsens held-out quality, leave it disabled or revise it; do not lower the gate to make the branch green.

M2 done requires:

- [ ] Owner can connect Steam, sync, review profile, view/save suggestions and correct one preference. Isolated browser tests demonstrate both intent and actual-outcome entry/readback with synthetic fixtures; genuine played/bought/enjoyed outcomes are measured later in R6c and are not prerequisites to technically shipping M2.
- [ ] Every profile/recommendation statement has appropriate evidence or uncertainty; no synthetic session duration or relative-score confidence leaks remain.
- [ ] Library failures, mode switches, retries and tab races neither erase good data nor double-charge.
- [ ] Full required backend suite, real SQL integration, frontend tests/types/lint/build and isolated browser flows pass on the integration head.
- [ ] Two-user isolation, CSRF, event forgery, stale sessions and erasure races pass, including erase → failed Redis cleanup → same-Steam relogin while old requests/jobs finish. New account access works; old work fails. Required tests do not silently skip.
- [ ] All tested private application processes restart; saved runs and preferences survive. Logs identify job/run/version without leaking secrets.
- [ ] Backup restores to a verified disposable target and retrieval works from the restored data; public host ports remain closed.
- [ ] One actual Steam login and click-through is evidenced at the selected private origin. Test-provider E2E alone is not described as Steam verification.
- [ ] Q3 reconciles security, PM and handoff statements; final independent review has no unresolved release blocker.

M3/M4 behavioural gates are tracked separately from M2 technical delivery. No agent may mark human-play outcomes complete from UI click counts, generated fixtures or its own optimistic interpretation.

## 8. Rollout, compatibility and rollback

Use additive schema upgrades. Old feedback rows are preserved as legacy reports. Legacy recommendation routes delegate to shared policy/persistence until old consumers are retired; old score fields may survive for compatibility but never reappear as user-facing confidence. Replace old undocumented behaviours in one versioned policy change and record its inputs.

Pilot feature flags default false. Core corrections are not hidden behind pilots. A safe runtime fallback is a saved-run read-only view with an honest status, not restoration of fabricated behavioural claims. Keep prior image digests and tested data backups. Roll forward compatible changes where possible; destructive downgrade and restore-to-live require a separate concrete operation with validated target paths and recovery evidence.

New migrations are applied to disposable DB first, then an explicitly selected private DB after backup. No production fixture can accept the live DB name merely because an environment variable was set incorrectly. Binding local/Tailscale origins, cookies and trusted proxy settings are verified on the actual deployment target.

## 9. Human dependencies and things agents will not fabricate

| Dependency | Needed by | Independent work continues |
|---|---|---|
| Confirm/edit proposed plan | Start of implementation | Planning/self-review already complete before asking |
| Steam authentication/MFA if required | Actual login proof | Mock-provider E2E, all server/client work |
| Actual play, enjoyment and attribution reports | R6c personal gate | Bug fixes, analysis, disabled intelligence pilots |
| IGDB credentials through existing secrets workflow, if absent | R5b live pilot mappings | Typed relation tests and reviewed fixtures |
| Optional model-labeling spend approval | Optional R5a model pass | Regex/manual pilot and all first-release work |
| Public hosting/business decision | Post-M4 public launch | Private product remains usable |

The local private build, its tests, migrations and release package are prepared before asking about a public launch. No automatic outreach, invitations, purchases, paid label jobs or scheduler spam is part of this packet. A scheduled follow-up in the Codex app is created only if separately requested; application data sync is an implemented product worker.

## 10. Requirements coverage

| Review recommendation | Owning tasks |
|---|---|
| Truthful duration, uncertainty, activity and rarity language | R1/R4/U2 |
| Remove inactivity/half-HLTB negative state inference | R3/R4/D2 |
| Confidence separate from score, no unsupported purchase advice | R4/U3 |
| Shared preferences and single engine across surfaces | D2/R2/R3/D3/U3 |
| Wider discovery and minority-interest retrieval | R1/R2/R3/R6 |
| Bring feedback/learning instrumentation forward | D3/D4/U4/R6 |
| Actual intention/outcome distinction and provenance | D4/U4/R6 |
| Fresh library, recoverable ingestion and useful onboarding | D1/U1 |
| Canonical decision experience and context controls | U3/R2/R4 |
| Versioned profile/cache and catalog invalidation | D1/R1/R2 |
| First real-use gate and comparison with baselines | R6/Q3 |
| Narrow achievement semantics and franchise pilots | R5a/R5b |
| Cross-user transfer, privacy and eventual productionisation | D5/Q1/Q2/Q3/R6c |
| Factual Gamer DNA and private export | U2/U5 |
| Efficient delegation, bounded concurrency and fresh reviews | P0, Sections4–7, execution board |

## 11. Deferred expansion ladder

After the personal/friend gates, evaluate one next bottleneck at a time: provider adapter contract and one supported cross-platform source; broader catalog refresh only when missing-game coverage is a measured problem; bounded learned preferences only with attributable outcomes; public consumer deployment only after security/operations and a clear value proposition. Payments, sale alerts and narrator expansion follow actual repeated usage. Publisher insights and aggregate APIs need a separate consent/aggregation design and customer evidence. No market-exclusivity, model-cost or revenue forecast from the old roadmap is treated as verified.

## 12. Plan review and execution handoff

This packet deliberately changes old locked heuristics and is ready for a single owner review before implementation. The selected method is already subagent-driven; do not ask the owner to select it again. Once reviewed, begin P0 and dispatch ready tasks continuously, reporting concise evidence and blockers rather than seeking per-task permission.

The execution board is the durable resume point. Every task outcome must identify changed files, base/head commits, executed checks with results, review status, remaining risks and the next unlocked task. A plan is not a test result, and an empty checkbox is not completion.

## Current U3 frontend-prefix status — 16 October 2026

The reviewed saved-decision frontend prefix is integrated. Its scoped review closes both frontend findings, and focused transport/private-fixture/saved-decision checks plus typecheck pass on the integrated checkout. D3 owns actual typed error-fixture and HTTP producer parity; Q1 still owns the D5-journal-aware browser journey and delayed-cookie regression. Full U3, M1 and M2 remain unproven. U2 privacy implementation may resume from its selected branch/base without moving that branch during this integration.

## Current U2 privacy-prefix status — 16 October 2026

The reviewed U2 privacy frontend prefix is integrated. Its scoped review closes U2-P1; the targeted privacy, account-shell, DNA and saved-decision recovery tests plus typecheck pass in integration. Full U2 backend/browser parity, Q1 journal-aware browser acceptance, and M1/M2 remain pending. The integration records only the scoped prefix and does not claim private-release completion.

## Current Q1 lifecycle harness status — 16 October 2026

The reviewed journal-aware auth harness prefix is integrated. Its scoped review passes with no findings; the integration guard tests pass and inherited exact-D5 runs exercised the unchanged auth browser cases successfully with journal initialization/cleanup. This clears the narrow harness-prefix gate. Full Q1, actual Steam, broad CI, physical backup recovery, M1 and M2 remain pending.
