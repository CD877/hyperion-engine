# Binding execution amendments — 15 October 2026

The user approved the plan and continuous fully delegated implementation through the private release, and requested a pressure test first. The product and architecture challenge reports in this directory supply the evidence. These coordinator rulings amend the approved packet before affected implementation contracts freeze. They do not add another owner-approval checkpoint. Where old plan text conflicts, this file prevails; implementers must update the owning contract/fixture rather than create a competing definition.

## Product rulings

### A1 — Choose scope before ranking

Ruling: Add `scope: "library" | "discovery" | "either"` to the canonical public/internal run request, stored run, cache key, payload fingerprint and fixtures. Default is `library`. Library requires membership in the latest complete successful owned snapshot; discovery requires a known absence from that snapshot; either permits both and explicitly labels ownership certainty. Unknown ownership is not called unowned. A preferences-only first user can explicitly choose exploration through `either` with unknown-ownership labels. UI labels are “My library”, “Discover” and “Either”. Hard scope applies to lead, alternatives and detail items after exclusion rules. No silent fallback into purchases; an empty library scope offers an explicit switch. Existing modes remain internal values but secondary UI labels explain actual behavior. This prevents shopping recommendations from displacing the primary choose-from-library job. Cost if wrong: an extra request control and some initially empty library views, rather than a large new subsystem.

Owners D3/R2/R3/U3/Q1. Test highest unowned scores under library scope, owned exclusion under discovery, unknown-ownership cold start, scope-specific caching/idempotency, and empty scope without fallback.

### A2 — Expose capabilities honestly and give sparse users a route through

Ruling: Keep available_minutes and energy in typed contracts for recorded declarations/forward compatibility, but do not show them as active recommendation filters while current candidates cannot assess them. Explain the limitation before interaction in a secondary preferences detail. Use primary copy “Choose from your Steam history and preferences”; secondary labels “Similar games”, “Shared interests”, and “Recent games” must match actual policies. No proven playstyle, session, difficulty or cross-platform inference claim. “Check on Steam” is the external CTA when price/availability/device suitability are unknown. Add a “Continue with preferences”/“Explore with limited data” path after blocked first sync, using existing editor and neutral R fallback. A versioned limited-evidence profile may have zero observations; D3 must not require a successful Steam import merely to use this explicit fallback. No fabricated ownership or telemetry. Cost if wrong: fewer impressive-looking controls; genuine support can be promoted later.

Owners D1/R1/R2/U1/U2/U3/Q1. Browser test zero history + blocked sync + two declared interests, skip declarations, unavailable catalog, and no active unsupported fit control. Broader generic catalog-tag preference vocabulary is required before M4, not a reason to hold M2 for a taxonomy rewrite.

### A3 — Keep usefulness separate from novelty

Ruling: Preserve three attributable unexpected played/bought titles as the original discovery milestone, not the overall efficacy verdict. Before M3 observations, R6c/U4 prepare a short private protocol/log for every genuine choice occasion: intended scope, shown policy/run, chose/no suitable choice/deferred/no gaming opportunity; later tried/not tried/unknown, enjoyed/not for me/unsure, returned/satisfactorily finished, attributed influence and already-known status recorded before action. Known status must persist in the study record and cannot later become an unexpected win. A manual private worksheet is sufficient initially. Record unprompted later use separately. Day14 is a review point; insufficient opportunities and inconclusive are valid results. A small prospectively assigned familiar-only versus evidence-policy comparison uses equal scope/presentation; if only a blinded paired-list exercise is feasible, explicitly leave real-action superiority untested. Never tune on held-out outcomes or count absent follow-up as dislike. Cost if wrong: modest study-record burden, measured during use; no extra evaluation service.

Owners R6c/U4/Q3; does not block M2 implementation. Durable in-product awareness state can follow if repetition is observed; permanent exclusion must never be misrepresented as “already known”.

## Data and architecture rulings

### A4 — Coherent catalog features

Ruling: A bulk source that omits tags cannot replace enriched tags with empty tags. Distinguish missing from explicit empty. Store embedding input hash and encoder/model version; only a vector matching the current canonical embedding input and encoder is eligible for vector retrieval. A material name/tag input change invalidates it and queues recomputation; tag-only fallback remains available. Existing vectors without proven matching provenance are unverified, not silently stamped valid. The R6a baseline preserves old behavior first; current vectors can then be rebuilt through the existing local encoder without new paid provider work. Catalog versions advance on meaningful published input changes, not every irrelevant write. Tests cover seed→enrich→embed→metadata change→rebuild and rerun idempotency. Cost if wrong: temporarily reduced vector coverage and a bounded local rebuild; avoids silently contradictory evidence.

Owners D1 schema/catalog seam and R1/R2; acceptance before M2. Freeze field names with the schema lane before consumers. No new embedding service.

### A5 — State-dependent affinity, immutable observations

Ruling: Preserve recorded history, but a `not_for_me` title cannot supply positive retrieval anchors or affinity explanation citations. Store each contributing app's weight, tags/facets and vector/immutable feature reference once in the profile source snapshot; derive a small current affinity projection from those sources plus preference/state revisions. Aggregate anchors alone cannot reliably subtract one rejected member. Game exclusion means do-not-show unless separately disliked; completed, paused or played_elsewhere do not automatically erase positive support. No genre-wide negative inference from one correction. Mixed-anchor tests prove rejected support disappears while still-supported neighbors and independent interests survive. Cost if wrong: slightly larger profile source snapshots and projection work, with explicit user testimony respected.

Owners D1/R1/R2/R3/R4/R6b; settle interfaces before profile/ranker implementation. No raw library copy per run.

