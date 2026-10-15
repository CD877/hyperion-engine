# R3 CORE independent spec and quality review

Current verdict: **PASS — R3 CORE, including scoped closure of both P2 evidence-provenance findings.** This verdict concerns the explicitly unactivated CORE prefix only. Full R3/D3/R4/M1/M2 acceptance is not claimed.

## Scoped closure review

- Reviewed fix range only: `73db5f618fc2b228ed94db6c2a980f8a8b74f13e..4865638945aeeeca410894093d863ae99d8456c5`.
- Exact fix code head: `27f26c6bef4b8debca4dfff346870dd2b6520589`.
- Exact final/report head: `4865638945aeeeca410894093d863ae99d8456c5`.
- Independently verified the same selected checkout/branch, clean Git status, eight scoped fix/report paths, documentation-only final commit and clean range `git diff --check`.
- Read `r3-core-fix-report.md`, the complete scoped source/test/contract-document diff and the unchanged centroid implementation needed to verify exact contributor equivalence. No new findings in this closure scope.

**P2 vector contributor finding: closed.** The approved additive `TasteAnchor.vector_app_ids=()` is frozen with the existing tuple fields. The existing projector derives the IDs from the same verified, nonnull, positive applicable-weight source list used by the centroid, after current rejection filtering. Observational app/evidence IDs remain intact and distinct. Lifetime, interest and recent anchors receive their exact vector identities. No duplicate load/projector, source fabrication, seed input, public DTO or migration was introduced. Old payloads default to empty vector metadata and fail closed for contributor citations. Pipeline filtering now precedes compact counts/examples, so unrelated vectorless observations neither inflate totals nor displace real vector contributors.

**P2 Mood selected-signal finding: closed.** Positive recent support is selected when Mood actually uses available recent similarity; lifetime/interest support is selected only for the lifetime path, including genuine recent-unavailable fallback. A present zero recent cosine supplies no positive vector citation. Genuine positive contributors to the selected overlap component are retained separately, with exact union/separate counts. Conservative public reasons use effective support/basis rather than an unused diagnostic lifetime cosine. Numeric ranking, factors, diversity and seed expressions remain unchanged.

Independently reran only the two original read-only synthetic reproductions, with the same selected source import proof and existing test factories. Both now pass: mixed verified/vectorless/unrelated case has `app_ids=(1,)`, `sample_size=1`, unchanged `anchor_cosine=1`/`overlap=0`; Mood recent-zero/lifetime-positive/no-overlap has no observed-affinity ref, unchanged zero base score and `Limited evidence: available catalog candidate.` No suite, SQL provisioning, private corpus or provider work was repeated.

Supplied closure evidence was reviewed and reused: 191 relevant R1/R2/R3/profile-persistence/fixture tests passed without skips/failures; full Ruff/format/mypy passed (124 source files); six before/after mixed-vector/tag-only cases preserve order, eligibility, scores, original features, factors and seeds with payload SHA256 `90dac4d9b2b94e75f48e575cf0886144461118a8389ba1b96f865aaab8e21de9`; own disposable target `7e84c8b905ff` was removed; final 140-commit Gitleaks scan reported zero findings. New reviewed tests cover exact producer membership, >9 unrelated observations, selected vector plus genuine overlap, positive/zero/unavailable recent support, old-payload default/immutability and tag-only compatibility. These supplied results are not represented as independently rerun checks.

The earlier private audit remains evidence for its original declared source. Its tag-only fallback and the fix's unchanged tag-only/ranking calculations justify avoiding a redundant private rerun here; this closure does not recertify final corpus output. All previously listed serial full-R3/D3/R4, activation, corpus, actual 900-run A7/storage and p95 gates remain open. The roughly 262.8MiB extrapolation remains a Q2 warning requiring actual measurement/resolution before activation/release.

The original review below is retained as the historical record; both findings are resolved by the closure above.

## Exact reviewed identity and scope

- Checkout: `X:/Projects/Hyperion-worktrees/shared-ranking`.
- Branch: `codex/hyperion-shared-ranking`.
- Accepted base: `8231c99d0201b76719fad34dd50d22b532c6d5c1`.
- Code head: `283b891ea29afa2df7bf1ef9701ea968641d714b`.
- Final/report head: `73db5f618fc2b228ed94db6c2a980f8a8b74f13e`.
- Independently verified clean tracked/untracked Git status, exact branch/HEAD, permitted nine source/test/contract-document paths plus the report, documentation-only final commit, and clean range `git diff --check`.

Read the R3 brief, current coordinator CORE/AffinityProjection/retrieval_metadata rulings, A1–A9 amendments, the central recommendation plan including preceding contracts, actual selected-checkout CLAUDE.md, r3-core-report.md, assigned source/test/contract changes and the existing affinity producer needed to trace citation provenance. Current approved contracts supersede historical CLAUDE.md heuristic assertions. No product edits, helpers/subagents, private dataset reads, provider calls, provisioning or SQL reruns were performed.

## Original findings — resolved

### P2 — Count and cite actual vector contributors, not every anchor observation

Path: `backend/src/hyperion/recommender/pipeline.py`, lines **151–153**, with the false total/citation materialized at lines **169–172, 208–224**.

Scenario: retain source 1 with a verified V1 embedding and RPG tag, plus source 2 with no embedding and only an unrelated tag. Rank an eligible candidate with V1 and a different tag. There is no candidate/source tag or facet overlap. The existing projector correctly computes the aggregate vector only from source 1, but its lifetime anchor's `evidence_ids` also describes source 2's retained observation. Copying every anchor ID into `used_ids` causes source 2 to become a purported similarity contributor and public example.

