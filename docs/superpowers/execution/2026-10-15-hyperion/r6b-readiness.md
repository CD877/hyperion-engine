# R6b readiness — bounded read-only preparation

Prepared 2026-10-16. Product implementation remains undispatched. Accepted read source is `X:/Projects/Hyperion-worktrees/private-release` at exact `b6f074850784293dddf10be3a4211da05307185f`; reads used `git show <exact-sha>:<path>`, so later integration movement cannot change this audit. No HEAD/worktree/product-file change, SQL target, provider call, runtime/build/install, private rerun or fill was performed. Only this C readiness note is authored. No helpers.

Read the complete R6b brief/activation handoff, binding A1–A9 and A10 account-context integration/contract context, current coordinator seams, accepted R6a capture/compatibility reports and reviews, and relevant accepted R1–R4/D3/D4/D5 reports/reviews and actual source/contracts/tests. Accepted D3 activation has no unresolved scoped finding; its eight explicitly declined judgments remain separate gates. Producer review results are reused evidence, not new executions.

## Readiness decision and actual dependencies

The pure R1 profile input port and canonical repository retrieval port already exist. There is no profile/SQL prerequisite for the required offline CLI. The only new producer seam needed is the coordinator-approved R3 helper below; R3 owns it and its shared generator-path/owner-failure parity tests. Wait for its accepted integration, the parent's exact implementation base/output checkout and the production lane before editing product code. Current R3 cleanup concerns unused legacy definitions; it does not authorize algorithm changes. U4's active UI work is independent of the offline adapter, but the final measured/reviewed head must be identified explicitly.

Q2 runtime/journal mechanism preparation is complete; full package/recovery remains separate. R6b owns **one** definitive 900-run/storage/performance report. Q2 consumes that same report; no second fill. The prepared Q2 tooling image intentionally contains old `1569c2b` source and cannot certify final-source behavior. Reuse dependency/model layers only with explicit final source/module/lock/model identity proof. If final HTTP measurement uses the package runtime, coordinate that source/image handoff before starting the single fill.

## Original dataset and recorded comparator reuse

Protected source stays at integration `backend/evaluation/local/2026-10-15`. This preparation rechecked manifest SHA256 `1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f` and observed the 21-file manifest inventory. Only manifest metadata and payload field names/types/counts were parsed; no raw private values/titles/IDs/history were printed, copied or sent for review. No hash/ACL mutation occurred. Full per-file hash/length/ACL/ignore revalidation belongs immediately before the authorized derived freeze, then again afterward.

The captured source is exact `94e5559f1c0a45e275d0f92435c24511aa4da71a`, schema0009, as_of `2026-10-15T20:43:15.659898+00:00`. Recorded counts: catalog 19,219; owned 121; unlocks 2,833; snapshots 242; percentages 2,833; exclusions/feedback/platform rows 0. Only 111/121 owned titles have captured catalog support; retain the missing 10 in both title and playtime denominators (recorded weighted coverage 96.8767%). Baseline embeddings lack current verified provenance: never stamp them verified. Do not add a minimal identity or rebuilt vector to the original captured universe/evidence.

Existing private inputs are `catalog.jsonl`, owned/unlock/snapshot/percentage JSON, `preferences.json`, `tag_idf.json`, coverage, exclusions and legacy feedback. `preferences.json` contains a wrapper with origin/version/declaration and nested `preferences.facet_weights`; use that exact adapter, not a flat guessed format. Account keys are aliased; map only to a fixed synthetic internal subject in memory. Convert date fields explicitly and project a fixed current-ORM allowlist; never pass the alias into integer owner columns or invent columns absent from schema0009.

`baseline_profile.json` and seven `profile_observations.json` records are historical legacy profiles, not new evidence snapshots. `legacy_channel_inputs.json` retains per-phase channels, scorer inputs/state, pre-normalization component outputs, candidate IDs, catalog/profile/IDF/preference references, and exact owned/abandoned pool state. Three `legacy_<mode>_top20.json` and three decision reports preserve original issued explanations/results. `familiar_only.json` includes all 19,108 eligible unowned candidates and recorded top20 under centroid cosine / unowned / not excluded / >=50 reviews / app-ID ties.