### A6 — Admit identities and reconcile current membership

Ruling: Every valid successfully imported owned Steam app gets a minimal catalog identity if absent; metadata readiness is independent. Minimal identity supports user corrections even when embedding/tags/reviews are unknown. Queue bounded enrichment using existing catalog adapters; do not require catalog-wide expansion or accept arbitrary client IDs as verified games. R6a measures both owned-title and playtime-weighted catalog/embedding coverage, with missing support explicitly unknown. R2's owned fallback can include minimal identities with limited-evidence reasons rather than fabricate features.

Current library membership is separate from retained history: add last-seen complete snapshot/revision and current-presence provenance. A valid complete snapshot atomically reconciles absence, including an explicit zero library. Partial/private/unavailable responses preserve prior membership with stale status and never imply refund/dislike. A first account without a complete snapshot has unknown ownership. Acquisition/source events must respect these distinctions. Cost if wrong: small additional identity/presence state; prevents stale ownership and irreparable missing games.

Owners D1/D2/R1/R2/D4. Test nonempty→complete empty→nonempty, private/partial unchanged membership, missing-catalog owned game correction, and no unknown ownership presented as discovery.

### A7 — Bound work and make complete export feasible

Ruling: Do not embed the same 384-dimensional candidate vector separately in every persisted run. Store immutable public catalog feature blobs once, keyed by a canonical content hash, and reference them from bounded private candidate traces/profile sources. Hash includes encoder/input provenance and all features needed for replay; store per-user scores/adjustments only in private traces. Keep relational references or an explicit reference index so retention cannot delete referenced features. Issued items/reasons/events remain immutable. A single shared SQL feature store is sufficient; no external object store/service.

D3 claims generation by account incarnation + normalized input version key (forced calls also include request_id) before expensive work, with a bounded renewable lease, recovery and short claim/finalize transactions. Duplicate callers reuse/wait for the same result; busy timeouts return a typed retryable response without charging. Keep existing final generation/version checks and idempotency. Use the D1 lease patterns, not a second broker.

D5 streams a complete stable owner export (streamed JSON or documented JSON archive with the same complete fields), including referenced feature blobs once. Remove the planned 25MiB whole-bundle refusal. Bound memory and concurrency; no truncation/manual-only normal-usage fallback. Q2/R6b measure cold/warm p95 and storage growth with representative fixtures. Initial private budgets: warm current GET p95 ≤500ms; generated recommendation p95 ≤5s on the declared local target excluding provider sync; a 90-day fixture with10 distinct successful runs/day uses ≤250MiB incremental per-user evidence excluding shared public catalog blobs. These are engineering acceptance budgets, not claims of current performance; investigate violations before M2. Cost if wrong: a small shared-feature/claim schema; preserves replay without growth dominated by duplicate vectors.

Owners D1 schema/D3/D5/R2/R6b/Q2. Keep fairness and rate admission separate from the successful-refresh quota. Test concurrent same-key misses do one generation, failed lease recovery, referenced-feature retention, and complete >25MiB export with bounded memory.

### A8 — Erasure survives recovery

Ruling: Before acknowledging deletion, durably record the erased account generation UUID and UTC time in an append-only erasure journal outside the database backup/restore set, under private filesystem access controls. No gameplay or provider credentials belong in the journal; globally unique generation IDs are enough to identify restored rows. A write/flush failure prevents a false deletion acknowledgement. Define and test crash recovery/idempotent reconciliation so an acknowledged or durably requested erasure cannot become active after DB failure. Restore stays quarantined until the latest journal is available, erased generations are removed, old sessions invalidated and queued jobs fenced. A private operator-owned file plus independent recoverable copy suffices; no extra service. Retain journal entries at least as long as any retained backup could contain that generation; do not promise deletion from old offline backups. Cost if wrong: another small operational file to protect; no-resurrection then has an enforceable recovery boundary.

Owners D5/Q2/Q3. Add backup→erase→restore→reconcile→API/worker smoke, journal unavailable/failure and same-Steam new-generation tests. Document active-data erasure and backup expiration distinctly.

### A9 — First value and background collection

Ruling: Publish a usable limited-evidence profile after library/recent import, independently of remaining achievement slices. Achievement enrichment updates it later. Cache public per-game schema/percentage responses across users by app/version/freshness instead of fetching identical public data per user. Prioritize library work over background achievement continuation; retain existing retry/fairness rules. “Active linked user” means authenticated app activity within the prior30days; timestamps record actual use, not polling. Default periodic library/achievement refresh applies only to these accounts; explicit sync remains available. Measure first-choice readiness separately from full enrichment completion. Cost if wrong: some early recommendations have less evidence, clearly marked, in exchange for useful first value.

Owners D1/U1/R1/Q1/Q2. Test 121-app achievement cycle does not block library-based decisions, public metadata is shared safely, dormant users do not consume periodic provider work, and first-user privacy fallback from A2 remains reachable.

## Delivery decisions

- P0 remains valid: isolated integration branch and original baseline are preserved. D0 is the safe test-infrastructure prefix of D1a; it may proceed while R6a is prepared. No live migration/sync/profile change crosses the R6a baseline barrier.
- Baseline defects: frontend format failures are owned by the U task already touching each affected file; do not make a separate wide reformat. Preserve existing successful behavior and run required checks on final head.
- The existing stack, private-release scope, pilot flags, worktree ownership and review pipeline stand. These amendments are targeted corrections, not a new planning phase or a public-launch authorization.
- Architecture/product report findings are hypotheses or source-confirmed defects as labeled. A green code suite cannot prove repeat use, enjoyment, cross-platform transfer or market demand.
