# Hyperion r3 implementation brief

Prepared only: dispatch supplies the actual reviewed base SHA, worktree and cleared dependencies. Do not choose another checkout or start dependent work prematurely. User authorized full delegated private-release development and routine reversible checks without approval stops. Read approved design and execution-amendments.md; A1-A9 override conflicting older section text.

Implement one shared ranking/policy/run_adapter consuming reviewed R2b and D2. All surfaces use identical exclusions, preferences, scope and provenance before display limits. A5 not_for_me removes positive support from mixed anchors without erasing observations or unrelated interest; explicit exclusions are do-not-show, completed/elsewhere do not mean dislike. No fabricated duration/difficulty/HLTB completion/inactivity bounce. A1 defaults library, never silently switch into shopping; unknown ownership stays unknown. Preserve immutable captured baseline, run fixed-corpus top20 read and hand D3 precise generator seam. No new learned weights or enabled pilots.

Consume actual sole-producer typed contracts and docs/contracts/fixtures/private-api-v1.json; no divergent DTOs. No helpers/subagents, unrelated refactors, raw-data commits, public publication, provider provisioning, or live-data tests. Use meaningful focused tests and one self-review; commit only owned changes. Write full report with commands/results/exact base/head/contract changes/limitations at docs/superpowers/execution/2026-10-15-hyperion/r3-report.md. Parent supplies independent scoped review and integration.

## Binding global constraints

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


## Scheduling clarification

Read the latest coordinator-seam-decisions.md R3 CORE ruling. Start real unactivated shared policy/pipeline/generator and pure parity projection. Do not route existing HTTP callers through an unavailable D3 loader, preserve Redis precharge on the new path, create a second loader, or manufacture a production scorer. Actual legacy adapter activation/removal of duplicate heuristics and preserved-corpus top20 plus D3/R4 integration remain explicit final R3 gates; CORE acceptance cannot mark full R3/D3/M1 complete. R4 owns enriched evidence/classification before activation; any interim generated facts must remain conservative and typed. Exact assigned dispatch defines accepted base and allowed paths.

## Exact approved task section

### R3: Share ranking, preferences, exclusions and series policy (2.5–4 days)

**Files:** R3 row. `pipeline.py` produces `rank_candidates(candidates:tuple[Candidate,...], inputs:RankingInputs, request:RunRequest, flags:PilotFlags, *, affinity:AffinityProjection|None=None)->tuple[CandidateTrace,...]`. The canonical generator supplies R2b's already-computed immutable `RetrievalResult.affinity`; omission supports explicit declarations only, with observed source affinity unavailable. See the latest coordinator seam ruling. `run_adapter.py` exports `async generate_ranked_run(session, steam_id:int, request:RunRequest, inputs:RankingInputs)->GeneratedRun`, called by D `recommendation_runs/service.py`. No profile rebuild or preference read inside the generator.

- [ ] Add policy tests with the R2 `candidate` factory. `CandidatePolicyFacts` contains `explicit_state:str|None`, `excluded:bool`, `enjoyment:Literal["enjoyed","not_for_me"]|None`, `averse_facets:tuple[str,...]`, `interested_facets:tuple[str,...]`, `playtime_minutes:int|None`, `last_played:datetime|None`, `hltb_main_hours:float|None`, all defaulting to None/False/empty tuples. Map D state without inferring dislike from dropped. `eligibility(candidate, facts)->tuple[str,...]` returns exclusion codes; neutral observations return no codes.

```python
def test_inactive_half_hltb_is_not_completed_or_disliked():
    facts = CandidatePolicyFacts(playtime_minutes=600,
        last_played=datetime(2020, 1, 1, tzinfo=UTC), hltb_main_hours=20.0)
    assert eligibility(candidate(10, "backlog"), facts) == ()

@pytest.mark.parametrize("facts,code", [
    (CandidatePolicyFacts(excluded=True), "explicit_exclusion"),
    (CandidatePolicyFacts(explicit_state="completed"), "explicit_completed"),
    (CandidatePolicyFacts(explicit_state="played_elsewhere"), "reported_played_elsewhere"),
    (CandidatePolicyFacts(enjoyment="not_for_me"), "reported_not_for_me"),
])
def test_explicit_state_blocks_actionable_pick(facts, code):
    assert eligibility(candidate(10, "interest"), facts) == (code,)

def test_dropped_does_not_mean_disliked():
    assert eligibility(candidate(10, "backlog"),
        CandidatePolicyFacts(explicit_state="dropped")) == ()
```