Reuse these recorded comparator outputs and components, bound to their original source/hash/scope. Legacy recommendation output is discovery; decision owned/unowned sections must be matched explicitly against current library/discovery scopes. Do not treat old all-section totals or a discovery-only comparator as current-library competitors. A familiar-only library counterpart is absent from the recorded comparator and must be labeled unavailable unless separately defined as a derived comparator. Never call the current cleaned legacy adapters a baseline executable. `backend/tests/evaluation/legacy_baseline_runner.py` can isolate exact legacy code in a local shared Git clone for schema0009 exporter compatibility tests; it is not an offline replay CLI and must not be used to recapture the real baseline. Recorded outputs make recapture unnecessary.

## Exact canonical ports to use

The actual R1 pure input seam is:

```python
build_profile_from_data(
    steam_id: int, games: Sequence[OwnedGame],
    achievements: Sequence[PlayerUnlock], catalog_games: Sequence[CatalogGame],
    percentages: Sequence[GameAchievementPct], *, as_of: datetime,
    declared_inputs: PreferencesOut, expected_encoder_version: str | None,
    current_owned_app_ids: frozenset[int] | None, tag_idf: Mapping[str, float],
) -> ProfileBuildResult
```

It returns the real immutable `profile`, `source_contributions`, `public_features`; wrap them in the existing `ProfileSnapshot(snapshot_id, profile_version, profile, builder_version, ingestion_revision, catalog_version, source_contributions=())`. R1 `BUILDER_VERSION` is `evidence-v1.0.0`. Use the frozen IDF map with its original hash; exact old/current IDF formulas both use tagged-document log(N/df), clamped [.3,3]. No second evidence builder or session is needed. Build via real transient ORM row values and the real builder. Feature conversion is the existing `catalog.store.catalog_feature_from_game(game)` backed by R1 `_public_feature`; hashing/provenance comes only from `CatalogFeatureData` and the accepted feature-contract helpers.

The frozen owned set can be an explicitly declared **legacy membership projection fixture**; the capture has no new complete-import ledger or successful-stage freshness proof. Set library/achievement freshness unknown rather than treating exported `as_of` as a sync success. Provide separate unknown-membership and sparse synthetic cases. Original observations remain immutable when `not_for_me` removes positive affinity support.

Actual repository port in `recommender/channels.py`:

```python
class CandidateRepository(Protocol):
    async def load_sources(self, hashes: Iterable[str]) -> dict[str, CatalogFeatureData]: ...
    async def fetch(self, query: RetrievalQuery) -> tuple[CatalogFeatureData, ...]: ...
    async def ensure(self, features: Iterable[CatalogFeatureData]) -> None: ...

async def retrieve_from_repository(repository, inputs, request, *,
    expected_encoder_version: str | None,
    policy_version: str = EVIDENCE_POLICY_VERSION) -> RetrievalResult: ...

async def generate_ranked_run(session: AsyncSession, steam_id: int,
    request: RunRequest, inputs: RankingInputs) -> GeneratedRun: ...

# Approved R3-owned additive helper, pending accepted integration:
async def generate_ranked_run_from_repository(repository: CandidateRepository,
    steam_id: int, request: RunRequest, inputs: RankingInputs, *,
    expected_encoder_version: str | None) -> GeneratedRun: ...
```

R3 factors only the existing detailed-result -> `rank_candidates(..., PilotFlags(), affinity=detailed.affinity)` -> `build_generated_run(...)` path. Both generators retain the owner check and identical evidence/reason/metadata assembly. Current SQL wrapper still calls `retrieve_candidates_detailed`, obtains `encoder.verified_encoder_version()` and creates `SQLCandidateRepository`; no existing signature/policy/seed change. Offline calls use explicit trusted encoder identity (None for original unverified capture), immutable feature memory and no-op/validating in-memory `ensure`, with no SQL/provider/model load.

