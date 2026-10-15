# Trustworthy Hyperion — Product and System Design

Date: 15 October 2026. Status: owner-approved delivery contract; approval recorded on 15 October 2026. Execution method selected by Dennie: delegated subagents, with the parent agent coordinating and integrating. This document and its linked implementation plans form one review packet; no production code has been changed by preparing it.

**Binding amendments:** [Coordinator rulings A1–A9](../execution/2026-10-15-hyperion/execution-amendments.md) prevail wherever this original design or its workstream plans conflict. Read the amendments before affected contracts freeze. [Execution ledger](../execution/2026-10-15-hyperion/ledger.md) records task acceptance and current work.

## 1. Intended outcome

Hyperion helps a player choose a game they will actually enjoy, explains the evidence behind that recommendation, remembers their corrections, and improves through observed use. Its eventual cross-platform playstyle identity must grow from a useful consumer experience and attributable outcomes.

The immediate release is a Steam-first private product for Dennie. A usable private release is followed by a two-week outcome study, small intelligence pilots, and a few invited testers. A public commercial launch is a separate release gate, not implied by finishing the private build. Nothing in this design promises a date for human validation, provider credentials, or public launch.

Success means: connect Steam, see a truthful profile, receive a lead recommendation with two alternatives, act on one, record the outcome, and see later recommendations respect corrections. Keep the original Stage A criterion of three unexpected recommendations actually played or bought; intention, a wishlist click, and general interest do not satisfy it. Record enjoyment and a later return separately, even when the original gate is technically satisfied.

## 2. Verified baseline and scope

Source checkout: `X:\Projects\Hyperion`. Baseline commit: `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Local main was two commits ahead of the cached origin/main ref, with an existing untracked `validation-log.md`; preserve it. The chat's folder `C:\Users\owner\OneDrive\Documents\ChatGPT\Hyperion` was empty before this planning task and is a document staging area, not the product checkout. Do not silently verify another checkout.

Observed on 15 October 2026:

| Item | Evidence |
|---|---|
| Database schema | Alembic `0009` |
| Catalog | 19,219 rows and embeddings; 11,529 HLTB entries; zero IGDB mappings |
| Library | 121 owned games, last updated 11 May 2026 |
| Historical activity | Two snapshot runs; 2,833 achievement records, of which 831 are achieved |
| Feedback | Zero persisted recommendation feedback rows |
| Session inference | 352 unlock clusters; 192 singleton clusters assigned a fixed 30 minutes |
| Targeted checks | 271 backend decision/recommender/profile tests and 16 frontend tests passed; standalone frontend typecheck passed |
| Unverified | Full suite at current head, real Steam browser journey, deployable full application, restore rehearsal |

Old documents are historical evidence, not proof of completion. In particular, the PM brief's one acted-on pick was described as actionable interest, and the database has no outcome evidence. Verify that history with the owner during the study; do not count it automatically.

Keep FastAPI, SQLAlchemy async, Postgres 16/pgvector, Redis, Next.js App Router, React, Tailwind and the existing lockfiles. No microservices split, new queue broker, new frontend state framework, model fine-tuning, or catalog-wide paid labeling is required for this release.

## 3. Product journey

1. Home exposes Sign in with Steam and a concise account/data explanation.
2. Successful login returns to onboarding or the last saved decision page. Account identity comes from the authenticated server session. `/me` transports `steam_id` as a decimal string, never a JavaScript number, and `account_incarnation` as a UUID string.
3. A library sync shows queued/running/partial/failed/succeeded progress, separate library and achievement freshness, and useful remedies for private or unavailable data. Retry never clears the existing library.
4. Profile review shows observed history, cautious inference, unknowns, and explicit preferences. Timezone and typical available time are user-correctable. A lack of achievements never means a lack of interest.
5. The canonical `/decision-report` shows one lead pick and two alternatives, with owned/discovery labels. Detail views may show up to 12 owned and 12 discovery candidates. `/recommend` becomes a compatible route to this experience. Similar/Playstyle/Mood remain secondary controls and call the same engine.
6. Each item explains up to two real reasons, a limitation where relevant, and which context constraints were assessed. No match percentages, enjoyment probabilities, or score-derived high-confidence badges.
7. Actions distinguish intention from self-reported behaviour. A Steam link opens the store; an internal save button does not claim to have changed a Steam wishlist.
8. Feedback and explicit game-state corrections affect the next eligible run. History remains readable with its original explanation and provenance.

A factual Gamer DNA card remains part of the product. Offer private PNG export after the main journey is reliable. A public share page, social growth features and global public profiles are outside the first release.

## 4. End-to-end pipeline

```mermaid
flowchart TD
    A[Steam login and account identity] --> B[Durable per-user sync job]
    B --> C[Validated library and unlock snapshots]
    C --> D[Versioned evidence profile]
    P[Explicit preferences and game states] --> D
    D --> E[Multi-channel candidates, at most 300]
    E --> F[Shared eligibility and ranking policy]
    P --> F
    X[Current play context] --> F
    F --> G[Evidence-based reasons and decisions]
    G --> H[Immutable recommendation run]
    H --> I[Lead pick and alternatives]
    I --> J[Intent, self-reported outcome and source observations]
    J --> P
    J --> K[Frozen evaluation and reviewed policy updates]
    K --> F