- [ ] Run `uv run pytest tests/recommender/test_policy.py -q`; require failing import/function tests first.
- [ ] Remove unsupported scorer components: session/HLTB fit, review-ratio completion/difficulty match, HLTB-presence stickiness match, dropped-curve penalty and candidate-independent timing bonus. Retain honest similarity/tag/facet overlap components with named evidence IDs. Initial scoring uses no newly trained weights: Similar orders by maximum supported anchor cosine; Playstyle by supported tag/facet overlap then cosine; Mood by recent cosine then lifetime fallback. Use stable tuple ordering and map it to internal ordering values for MMR; publish the exact order policy as `evidence-v1`. Do not silently preserve the old 80/20 claim after removing its components.
- [ ] Apply explicit exclusions/completed/played_elsewhere/not_for_me reports first; apply versioned explicit facet preferences to nonnegative similarity/overlap components before ranking; cap aggregate preference multiplier to `[0.25,4]` and disclose each factor internally. Explicit interested facets cannot undo direct game states; the user must change the state. Playing/paused/dropped may receive resume suggestions with truthful status. Explicit interested preferences **do** override inferred low-affinity/old-series soft adjustments. Facet weights below1 are soft aversions, not hard genre exclusions. No generic bad_pick/not_interested event becomes a whole-genre ban.
- [ ] Implement shared deterministic order: eligibility → mode evidence features → explicit preference adjustments → validated series adjustments (identity while pilot off) → canonical internal rank → diversity/edition grouping → projection. Maintain owned/unowned presentation pools but do not normalize a pool and interpret its maximum as certainty. MMR selection acts on all eligible canonical candidates and stable app_id tie breaks; candidates with missing embeddings use no similarity penalty rather than calling `max()` on an empty iterator. Preserve typed ownership and source evidence. Canonical output stores at most24 distinct items, with lead/up to2 alternatives drawn from those items and detail lists capped12 owned/12 discovery. No surface argument exists in generation.
- [ ] Have `engine.run_recommendation` and `decision.service.build_decision_report` become thin compatibility wrappers around `generate_ranked_run`/D run service. Remove `_score_pool`, `_top3_played_embeddings`, `_apply_preferences` and duplicate heuristic definitions after both callers use the shared equivalents. D owns route wiring; do not race-edit route files. `decision/preferences.py` becomes a compatibility adapter to the persisted preference snapshot; remove the hardcoded user registry after D's reviewable seed import is complete.
- [ ] Add parity tests: format the same generated run through both compatibility surfaces; assert overlapping app_ids have identical candidate base/adjusted score, exclusion codes, preference factors and evidence refs. Legacy limit5 versus20 has identical complete candidate snapshot; only projected items differ. Assert a changed explicit preference revision changes MK-like fixture ranking in **both** surfaces; use synthetic tags, no per-person expected ordering. Assert lead/alternative IDs are members of items, at most24 unique items and at most12 per owned/discovery detail list.
- [ ] Add tests for equal scores/single candidate/no embedding, all candidates excluded, all completed, and playing/paused/dropped states. Add contradictory generic feedback and explicit positive preference case: generic feedback has no implicit suppressive effect. Context tests: available_minutes30 with HLTB10h remains not_assessed; low energy remains not_assessed; solo request against verified multiplayer-only capability returns conflict, absent capability returns not_assessed. Conflict cannot silently become assessed after diversity. Run `uv run pytest tests/recommender tests/decision/test_service.py tests/decision/test_preferences.py -q`, then `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`.
- [ ] Add dismissal boundary tests: this_run changes only projected lead/alternatives from saved candidates, not saved serialized evidence; until_tomorrow blocks the app until the confirmed-zone next midnight then re-admits it using a new active-dismissal digest; repeated idempotent dismissal never doubles state changes; permanent exclusion remains separate. D owns event/database/idempotency tests; R owns pure eligibility/projection/time-boundary tests. Run `uv run pytest tests/recommender/test_policy.py tests/recommender/test_pipeline_parity.py -q`.
- [ ] Add the R/D fencing integration test in `test_pipeline_parity.py` using D3's disposable database fixture: pause `generate_ranked_run` after capturing generationA; erase account; recreate same Steam ID with generationB and reset revisions; release generatorA. Assert finalization rejects the stale generation, creates no run/event/quota charge and cannot serve data via generationB's cache. Assert an old Redis session remains rejected even if cleanup is deliberately made to fail. D3 owns lock/transaction implementation; R ensures its adapter never drops or replaces the expected generation. Run `uv run pytest tests/recommender/test_pipeline_parity.py -q` with the disposable DB service running.
- [ ] Gate merge on D adapter integration and frozen before/after top20 per mode. Store traces locally with IDs redacted in shareable review reports. Commit R3 after policy review; keep `recommendation_policy_version` set to the reviewed version, not arbitrary runtime tuning.

**Acceptance:** A common candidate receives identical policy across surfaces; exclusions/preferences cannot be bypassed by small source pools, display limits, modes or exploration. No unexplained manual tuning for the author or friend-stage users.



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.

Ruling: R2b retains frozen retrieve_candidates(session,inputs,request)->tuple[Candidate,...] as compatibility wrapper and adds an immutable detailed-result helper for R3 carrying candidates, notes, effective quotas/coverage and observed query/rejection/latency diagnostics — read-only preparation showed the tuple cannot represent required no_usable_evidence or coverage notes when empty — cost if wrong: one small internal value/helper, no new HTTP/identity DTO or mutable global. Observed diagnostics never enter seeds or scores. R2b owns a tiny recommender/version.py single-producer EVIDENCE_POLICY_VERSION="evidence-v1" (existing deployment allowlist value); wrapper/seed and future R3/D3 reuse it rather than importing an unimplemented policy module or duplicating version constants. Detailed helper may accept an explicit trusted policy_version. R3 owns eventual algorithm activation/version governance; clients never select policy flags.

R2b must consume reviewed D1b catalog.encoder.verified_encoder_version()->str|None and existing public-feature read/ensure/current-row conversion seam, not trust ENCODER_VERSION constant alone or duplicate canonicalization. Parent requested D1b expose narrow existing repository functions/aliases for source hash loading, immutable ensure, CatalogGame->CatalogFeatureData conversion. This is a dependency handoff, not permission to consume uncommitted D1b implementation.

Ruling: D3 successful generator-session exit may commit immutable shared public CatalogFeature writes before private run finalization; R2b ensure_public_features is caller-transaction-owned and never commits internally — R2b candidates can introduce public feature hashes whose rows must exist before final run FK references — cost if wrong: harmless unreferenced public blobs may survive a later private generation/quota conflict and are eligible for shared retention. Validate GeneratedRun/bounds/feature references before public commit; generation failure rolls back. User-owned run/impression/request/current-pointer/quota/state writes remain exclusively in short generation-fenced final transaction. No private account resurrection/charge from public-cache commit. Add a real SQL new-feature/final-FK success and old-generation/failure private-boundary proof. No new schema/service.