`RankingInputs(auth_generation, profile_snapshot, preferences, game_states, catalog_version, prefs_revision, state_revision, feedback_revision, active_dismissed_app_ids, active_dismissal_digest, library_synced_at, achievement_synced_at, current_owned_app_ids)` is the sole immutable captured input. `RunRequest(request_id, mode, context, as_of, force_refresh=False, scope='library')` uses UTC. `RunContext(available_minutes=None, energy='any', social='any', discovery='balanced')`. Evidence policy version is the sole `recommender.version.EVIDENCE_POLICY_VERSION='evidence-v1'`.

## Frozen repository semantics and required parity

Memory must contain the full frozen 19,219-catalog universe, while canonical retrieval retains its <=300 candidate / <=1,200 inspected / <=140 retrieval query bounds. Do not replace retrieval with a preselected top pool or evaluation-specific scoring. The existing `tests/recommender/test_channels.py::Repository` is a weak synthetic fake and is insufficient: it omits SQL pre-LIMIT scope/block filtering, uses dot product instead of cosine, and sorts backlog only by app ID.

The faithful frozen **storage adapter** must match actual `SQLCandidateRepository.fetch` before limit/offset: explicit blocked states/dismissals and three-valued ownership scope; verified 384-D vector predicates/current provenance and cosine-distance/app-ID order; case-insensitive tag and canonical facet/name matching with review-count-desc/app-ID order; backlog current-membership, facet/tag-interest-first then coalesced retained playtime/app-ID order; exploration seeded MD5(`seed + ':' + app_id`), reviews-desc/app-ID order with known-owned/omit exclusions. Preserve bounded paging and source-hash lookup/validation. Pure orchestration already rechecks provenance/eligibility and owns channels/quotas/refills/affinity/merge/seed; do not duplicate it.

Meaningful representative guarded SQL-vs-memory tests must cover each query kind, non-unit vector magnitudes/ties, mixed-case tags/name-derived facets, missing/minimal features, unknown/empty membership, rejected/blocked winners before limits, backlog playtime ties, seeded exploration, pagination and shared-feature hashes. Then prove full canonical generator parity with timing diagnostics normalized only for comparison; elapsed timings are observed and need not be byte-identical. No score/order/seed/citation normalization is allowed. Operational diagnostics never become evidence or ranking inputs.

## Existing evaluation/test surface and missing R6b work

At accepted b6f0748, `backend/evaluation` contains the standalone exporter, README and manifest schema/example only. Existing `tests/evaluation` contains exporter/legacy compatibility tests and the child runner; there is **no** `src/hyperion/evaluation` package, freeze/run CLI, split/outcome/metric implementation or versioned frozen adapter yet. Add those only after clearance. Existing useful producer proofs are profile evidence/affinity/builder SQL tests; channels/SQL facet parity; pipeline parity/immutable R4 facts; D3 run input/routes/quota/trace references; D4 events/observation dates; D5 export/retention. Their green historical runs do not replace R6b tests or final Q1 aggregate acceptance.

Required CLI remains `python -m hyperion.evaluation freeze --source evaluation/local/2026-10-15/manifest.json --out evaluation/local/2026-10-15/frozen-v1` and `... run --dataset .../frozen-v1 --policies familiar-only,legacy,evidence-v1 --out .../comparison-v1`. Freeze validates completed schema/source/hash/path/consent and serializes immutable real typed inputs; run uses the R3 canonical helper. Both must prove no network or live DB access. Original hashes remain unchanged; derived artifacts stay in protected ignored children. Only synthetic fixtures/schema/examples are committed.

Implement chronological split/leakage checks, title grouping, no future feedback, saved exposure-before-action checks and frozen `Outcome(run_id: str, app_id: int, action: str, unexpected: bool)`. Deduplicate titles/editions; acted unexpected counts only prospective unexpected + visible exposure + attributed influence + later started_reported/bought_reported. Intention/wishlist/store/install and source-observed presence/playtime are separate. Zero original feedback means no invented positive/negative or acted outcome. Report overlap, explicit state/preference/claim violations, lineage, unknown-evidence/source/coverage and edition metrics with counts. Recall requires labeled positives; precision/NDCG require relevance labels and otherwise are unavailable. Ablations reuse canonical APIs with explicit versioned input/channel treatment and limitations; no hand-tuned alternate scorer or false superiority claim.