```

The pipeline separates observations, user declarations and hypotheses. No feedback event directly self-trains a model in production. Explicit corrections have deterministic effects; learned weighting is later and gated by evaluation.

### 4.1 Ingestion and freshness

Use the existing Steam client and ingestion functions behind a durable Postgres job. A worker CLI polls and claims jobs with a lease and row locks; the database is the durable authority, while Redis remains cache/rate control. A process crash leaves recoverable work. Do not hold a database transaction over provider network calls.

Library and achievement fetch status are independent. An empty valid library is distinct from an inaccessible/private response. Failed/private responses retain prior good data and freshness timestamps. Each User creation receives a fresh immutable `auth_generation` UUID, exposed as `account_incarnation`. Sessions, jobs and in-flight run generation capture this value; final writes compare it with the locked current User. Reject pre-generation sessions during migration. Erasure cancels old work, and same-Steam-ID relogin creates a new lifetime: old sessions, delayed jobs and ranking results cannot authorize or recreate its data, even if Redis cleanup failed. Cleanup indexes are generation-scoped, and frontend caches include the incarnation and reject late responses from an older scope.

First login enqueues sync. Manual sync coalesces an existing pending job. Periodic sync runs once per day for active linked users, with achievement refresh at most weekly unless requested after a material library change; both are configurable and disabled for erased accounts. Current two-week activity is only called recent while the successful library sync is within 24 hours. Data older than 24 hours is shown as stale; data older than seven days cannot supply present-tense Mood claims. Failed sync never advances a successful timestamp. Provider retry/backoff is bounded and honours Retry-After.

Achievement refresh is capped at 50 apps per job, with durable continuation and never-attempted/oldest-due selection so a larger library is fully covered across slices. Failed apps back off without starving untouched apps. Keep per-app coverage and the last complete cycle separate from library freshness; a partial slice never becomes a claim of complete achievement freshness. Test at least 121 apps across retries, process restarts and a second cycle.

### 4.2 Profile evidence

Remove singleton duration floors, added session tails, and total-playtime-divided-by-assumed-session-duration as evidence of real sessions. Preserve unlock bursts as unlock activity; a first-to-last-unlock span is not total session length. Do not infer difficulty, achievement depth or stickiness from positive-review ratios or from whether HLTB metadata exists.

Represent each displayable trait with value or null, source class (`observed`, `declared`, `inferred`, `unknown`), sample count, time coverage, computation version and limitations. Null means unknown, not zero. The user may declare typical available minutes; do not silently rewrite declarations from telemetry. Rarity becomes rare-achievement engagement, not proven difficulty appetite. Recent activity ratio is not taste drift. Session-length suitability is not inferred from total campaign length.

Store timestamps in UTC; derive time-of-week labels using the user's confirmed IANA timezone from raw timestamps. When timezone is unknown, omit local-time claims. Do not label an absent new achievement during continued play as abandonment.

Build a versioned observed profile after successful ingestion or a builder/catalog change. Rebuild the ranking view when preferences or game states change without needlessly recomputing unchanged observations. Recommendation cache validity depends on user data version, preferences revision, game-state revision, active-dismissal digest, catalog version, UTC day and algorithm versions. IDF invalidates on catalog version. No stale cache can make an explicit correction appear ignored. The first private release may rebuild the observed profile lazily under a short single-flight lock when a required snapshot is absent.

### 4.3 Game states and preferences

Explicit game states distinguish `unplayed`, `playing`, `paused`, `completed`, `dropped`, and `played_elsewhere`; no explicit state is `unknown`. Exclusion is an independent choice, because completed favourites can still inform taste and a paused game may remain a useful resume suggestion. Inactivity and half-HLTB completion are not state transitions.

Store per-user facet weights and declarations with optimistic revisions. Seed Dennie's existing explicit overrides once as editable preferences, recording their origin; never apply them to other users. Unknown users start neutral. A rejection can target this game only, a chosen facet, or temporary context. One rejection must not silently suppress a whole genre. Temporary not-tonight feedback expires according to the chosen scope; permanent exclusion must be explicit.

### 4.4 Candidate channels and shared ranking

Candidate generation returns at most 300 unique games, with source-channel provenance. Channels cover familiar taste (including recent taste only when fresh), observable behavioural compatibility, underserved declared interests, and deterministic exploration. Behavioural compatibility uses actual game attributes and labeled evidence; until richer data exists, it may contribute few or no candidates rather than invent attributes. Use metadata coverage gates, a fallback candidate source, and explicit empty-state reasons.

All routes use one candidate policy, preference service, game-state precedence, exclusion policy and scorer entry point. The output page size never changes the core candidate pool. Hard exclusions apply in every channel. Explicit preferences and game state outrank speculative negative signals. Treat the 80/20 mix as an evaluation parameter; it is not a guaranteed product truth. Preserve minority interests using multiple anchors and bounded playtime weights rather than a lifetime top-ten-only representation.

The ranker maintains internal scores for ordering and diversity. Evidence strength refers to the underlying facts, never the rank position or min-max score. Explanations are rendered from typed evidence and adjustment records; never parse a human-readable reason string to determine risk. Missing metadata cannot confer a bonus. No automatic purchase-at-full-price recommendation is made without price/value evidence.

### 4.5 Context contract

```json
{
  "available_minutes": 30,
  "energy": "any",
  "social": "solo",
  "discovery": "balanced"
}
```

`available_minutes`: 15, 30, 60, 120 or null. `energy`: low, medium, high, any. `social`: solo, coop, competitive, any. `discovery`: familiar, balanced, adventurous. Context is a request, not a measured trait. Each dimension is returned with `assessed`, `not_assessed`, or `conflict` and a reason. Unknown session suitability cannot be presented as satisfying a 30-minute requirement. Unsupported energy/tempo remains visible as not assessed until pilot data supports it. Users can still explore partial matches with clear limitations.

### 4.6 Saved recommendations and quotas

Canonical creation input:

```json
{
  "request_id": "949425f1-0d30-4f66-b36a-34c31aa692ed",
  "mode": "playstyle",
  "context": {"available_minutes": null, "energy": "any", "social": "any", "discovery": "balanced"},
  "force_refresh": false
}
```

`POST /recommend/runs` derives the user from the session. `GET /recommend/runs/current` returns the most recently successfully POST-requested run, including a reused cached run; GET itself does not move that pointer. The response includes mode/context so the UI never confuses it for another selection. `GET /recommend/runs/{run_id}` retrieves an owned historical run. Cross-user IDs return 404. No client score, rank, reason, verdict or identity is authoritative.

The canonical ranking seam is `backend/src/hyperion/recommender/run_adapter.py::generate_ranked_run(session, steam_id, request, inputs) -> GeneratedRun`; the data lane owns persistence and the ranking lane owns generation. Typed contracts live in `backend/src/hyperion/recommender/contracts.py`: `RunRequest`, `RunContext`, `RankingInputs`, `EvidenceRef`, `Candidate`, `CandidateTrace`, `GeneratedItem`, `GeneratedRun`, and `ContextAssessment`. D1 owns `profile/contracts.py::ProfileSnapshot`; D2 owns `preferences/contracts.py::{PreferencesOut,UserGameState}`. Profile snapshot version includes account generation, builder version, ingestion revision, catalog version, confirmed timezone, declared-profile revision and UTC as-of day. Facet and game-state corrections invalidate ranking without needlessly rebuilding unchanged observed traits. `RankingInputs.auth_generation` captures the expected session incarnation; data services carry it as the `expected_auth_generation` keyword for final write fencing. Internal `as_of` is server-assigned and excluded from the client payload hash. Contract work occurs before dependent parallel implementation.

`GeneratedRun` retains at most 24 unique displayed items and 300 candidate traces. `lead_app_id` is optional, `alternative_app_ids` has at most two entries, and `owned_app_ids`/`discovery_app_ids` have at most 12 each. All displayed selectors refer to the same retained item set. `RankingInputs` includes the profile snapshot, preferences and game states plus captured revisions, current active-dismissal IDs and digest. Public serializers omit embeddings and rank scores. Shared JSON fixtures produced from these schemas are consumed by frontend tests, rather than hand-maintained competing schemas.

Each run stores the exact profile snapshot reference, source versions, preferences/game-state revisions, algorithm/config version, candidate channels and bounded scoring inputs, output impressions and the original explanation. A profile snapshot is shared by runs; whole libraries are not copied into each feedback event. Retain enough bounded candidates and component scores to replay ranking; a catalog-version string alone is not a replay snapshot.

Normal page loads, mode/context changes, correction-driven regeneration and retry replay are not paid refreshes. A deterministic version-key reuses a matching run. Only explicit successful `force_refresh=true` requests consume the configured daily refresh quota. Forced requests add `request_id` to the exploration seed; store `sampling_seed` with the run so replay is reproducible. A reroll may legitimately retain strong candidates and does not promise an entirely new list. Count successful forced runs in Postgres under a short per-user commit lock, not a precharged Redis counter. Same request ID and same payload replays the original run; same ID and different payload returns 409. Concurrent requests cannot double-charge or exceed the limit. Generation failure, empty unusable output and cancellation before persistence do not consume a refresh. UTC day boundary controls reset and Retry-After, not a 48-hour cache TTL.

Every successful run response is `{run: RunOut, quota: QuotaOut, freshness: RunFreshnessOut}`. `run` is the immutable issued content. Live `quota` is `{limit, used, remaining, resets_at}` computed from successful forced runs for the current server UTC day, including on GET and idempotent replay. A 429 returns that quota plus `retry_after_seconds`. Live `freshness` is `{matches_current_inputs, stale_reasons}` against current account/data/preference/state/catalog/day/algorithm and active-dismissal inputs; neither live field changes historical evidence. Idempotency preserves run identity and content, not stale entitlement metadata.

The ordinary current view fetches the current run, then makes one deduplicated free creation if its input versions are stale. This covers profile correction followed by navigation/reload, corrections in another tab and dismissal expiry. Source age alone is a sync warning, not an input mismatch that triggers endless regeneration against the same stale data. Preserve the prior visible run with an honest status if regeneration fails. Explicit historical `?run=` views remain immutable until the user selects “Use current profile.”

Retain detailed run/candidate/event evidence for 90 days initially; retain weekly playtime history for 365 days; retain the latest active profile/preferences while the account exists. Cleanup removes only unreferenced old snapshots and must preserve any still-retained run's inputs. Export and erasure include all per-user evidence. Retention is visible in settings. Study fixtures exported outside the live DB are private, access-restricted and tracked for deletion; never commit raw personal history to Git.

### 4.7 Feedback and learning

Events reference a server-owned run impression. The client supplies an event UUID, impression UUID, an allowed event kind and optional bounded note/reason. Persist intent (`intended_play`, `intended_buy`, `intended_wishlist`) separately from self-report (`started_reported`, `enjoyed_reported`, `returned_reported`, `bought_reported`, `wishlisted_reported`). `dismissed`, `why_opened`, `store_opened`, and `impression_visible` are product interactions, not enjoyment outcomes. The worker may record `playtime_increased` and `ownership_first_seen`; neither proves a purchase, enjoyment, or that Hyperion caused it.

For `dismissed` only, optional `reason` is one of `not_tonight`, `not_interested`, `wrong_subgenre`, `wrong_combat_style`, `too_old`, `already_known`, `already_played_elsewhere`, `other`, or null. `scope` is `this_run` (default) or `until_tomorrow`. A this-run dismissal changes the current view without rewriting the immutable issued item. Until-tomorrow dismissals exclude that app until next midnight in the confirmed timezone, or UTC when unconfirmed; return the exact expiry to the UI. A permanent game/facet change uses the separate explicit preferences/state action. Active-dismissal digest participates in cache keys so expiry works without waiting for a maintenance job.

Event UUIDs are idempotent and user-scoped. Reusing an ID with a different payload returns 409. Store score/rank/reason/version from the run, never from the browser. A served recommendation is not automatically a visible impression. Legacy feedback remains tagged as legacy self-report and is not upgraded into verified action.

The study records whether the pick was already known, whether Hyperion influenced the decision, whether it was actually tried/bought, and whether it was enjoyed or revisited. Aggregate these small counts honestly; do not call a click conversion a successful recommendation. Start with deterministic user corrections. Learned preference updates require sufficient outcomes, bounded weights, held-out evaluation and a rollback path.

## 5. Intelligence pilots after the first useful release

Run two separate pilots over a fixed 30–50-game set relevant to known interests plus contrasting genres. Split by game/franchise, not random achievement rows, to avoid near-duplicate leakage. Keep baseline and held-out labels frozen.

Achievement semantics: fetch display names/descriptions from Steam schemas; support multiple mode labels and `unknown`, source provenance and label version. Validate precision and coverage on held-out online-competitive/online-coop examples before feeding ranking or personal reasons. An achieved label establishes historical behaviour, not current intent. Rare unlocks alone do not prove difficulty preference. Regex/manual labeling first; any model pass is optional, budgeted, cached and off by default. Do not send personal history to a model to label public achievement text.

Franchise intelligence: extend the existing IGDB adapter on the pilot set, maintaining canonical IDs, editions, collections, mainline/spinoff and remake/remaster relationships with provenance and override review. Respect explicit retro interests and distinct older entries. No blanket backward age decay or automatic upgrade to latest sequel. Missing/ambiguous mapping means unknown, not exclusion. Zero IGDB credentials does not block the private release; use small reviewed local fixtures for code and defer live ingestion until credentials are available through the existing secrets workflow.

Both pilots compare against the shipped baseline, inspect real recommendations and false positives, and remain disabled until their evidence gate passes. Catalog-wide enrichment follows demonstrated value, not the existence of a CLI.

## 6. Evaluation and release gates

Before changing ranking, freeze sanitized representative fixtures and a private real-library baseline for all three modes, including candidate sets and explanations. Measure recommendation relevance, discovery/novelty, diversity, explicit-preference compliance and factual explanation accuracy separately. Compare familiar-only, current engine, and proposed engine; ablate new channels and preference adjustments. Do not optimise and test on the same handpicked examples.

Private technical gate: required unit/integration/type/lint/build/E2E checks pass, destructive DB fixtures are isolated, account boundaries hold, truthful copy is verified, library refresh recovers from failure, saved feedback changes future output, packaged app starts without terminal choreography, and backup restores into a disposable database. An actual Steam login requires owner participation only if credentials/MFA need it; there is no production authentication bypass.

Personal efficacy gate: two weeks of use, three attributable unexpected acted-on picks, and documented enjoyment/return outcomes. Failing it triggers analysis and focused changes; it never automatically starts billing or public recruitment.

Friend gate: a small invite-only group with different tastes (initial target 3–5), no code-edited per-person preferences, privacy/isolation/export/deletion tests and a clear support path. Evaluate obvious, wrong, new-interest and actually-played counts per user. This checks transfer beyond Dennie; it does not establish market demand.

Public gate: separately review security/perimeter, off-host backups, catalog freshness/operating cost, multi-user scheduling/load, consent, support and business proposition. Reconcile `SECURITY.md` against actual implementations and source citations. Public hosting, payments, email marketing and B2B export are not enabled by this packet.

## 7. Explicit changes to earlier locked decisions

The new approved implementation must update old handoff/spec statements rather than leave contradictory rules:

| Previous rule/claim | Replacement |
|---|---|
| Inactive >90 days and >2h proves bounce | Inactivity is observed; dislike/drop requires explicit or independently validated evidence |
| Half HLTB means played out | User state is authoritative; campaign length is not completion telemetry |
| Singleton unlock implies 30-minute session | Duration unknown; unlock activity remains available |
| Rank thresholds provide confidence | Internal ordering separated from evidence sufficiency and outcome calibration |
| Top-ten lifetime centroid is the profile | Multi-anchor representation and explicit interests, with evaluation |
| Decision-only hardcoded preferences | Editable per-user preferences shared by every recommendation route |
| Learning loop waits for H3 | Run/event instrumentation and deterministic corrections are private-release requirements |
| Full catalog semantics before proof | Small held-out pilot before any broad backfill |
| Always penalise older franchise entries | Relationship-aware evidence plus explicit preference; no universal age penalty |
| Stage A is feature-complete | The verified release gate, not an old document, establishes completion |

## 8. Delivery constraints and references

- All product implementation and task reviews are delegated. The parent owns contracts, queue, conflict resolution, integration evidence and user communication.
- Four total agent slots means parent plus at most three children. Default implementation execution is one writer plus a scoped reviewer/test-preparation lane; parallel production writers require isolated worktrees, disjoint file ownership, frozen contracts and an explicit recorded scheduling decision.
- Database migrations have a single owner and linear Alembic history. Routes, API contracts, CI and shared docs have explicit owners in the execution plan.
- Preserve existing local changes. Do not push or publish as a side effect of drafting plans.
- No secret values in notes, logs, fixtures, prompts or commits. No provider credential is requested until a concrete runnable task needs it.
- Required database tests fail on setup/migration/assertion errors. Only explicitly optional external-network tests may skip with a recorded reason.
- Ranking work is not accepted on synthetic tests alone: save and inspect the real-library output and explanation diffs.

Primary references checked during review: [Steam achievement/schema API](https://partner.steamgames.com/doc/webapi/ISteamUserStats?l=english), [IGDB fields and relationships](https://api-docs.igdb.com/), [probability calibration](https://scikit-learn.org/stable/modules/calibration.html). Recheck provider contracts when implementing; historical cost/API claims in old roadmaps are not current guarantees.

Execution index: [master implementation plan](../plans/2026-10-15-hyperion-delivery-master.md).
