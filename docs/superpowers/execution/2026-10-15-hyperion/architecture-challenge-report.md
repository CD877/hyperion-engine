# Hyperion architecture challenge

Reviewed 2026-10-15 against `X:\Projects\Hyperion`, HEAD `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Source and plans were read only; no product edits, database access, provider calls or runtime tests were performed. Examples below are source-derived failure cases, not claims that a live incident occurred.

The proposed release fixes the known fabricated session, difficulty, bounce and score-confidence claims. The strongest remaining issues are data coherence, the difference between recorded play and positive affinity, catalog admission, and the lifecycle of newly retained evidence. These can be corrected within the existing stack; they do not justify another service or model.

Severity: **P1** means resolve before the affected implementation contract is frozen or before the corresponding private release capability ships. **P2** means a material product/design limitation that should change scope or acceptance criteria, with broader validation later. “Current defect” identifies source behavior; “remaining gap” identifies something the proposed tasks do not yet close.

## 1. P1 — A catalog refresh can erase enriched tags and leave embeddings representing different facts

**Status: current confirmed defect; catalog-version invalidation in the plan does not repair it.**

The bulk parser turns absent tags into `{}` ([schemas.py:56](X:/Projects/Hyperion/backend/src/hyperion/catalog/schemas.py:56)); the upsert unconditionally replaces stored tags ([store.py:42](X:/Projects/Hyperion/backend/src/hyperion/catalog/store.py:42)). The tag-detail module explicitly describes bulk pages as lacking tags ([tag_details.py:1](X:/Projects/Hyperion/backend/src/hyperion/catalog/tag_details.py:1)). Meanwhile, embedding input is `name + tags`, but embedding selects only rows whose vector is NULL ([embedder.py:23](X:/Projects/Hyperion/backend/src/hyperion/catalog/embedder.py:23), [embedder.py:46](X:/Projects/Hyperion/backend/src/hyperion/catalog/embedder.py:46)). Tag-detail writes never invalidate the vector ([tag_details.py:119](X:/Projects/Hyperion/backend/src/hyperion/catalog/tag_details.py:119)).

**Failure example:** A populated game's tags are refreshed or corrected. Running seed can first replace them with `{}`. Running tag-details restores tags, but running embed skips its existing vector. Retrieval uses old/name-only semantics while explanation and preference scoring use new tags. The planned catalog-generation bump rebuilds user profiles and invalidates runs, making the mismatch look like fresh data rather than correcting it ([D1:325](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:325)).

**Consequence:** Recommendation regressions can be caused by ordinary maintenance, and apparently complete provenance can describe mutually inconsistent features. A generation number is not a feature dependency graph.

**Smallest correction — D1 catalog seam, R1/R2:** Preserve enriched fields when a bulk source did not provide them; distinguish absent from explicitly empty. Record an embedding input hash and encoder/version alongside each vector. A changed name/tag projection must invalidate or recompute that vector; retrieval must reject mismatched vectors while retaining tag-only fallback. Publish changed metadata/vector readiness coherently, rather than treating every intermediate tag write as a complete model generation. Add a seed → tags → embed → metadata-change → rerun regression proving preserved tags and matching hashes. **Settle before D1a/R2a schema/contracts; verify before M2.**

## 2. P1 — “Not for me” removes a candidate but can leave it as a positive taste anchor

**Status: remaining gap in the proposed correction architecture.**

R1 builds positive taste support from all positive-playtime games, with log-weighted grouped anchors ([R1:285](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:285)). R3 excludes an individual `not_for_me` game and applies facet multipliers, but does not define how that testimony changes its contribution to retrieval or the profile's tag/anchor support ([R3:328](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:328), [R3:351](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:351)). State corrections deliberately preserve the observed profile ([D1:323](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:323)). Preserving observations is correct; preserving their interpretation as positive affinity is not.

**Failure example:** A player records 200 hours in a game but explicitly says it was not for them. Hyperion stops recommending that app, then continues retrieving and highly ranking its nearest neighbors because the same game still supplies a strong anchor. R4 can even count it toward the two played-title sources required for “supported” affinity ([R4:385](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:385)).

**Consequence:** The product appears to remember the correction while continuing the unwanted recommendation pattern. Long play is an observation, not an irrevocable positive label. This is a deterministic correction defect, independent of whether learned preferences are deferred.

**Smallest correction — R1/R2/R3, D2, R6:** Keep observed history immutable. Build a state-dependent *affinity projection* that stops `not_for_me` titles supplying positive anchors and affinity citations, without inferring dislike of their whole genre. Define separately whether `excluded` means only “do not show this game”; completed/played-elsewhere should not automatically remove positive taste support.

The current aggregate `TasteAnchor(app_ids, embedding, tags, ...)` is insufficient to subtract one source reliably. Preserve, once per profile source snapshot, each contributing app's base weight, tag/facet contributions, and vector or immutable feature-revision reference. Rebuild only the small affinity projection from those inputs and current state; do not duplicate the library per run or mutate historical snapshots. Test a mixed anchor containing one rejected title and one still-supported title: the rejected title stops retrieval/reason support, the other survives, and unrelated genre preferences remain unchanged. **Settle before R1/R2 contracts, not as a later UI patch.**

## 3. P1 — New candidate channels cannot discover games absent from the catalog, and missing owned games cannot be corrected

**Status: current structural limit, incompletely addressed by the proposed fallback. Actual live missing-game count was not measured in this review.**

Catalog seed selects the top 20,000 by review count ([seeder.py:32](X:/Projects/Hyperion/backend/src/hyperion/catalog/seeder.py:32), [seeder.py:52](X:/Projects/Hyperion/backend/src/hyperion/catalog/seeder.py:52)). Owned-game rows are stored separately, and the builder only finds their catalog intersection ([builder.py:97](X:/Projects/Hyperion/backend/src/hyperion/profile/builder.py:97)). All proposed channels ultimately use supported catalog rows, including exploration and backlog ([R2:314](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:314)). D2 explicitly rejects state corrections for an unknown catalog app and gives the new state table a catalog FK ([D2 contract:112](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:112), [D1 schema:209](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:209)). Broader catalog refresh is deferred until after personal/friend gates ([master:265](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-hyperion-delivery-master.md:265)).

**Failure example:** A user's favorite owned niche/new game has a valid imported app ID but is outside the seeded catalog. Its playtime counts toward observed library totals, but it supplies no supported taste anchor, cannot enter backlog, and cannot accept a completion/enjoyment correction. More retrieval channels still have zero recall for that game. “100% embedded catalog” would not reveal this blind spot.

**Consequence:** Minority interests can disappear before ranking begins; users cannot repair exactly the missing evidence that makes their recommendations poor.

**Smallest correction — D1/D2/R1/R2:** Separate game identity admission from rich metadata readiness. Admit a minimal Steam identity for every successfully imported owned app, preserve correction ability, and queue bounded enrichment for missing owned/explicitly referenced games. Unknown attributes stay unknown. Report both title-count and playtime-weighted catalog coverage, plus missing favorite/declared-interest coverage; measure recall against eligible owned/imported games, not only catalog residents. A catalog-wide expansion is unnecessary. **Decide identity/FK behavior before D1a/D2; measure live coverage at R6a and test missing-owned games before M2.**

## 4. P1 — The import contract distinguishes an empty library but does not define current ownership reconciliation

**Status: current confirmed upsert-only behavior; remaining final-state contract gap.**

`write_ingestion` only upserts returned owned games; empty `owned` skips all library writes ([store.py:54](X:/Projects/Hyperion/backend/src/hyperion/ingestion/store.py:54)). The new contract correctly preserves good data for ambiguous/private/partial responses and accepts an explicit `game_count=0` as genuinely empty ([D1 contract:79](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:79)). However, the schema and implementation instructions do not define a current-membership flag, authoritative snapshot membership, or absent-row reconciliation. R2/R3 continue to rely on owned catalog rows and an `owned:bool` ([R2:317](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:317), [R contracts:138](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:138)).

**Failure example:** Import a nonempty library, then process a valid, explicitly complete empty response. The existing writer retains every old owned row. Unless D1 adds an unplanned reconciliation rule, the next run can still label those games owned and suggest playing them, while sync reports success on an empty library.

**Consequence:** “Keep historical evidence” and “currently available in the library” become the same state. This can also affect acquisition observations and owned/discovery categorization.

**Smallest correction — D1/R2/D4:** Specify authoritative import membership separately from retained play history: last-seen revision/current-presence with an unknown state when the provider cannot establish completeness. Complete valid snapshots reconcile presence atomically, including zero; private/partial responses preserve prior known membership with stale provenance. Do not infer refund, sale or dislike from an omission. Test nonempty → complete empty → nonempty and nonempty → partial/missing as distinct paths. **Settle before D1 schema and import implementation.**

## 5. P1 — Per-run bounds do not bound user storage, export size or duplicate generation work

**Status: remaining resource/lifecycle gap, with a concrete conflict between planned limits.**

Every saved run may contain 300 copies of 384-dimensional vectors plus metadata, with a 4 MiB encoded snapshot limit ([D3:451](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:451)). Mode/context/correction changes are free new runs; idempotent reuse saves only identical versions/contexts ([D3 contract:134](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:134)). Detailed evidence persists for 90 days, but owner export refuses bundles over 25 MiB ([D5:570](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:570), [D5:576](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:576)). Two-phase finalization deduplicates committed runs only after generation ([D3:447](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:447)).

**Failure example:** Seven permitted near-limit snapshots alone exceed the 25 MiB export ceiling; this is a limit calculation, not a measured average payload. Even smaller snapshots accumulate across normal daily use. Concurrent same-key cache misses can each perform retrieval, ranking and serialization before all but one lose finalization. Quota correctness does not limit that work.

**Consequence:** Normal usage can disable the promised self-service export, increase backup/restore costs, and make cold/context changes slow without violating any row bound or successful-refresh quota. The replay machinery can become larger than the recommendation product it supports.

**Smallest correction — D1a/D3/D5, R2/R6, Q2:** Retain immutable catalog feature revisions once and reference/deduplicate them across run traces, or initially share a content-addressed feature blob without adding a service. Keep the issued items/reasons/events immutable. Stream/chunk a complete export rather than requiring the full 90-day evidence bundle in memory. Add a generation-scoped single-flight mechanism before expensive computation, with timeout/recovery, while preserving short write transactions and final checks. Establish measured cold/warm latency and 90-day per-user byte budgets using representative library/candidate sizes; successful refresh allowance remains separate from resource admission. **Agree storage/export contract before D1a/D3; measure before M2, multi-user load before M4.**

## 6. P1 — Generation fencing prevents delayed writes, but restoring a backup can restore a deleted generation itself

**Status: remaining gap despite strong planned online-erasure protection.**

D5 deletes the User and generation-owned data and prevents old sessions/jobs/runs from targeting a later incarnation ([D5:572](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:572)). Its backup caveat requires replaying erasure records or a documented manual reconciliation, but defines neither a durable erasure record nor its independently recoverable storage ([D5:589](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:589)). Q2's restore drill proves ordinary row/retrieval restoration and restarts API/worker, without an erase-after-backup case ([Q2:395](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-03-experience-delivery.md:395)).

**Failure example:** Take backup A, delete the account, then recover A after storage failure. The deleted User, its old `auth_generation`, raw history and queued work are present again. Generation equality now succeeds for that restored generation. The operator cannot reliably reconcile erasures if the only evidence of the request disappeared with the lost live database.

**Consequence:** The no-resurrection guarantee ends at the backup boundary. Documenting that offline backups expire does not specify what prevents their erased rows returning to service.

**Smallest correction — D5/Q2:** Define a minimal erasure ledger outside the database restore set, recording only the identity/incarnation and erasure time needed for reconciliation, with its own retention/access policy and recoverable copy. For the single-user private release a durable operator-managed file is sufficient; no new service is required. Restore remains quarantined until erasures are applied, restored sessions are invalidated as appropriate, and queued jobs are fenced. Add backup → erase → restore → reconcile → start API/worker to the drill. **Specify before D5/Q2 implementation; require proof before calling restore safe.**

## 7. P2 — The truthful first release is a taste recommender, but retains controls and collection costs for unavailable behavioral intelligence

**Status: the plan mitigates false claims, but leaves a product/scope problem.**

R3 deliberately reduces Similar to anchor cosine, Playstyle to tag/facet overlap and Mood to recent cosine ([R3:351](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:351)). Embeddings themselves encode names and tags ([embedder.py:23](X:/Projects/Hyperion/backend/src/hyperion/catalog/embedder.py:23)). R2 and U3 acknowledge that minutes and energy cannot be assessed in V1 ([R2:317](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-02-recommendation-intelligence.md:317), [U3:245](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-03-experience-delivery.md:245)). Nonetheless these controls affect saved context/version keys, and the worker performs broad achievement refresh even though R1–R4 no longer use the unsupported behavioral scorer components ([D1:295](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:295)).

The explicit preference channel is also still the author's 21 Fighting/RPG/Strategy facets: the source deliberately returns empty facets for other genres ([facets.py:16](X:/Projects/Hyperion/backend/src/hyperion/decision/facets.py:16)), and D2 only accepts that vocabulary ([D2 contract:110](X:/Projects/Hyperion/docs/superpowers/plans/2026-10-15-01-data-feedback.md:110)). A racing-focused friend cannot express their main interest through the primary correction channel.

**Failure example:** The user selects “30 minutes, low energy,” receives “not assessed” for both, and gets a newly persisted run whose ranking could not use either request. A different-taste friend sees preference controls concentrated on someone else's genres. Meanwhile first-sync/refresh work still includes many achievement calls: the existing runner issues both personal unlock and public percentage requests per app ([runner.py:86](X:/Projects/Hyperion/backend/src/hyperion/ingestion/runner.py:86)); D1 caps slices but does not specify shared caching of that public per-game data.

**Consequence:** Engineering can pass every honesty check while the main choice flow asks questions it cannot answer. More instrumentation does not establish a playstyle advantage; collection and storage costs arrive before evidence of incremental value.

**Smallest correction — U2/U3, D1, R2/R3/R6:** Make unsupported minutes/energy explicitly unavailable in the main decision flow until useful candidate attributes exist, or collect them separately as declarations without implying they affect ranking. Label ranking options by what they actually use. Add a small generic catalog-tag preference channel before the different-taste study; keep reviewed fine facets as an extension. Let a usable library-based recommendation appear before achievement-cycle completion; prioritize library work, cache shared percentage/schema fetches by app and freshness, and define what makes a linked user active for periodic refresh. Keep observed achievement summaries available, but justify additional refresh/pilot breadth with measured incremental value. **Adjust UI/worker acceptance before those lanes implement; evaluate behavioral advantage and friend transfer later, not as an M2 claim.**

## What should not become a larger rewrite

The planned Postgres worker, typed contracts, immutable issued recommendations and shared ranking policy are sufficient. Existing generation fencing, per-app continuation, exact event provenance, unknown-state wording and separate technical/efficacy gates address real risks; they are not repeated as unresolved findings here.

Cross-platform support remains structurally Steam-first: account keys are Steam IDs, `CatalogGame` is keyed by Steam app ID, and new candidate/state/run contracts retain that ID. An optional IGDB field does not turn this into a platform-neutral game model ([catalog_game.py:21](X:/Projects/Hyperion/backend/src/hyperion/models/catalog_game.py:21), [platform_identity.py:20](X:/Projects/Hyperion/backend/src/hyperion/models/platform_identity.py:20)). The master correctly defers a provider adapter and next source. Keep that limitation explicit; design a canonical game/release/provider-ID boundary before adding the second provider, rather than blocking this Steam release on a speculative universal graph.

The implementation can proceed after targeted contract amendments for findings 1–6 and a narrower product promise for finding 7. No broad new architecture program is needed. Acceptance should include the specific adversarial fixtures above, rather than another generic audit pass.
