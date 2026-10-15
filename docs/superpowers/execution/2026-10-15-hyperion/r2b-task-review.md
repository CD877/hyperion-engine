# R2b combined specification and quality review

Verdict: **PASS for the bounded R2b retrieval task.** No Critical, Important or Minor source finding identified. Ready for coordinator integration of the two specified commits; this is not R3 activation or private-release acceptance.

## Exact selection and review scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/candidate-retrieval`.
- Selected branch: `codex/hyperion-candidate-retrieval`.
- Reviewed dependency base: `3a8e9f888c78a0871622d38c9541d36a8a9d5ffc`.
- Reviewed implementation/code head: `8612a74960b1b8f2464e9ff56fceecd538b5fdfc`.
- Reviewed report/final head: `e279a736d60294424feb302c61cb309c6194d670`.
- Git identity matched the dispatch, the selected checkout was clean, and `git diff --exit-code 8612a749 e279a736 -- backend` confirmed the following report commit changed no backend bytes.
- Six changed files: `backend/src/hyperion/recommender/{channels.py,retrieval.py,version.py}`, `backend/tests/recommender/{test_channels.py,test_channels_sql.py}`, and the implementation report. All six were read. No product, index, HEAD, branch, dependency environment or test infrastructure was changed by this reviewer.

Read the selected `CLAUDE.md`, requesting-code-review skill/template, R2b brief, binding amendments A1-A9, coordinator seam decisions, central recommendation-intelligence plan shared interfaces/seed/quota/R2 requirements, and selected authoritative private-api fixture. Inspected the actual frozen recommender/profile/evidence contracts and accepted affinity, feature/hash, encoder, catalog read/conversion/ensure and facet helpers. New execution decisions and explicit review restrictions supersede historical CLAUDE live-library verification wording for this task.

## Strengths and specification checks

- Hard scope uses latest complete current-membership inputs with three ownership values. Every SQL query begins with scope/exclusion predicates before LIMIT, and orchestration rechecks each returned row. Discovery cannot relabel unknown ownership as unowned; default library cannot fall into purchases. Backlog is restricted to known current membership, independent of retained ownership history. Minimal owned identities remain useful without tags/vectors. Explicit completed/played_elsewhere/excluded/not_for_me states and active dismissals apply across channels; playing/paused/dropped survive without inactivity or half-HLTB exclusions.
- Current affinity is reprojected through the accepted source-feature seam. `not_for_me` removes its contribution from lifetime/recent vectors, anchors and positive citations; other statuses do not invent negative preference. Exact compatible citations are calculated per candidate from actual shared mode tags/facets, excluding unrelated observations. Missing compatibility evidence and empty output carry notes. Available time and energy remain not_assessed, social capability is honestly deferred to per-candidate R3 assessment, and retrieval introduces no confidence/session/difficulty claims.
- Vector admission uses runtime `verified_encoder_version()` plus the accepted pure current-input/hash/provenance check for both immutable source vectors and current candidate rows. Current rows use `catalog_feature_from_game`, historical hashes use `load_public_features`, and only merged canonical references use `ensure_public_features`. No duplicate canonicalization, historical stamping, model loading or provider/network call was introduced.
- Raw quotas match 100/40/40/40/20/60, with the specified familiar/adventurous variations, absent-channel transfers, no backlog invention, exploration ceiling120 and fair union ceiling300. Distinct source anchors and explicit interests receive bounded query shares. Identical vector specifications consolidate work and retain source citations; mixed vector/tag provenance survives duplicate merging. Feature/ownership contradictions across channels fail closed.
- SQL keeps all catalog fetches limited, deterministic and scoped; refill loops are bounded to four pages per specification, global inspected catalog rows1200 and retrieval queries140, with subsequent channel quotas reserved from row refill spend. No production path fetches the whole catalog into Python. Source-feature loading is separately restricted to profile source hashes; public immutable writes are separately capped by the canonical set (at most300). Query/row diagnostics describe catalog retrieval, not all feature-store I/O or database scan cost.
- GenerationKey supplies the sole normalized version serialization. Seeds include mode/scope/context and relevant account/profile/catalog/builder/policy/preferences/state/dismissal/day versions; ordinary IDs and clock instants cannot reroll, forced IDs do resample, and replay is stable. Diagnostics do not enter keys or scores. SQL orders have app-ID ties. The detailed result and nested mappings/coverage/evidence are immutable, the frozen tuple compatibility wrapper remains available, and evidence policy version comes from the small sole version leaf.
- Public-feature ensures are caller-transaction-owned and do not commit; retrieval writes no private user state/run/quota data. The existing legacy fetch body is unchanged and the new pipeline has no engine/route activation. Tests exercise source removal, missing/unknown membership, minimal backlog, quotas/transfers, seeding/replay, duplicate provenance, current-input verification, SQL facet parity, pre-LIMIT filtering, public feature deduplication and rollback.

## Evidence and limits

Reviewer-executed: exact Git branch/head/clean-state/log/range inspection; complete six-file source/test/report inspection plus dependencies above; `git diff --check BASE..FINAL` passed; backend code/report parity passed; symbol/source searches confirmed the sole policy version leaf, unchanged activation boundary and absence of commit/network/model-load calls in the new retrieval implementation. No runtime test, service provisioning, private corpus/live database, provider call or network operation was executed by this reviewer. No helpers/subagents were spawned. No concrete source concern justified duplicating the supplied focused runtime matrix.

Supplied implementer/coordinator evidence, reused rather than represented as independently rerun:

- Final exact code head `8612a749`: focused recommender/profile/feature/producer matrix **228 passed in 9.38s**; repository Ruff check and format passed223files; mypy passed117source files.
- Final two-commit range secret scan: **70.89KB, zero Gitleaks findings**. The task's own guarded disposable D0 project was removed.
- Final synthetic2000-row catalog: **39 retrieval SELECTs,301 inspected catalog rows,162 candidates**, three elapsed samples759.48/970.57/1031.66ms. These show bounded materialization/work on that fixture, not full-catalog SQL complexity, p95 or release acceptance.
- Earlier broad727-pass/one-known-anonymous-IP-rate-limit-failure run preceded final familiar-query consolidation. It is not a final aggregate suite pass and is not used as one here.

## Declined to judge / deferred boundaries

- R3 real ranking activation, per-candidate social assessment, explanation/persisted trace configuration and consuming detailed empty-result notes/quotas/coverage: subsequent owner task; existing tuple wrapper alone is insufficient for that integration.
- D3 real generator/final-FK success, immutable-public-only generation-session guard (including SQLAlchemy SELECT and immutable INSERT), public-cache commit timing and stale-account private-finalization fence: explicit later integration proofs; R2b only owns no-commit public ensures.
- Full-catalog scan/index/query batching changes and generation warm/cold p95: Q2/R6 representative measurement gates. No measured blocker in this scoped evidence justifies unplanned schema/index work. Memory/result bounds do not prove indexed database execution or p95.
- Private frozen-corpus replay, live-library product comparison, ranking quality/storage budgets, browser integration, eventual integrated-release secret scan and human outcome gates: downstream authorized work, excluded by this review's read-only/no-private-data scope. No release or public launch claim follows from this PASS.

## Assessment

Ready to integrate this bounded R2b result: **Yes**. The final source implements the agreed retrieval contracts, evidence boundaries and work limits without activating legacy routes. Preserve the listed downstream integration and acceptance gates in coordinator tracking.