Independently reproduced output: `anchor_cosine=1.0`, `overlap=0.0`, observed-affinity `app_ids=(1,2)`, `sample_size=2`, `supporting_source_count=2`, `basis=aggregate_anchor_support`. Actual vector contribution is from one source. With enough such unrelated vectorless sources, the compact examples can also displace the real vector contributor. The `per_title_similarity_assessed=false` label does not correct a false aggregate contributor count or a noncontributing example.

Fix: retain actual verified vector-contributor identities for the selected aggregate in the existing trusted projection/producer seam, and combine those with actual candidate-overlap contributors before counting/bounding examples. Do not duplicate feature loading/projectors or infer per-title cosines. If a narrow upstream internal contract adjustment is needed, obtain the coordinator's scoped ownership handoff. Add mixed verified/vectorless/unrelated-source regression coverage, including >9 examples, and verify unchanged scores/order/seed and exact contributing-source totals.

### P2 — Do not emit unused lifetime support as Mood's selected evidence

Path: `backend/src/hyperion/recommender/pipeline.py`, lines **150–156** and **214–216**; public manifestation in `backend/src/hyperion/recommender/run_adapter.py`, lines **102–106**.

Scenario: fresh Mood projection has a recent V1 source and an older V2 source; the candidate is V2 with no shared tags/facets. Mood correctly selects its available recent cosine of zero rather than falling back to lifetime. However, unconditional lifetime-ID collection still retains the old V2 source. Since selected `similarity=0`, that citation is labeled `basis=tag_facet_overlap` despite zero overlap; `_item` then reads the unused lifetime component and emits an aggregate-similarity reason.

Independently reproduced output: `anchor_cosine=1.0`, `recent_cosine=0.0`, `overlap=0.0`, `base_score=0.0`, observed-affinity `app_ids=(2,)`, public reason `Catalog similarity to an aggregate of retained positive-play evidence.` The selected Mood components provide no positive support for this reference/basis. This breaches the CORE requirement that scoring and explanation consume the same actual support, even before R4 enrichment.

Fix: collect lifetime anchor support only when lifetime is the selected similarity (non-Mood, or actual Mood recent-unavailable fallback); collect recent support when recent is selected and positive. Add overlap support independently only when it contributes. Render the reason from the effective supported component/basis rather than any nonzero diagnostic component. Cover recent-zero/lifetime-positive/no-overlap and recent-unavailable lifetime fallback. Scores/order/seed need not change.

## Verification attribution

Independently run:

- Exact Git identity/scope/status and range whitespace checks above.
- One bounded synthetic read-only Python check using `runpy.run_path('tests/recommender/test_pipeline_parity.py')` and that file's existing synthetic factories. Runtime: `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`; cwd/PYTHONPATH selected shared-ranking checkout. Printed `hyperion.__file__` resolved to `X:/Projects/Hyperion-worktrees/shared-ranking/backend/src/hyperion/__init__.py`. Both scenarios above reproduced. No test DB or private corpus was involved.

Supplied author/coordinator evidence, read and reused rather than rerun:

- 72 focused tests passed; three SQL cases were run separately.
- Final bounded 430-test invocation: **428 passed, two Windows WinError10055 infrastructure failures**. Four serial SQL checks subsequently passed, including both failed nodes and rollback/fencing siblings. The 430-test invocation itself is not relabeled green.
- Full Ruff check/format and mypy passed; producer public fixture unchanged; final 138-commit Gitleaks scan reported zero findings.
- Real R2→generator→D3 SQL public-feature FK/readback, rollback and old-generation/Redis fencing proofs.
- Private preserved-input audit validated 21 payload hashes/source hashes and unchanged order/scores after compaction; audit SHA256 `1e862a4906f8bfba53e1d046706ccc4aff8ed4757d3261f82e2eb5189ca63d05`. Raw private data was neither requested nor inspected.
- Representative actual 102-candidate run is about 291KB. Persisted content/trace/impression sizes and the roughly 262.8MiB/900-run extrapolation are an A7 warning; actual 900-run/Q2 storage acceptance remains open. The author report's 660,613 canonical JSON / 306,186 pg-column bytes differ slightly from the rounded coordinator handoff; both indicate the same open budget risk, not a CORE persistence finding.

## Other inspected CORE contracts and deferred boundaries

Direct exclusion/state/dismissal/current-membership scope checks precede per-candidate scoring and leave rejected traces at zero with no preference adjustments. Soft explicit factors cap to [0.25,4]. Mode tuples, union-wide stable MMR, missing-vector handling, pilot fail-closed behavior, canonical bounds/references and pure immutable projections align with the CORE contract. Canonical generation passes the existing detailed affinity; omitted affinity remains declaration-only. The sole version producer and seed path are preserved. Private default-empty deeply frozen metadata is additive, old payload hydration is tested, actual SQL readback is supplied, and diagnostics are not projected as item facts or used for seed/score/strength. Unsupported duration, difficulty, inactivity, HLTB, social and confidence inferences are absent from the new CORE path. Compact source counts/references remain blocked by the findings above.

Explicitly deferred, without claiming acceptance or treating the deferral itself as a defect:

- R4's final sole reason/classification enrichment and frozen top20 factual review.
- D3 consistent real input loader, captured-generation HTTP/saved-run wiring and DB-success-only route quota.
- Serial engine/decision compatibility activation, removal of old duplicate heuristics and hardcoded person registry after the D3/D2 seams are ready.
- D4 actual served this-run projection, confirmed-zone next-midnight expiry/digest/idempotency integration.
- Activated-surface preserved-corpus R3/R4/R6 replay with explicit verified-vector provenance, actual 900-run storage fixture and cold/warm p95 acceptance.

The tag-only legacy comparison does not establish policy superiority. No full R3, D3, M1 or M2 completion is inferred from CORE checks.