## Single definitive A7 fixture and HTTP plan

Run only after final source/runtime identity and unchanged strict D0 create/parse/Compose-label/loopback/sentinel/connected SQL identity checks. A bounded `pool_size=2,max_overflow=0` engine may then use the identical validated URL, immediately repeat `check_database`, and dispose before exact-target teardown. No D0 changes, NullPool bypass before identity, host tuning, provider calls or original-source writes.

Fixture: full frozen catalog plus declared synthetic account remap, 90 retained synthetic UTC days x 10 successful ordinary distinct mode/scope/context runs/day. Use actual canonical generation/service persistence with complete lineage, daily profile/source/membership and stage-version fixtures, and explicit representative event/request/claim/impression overhead. Prefer real daily canonical profiles and per-key generation; do not reuse one profile or identical rerank 900 times. If a bounded representative complete-result variant method is chosen, validate each legitimate day's captured identity/key/seed/result relationship explicitly; new request UUID alone never defeats ordinary caching. Keep strict quota and service validation. Explain counterfactual clocks/membership projection and do not present them as newly observed personal activity. Daily membership/source records are storage-fixture evidence, not retroactively captured provenance.

Actual production seams are `create_or_reuse_run(session_factory, steam_id, request: RunCreate, generate, now, *, expected_auth_generation, input_loader=None, input_preparer=None)->RunResult`; `inputs.load_inputs(session,steam_id,request,*,expected_auth_generation)->CapturedInputs`; `inputs.prepare_inputs(factory,steam_id,now,*,expected_auth_generation)->None`; and non-building `inputs.load_identity(...)->GenerationKey`. Current profile service supplies exact identity/snapshot; GET never builds. `record_event(session,steam_id,run_id,event_request,now,*,expected_auth_generation)->EventResult` supplies representative real event rows. Actual D3 `read_saved_content` and `resolve_candidate_trace` validate old/full and `candidate-trace-ref-v1` representations; full canonical trace stays in saved GeneratedRun and relational feature FKs remain.

Count each committed `created=True` success atomically and checkpoint failure evidence; require exactly 900, expected variants/day, current/profile/source/membership/event/request/claim/impression counts and lineage/FKs. Measure baseline/final relation heap/table/index/TOAST totals with shared tables separately; TOAST is already included in totals. Physical incremental private budget is <=262,144,000 bytes (250 MiB). No extrapolated pass, omitted overhead, deletion/vacuum trick or raised budget. If failed, return table attribution to D3 before M2. The old 600-run 299.53125 MiB failure and 100-run 23.84375 MiB improvement are historical, qualified measurements; neither is final acceptance.

Measure actual HTTP `GET /recommend/runs/current` p95 <=500 ms and genuine new `POST /recommend/runs` generation p95 <=5 s, excluding provider sync, on declared hardware/runtime. Capture real session/CSRF/account-incarnation, live freshness/quota envelope and normal rate admission. Use a declared warmup and enough successful samples (target >=100 each), retain cold observations separately, avoid conflating same-ID/cache hits with generation or counting 429/error responses as success latency. Pace within actual rate limits; GET must not build profiles. Cover overlapping anchors, sparse/unverified features and full catalog. Retrieval-only timing and three-sample maxima are not HTTP p95. Persistence fill and HTTP phase share one fixture/accounting report; later latency-generated runs must be separately counted so they cannot contaminate the 900-run storage endpoint.

Final R6b report must identify exact base/head/runtime/module/lock/model identities, commands/failures, protected dataset/output hashes/counts, actual latency distributions/sample method, physical table attribution, limitations and cleanup. Focused tests/statics/format/diff/verified Gitleaks then one self-review and fresh parent scoped review precede integration. Q1 browser/full aggregate, Q2 physical package/backup/journal recovery and Q3 release evidence remain separate. M3 real-use outcomes and public efficacy remain unassessed.
