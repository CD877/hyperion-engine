# R2b canonical candidate retrieval — implementation report

## Selection and immutable handoff

- Selected checkout: `X:\Projects\Hyperion-worktrees\candidate-retrieval`.
- Branch: `codex/hyperion-candidate-retrieval`.
- Exact source base: `3a8e9f888c78a0871622d38c9541d36a8a9d5ffc` (fully reviewed D1b final source).
- Exact tested code head: `8612a74960b1b8f2464e9ff56fceecd538b5fdfc`.
- The coordinator explicitly selected this reviewed D1b source base while its identical content was mechanically integrating into private-release. This deliberately supersedes preparation base `77adc0e8`; the later integration/UI bookkeeping head was not implicitly substituted. The new branch/path were absent before creation. The original checkout/user files were untouched.
- This report is the only following documentation commit; its exact containing SHA is supplied in the final coordinator handoff. Integrate only the two R2b commits after the exact source base.

## Owned implementation and interfaces

Created `recommender/channels.py`, `recommender/version.py`, `tests/recommender/test_channels.py` and `test_channels_sql.py`; modified `recommender/retrieval.py`. No migrations/models, lockfiles, frontend, HTTP routes, engine activation or R1 inference code changed. The legacy fetch_candidates function body is preserved.

The frozen `retrieve_candidates(session, inputs, request) -> tuple[Candidate,...]` remains a wrapper. The approved `retrieve_candidates_detailed(..., *, policy_version=EVIDENCE_POLICY_VERSION) -> RetrievalResult` provides candidates, notes, effective_quotas, per-channel coverage, observed diagnostics, sampling_seed and context assessments. Maps are immutable and nested coverage dataclasses are frozen; there is no mutable diagnostics global. The pure/repository adapter is `retrieve_from_repository(..., expected_encoder_version, policy_version=...)`. R3 must consume the detailed result to retain empty-result notes and project quotas/coverage into its durable run configuration/trace. Diagnostic timing/counts never enter ranking keys or scores.

`recommender/version.py` is the single producer of `EVIDENCE_POLICY_VERSION="evidence-v1"`, matching the existing deployment allowlist. `generation_key(inputs,request,policy_version=...)` uses frozen GenerationKey; `sampling_seed(...)` domain-separates ordinary/forced using that normalized_key as its sole serialized version key. Ordinary request IDs and clock instants cannot reroll the seed. Forced IDs are in GenerationKey; replay preserves the seed. Modes are part of the explicit deterministic version/seed key. All modes share eligible catalog/policy; display limits never shrink raw quotas. R3/D3 should reuse these helpers/constant.

## Producer, evidence and transaction boundaries

Runtime identity comes directly from accepted `catalog.encoder.verified_encoder_version()`, which does not load a model or access a provider. None disables vectors. The ENCODER_VERSION constant alone is never accepted as eligibility. Current candidate rows use the sole accepted `catalog.store.catalog_feature_from_game`; immutable source hashes use `load_public_features`. Current affinity is reprojected from retained source features/current PreferencesOut/current states with `project_affinity`. Missing required source references fail closed. not_for_me removes positive support immediately; completion/exclusion alone does not erase positive history.

Every admitted vector passes the pure `is_embedding_verified` check on the actual feature/current canonical input and trusted identity. SQL provenance predicates are only the first filter; stale current name/tag content is rejected by the pure check. Tag and minimal backlog candidates remain useful without embeddings. feature_hash comes only from CatalogFeatureData; no conversion or canonical hashing was duplicated.

After validating/merging the bounded pool, retrieval calls producer `ensure_public_features` for only the canonical referenced features. These are immutable PUBLIC metadata writes in the caller's transaction. Retrieval never commits. The generator may commit only these shared public rows after successful validated generation before D3's private FK finalization. Failed generation rolls back; private runs/states/claims/quota remain D3-owned. SQL tests prove dedup/readback, no catalog mutation, no retrieval commit, and rollback after synthetic validation failure. No private candidate vectors are persisted by this task; downstream traces use shared feature_hash references.

## Policy, quotas and bounded work

Hard scope is checked in SQL before LIMIT and again in pure orchestration. Default library requires known current membership. Discovery requires known absence. None membership remains unknown and is allowed only for explicit either. Retained former OwnedGame history cannot establish current ownership. Explicit exclusions/completed/played_elsewhere/not_for_me and active dismissals apply to every channel; playing/paused/dropped remain eligible. Facet aversion remains a soft later-ranking input. No inactivity or half-HLTB exclusion was copied into canonical retrieval.

Balanced raw quotas are familiar100/recent40/compatible40/interest40/explore20/backlog60. Familiar discovery uses120/0 familiar/explore; adventurous80/40. Fixed missing-channel transfers go to lifetime-supported familiar, or explicit interest for missing compatible, otherwise catalog exploration. Backlog absence transfers nothing; exploration/fallback is capped120; canonical fair round-robin union is capped300. Duplicates retain every channel and source reference, including both vector and tag retrieval methods. Contradictory feature identity fails. Identical familiar query vectors share one bounded query and union supporting citations before quota division.

Fresh recent retrieval uses the current recent centroid within24h of a successful library sync. At24h–7d it has a stale note/lifetime fallback; beyond7d it is omitted. Compatible is only observed/catalog mode-tag or facet overlap, with exact supporting-app citations. Energy and available_minutes are not_assessed; social is deferred to candidate-level catalog capability assessment by R3, without an unsupported global fit claim.

Production never materializes the catalog in Python. Each catalog query has LIMIT, stable ties and bounded refill OFFSET. Four pages per anchor/facet, a global1200 inspected-catalog-row ceiling and140 retrieval-SELECT ceiling apply, with future-channel raw quotas reserved before spending refill budget. Exhaustion is explicit in notes/coverage. Each fetch is1–300 rows, offsets at most1200. Source-feature reads are restricted to profile source hashes. Diagnostics count catalog retrieval SELECTs; the source-feature read and producer per-feature INSERTs are separate, bounded work (one source read and at most300 immutable feature INSERT attempts).

Interest SQL predicates cover the existing21 facets including case-insensitive tags, compound rules and name-only matches, with authoritative extractor parity tests/postcheck. Backlog uses explicit facet-interest priority, retained least playtime and app_id, restricted to current membership. SQL exploration uses the stored seeded hash/review/app_id ordering and excludes the first familiar page, with limited_catalog_evidence on low-review rows.

Current schema has no current facet column/index, GIN tag index or vector ANN index. SQL may scan/sort O(catalog). The row/query bounds prove transfer/memory limits, not an indexed complexity or p95 target. No speculative schema/index/service was added.

## Verification and measured results

All Python execution used the original locked `X:\Projects\Hyperion\backend\.venv\Scripts\python.exe` read-only for dependencies. PYTHONPATH explicitly selected this checkout's backend/src plus the coordinator-approved pinned tzdata runtime at `X:\Projects\Hyperion-worktrees\durable-sync\.cache\d1b-runtime`. Actual cwd/module proof printed this checkout's backend and hyperion/__init__.py. No install, original environment edit, provider call, live/private catalog/library read or subagent was used.

SQL used only freshly generated own D0 project `hyperion-test-ad52db959ce9`, created through scripts/test-data-up.sh. Existing db_guard/db_fixtures validated run/project/sentinel, loopback port, Docker labels and database identity; setup/assertion failures were not skipped. Head migrations ran on that isolated target. scripts/test-data-down.sh later verified and removed only this generated project's containers/network/state file.

- Baseline: `python -m pytest tests/profile/test_embedding.py tests/data/test_feature_contracts.py -q` ->7passed.
- RED: initial channel tests failed because channels was absent; SQL tests failed because SQLCandidateRepository was absent. Self-review RED regressions exposed missing exact compatible citations, lost mixed vector/tag retrieval provenance, and three duplicate familiar vector queries. GREEN proofs cover all corrections.
- Final focused command at exact code head8612a749: `python -m pytest tests/recommender tests/profile tests/data/test_feature_contracts.py tests/data/test_producer_contracts.py -q -s --tb=short` -> **228passed,9.38s**. This ran after final query consolidation and all quota/resume tests; staged bytes were then committed unchanged to the named code head.
- Earlier exploratory broad command: `python -m pytest -q --tb=short` -> **727passed,1failed,1warning,199.58s**. Failure: existing `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`. This run began before the last familiar-query consolidation and added quota tests; it is **not** a final aggregate pass. The final228-test matrix supersedes its R2b owning coverage. The warning is existing Alembic path_separator deprecation. No failure was converted into a skip or fixed outside scope.
- Repository-wide `python -m ruff check` PASS; `python -m ruff format --check` PASS223files; `python -m mypy` PASS117source files; `git diff --check` PASS.

Representative synthetic SQL fixture:2000 catalog rows,8 observed sources, all21 declared facets, current recent vector and mixed ownership. Before query sharing, three runs each used60 retrieval SELECTs/416 inspected rows/143 candidates,1003.32/864.35/788.36ms. Final code: each run **39 SELECTs/301 rows/162 candidates**, **759.48/970.57/1031.66ms**, including source loading/affinity/feature ensure in total elapsed time. Separate tiny fixture used2 retrieval SELECTs/10 rows,22.45ms. Sharing identical vectors improves query work while preserving source evidence. Three samples are not p95 evidence; broader bounded query batching remains a possible later optimization within this stack if representative release workloads require it.

Verified Gitleaks8.30.1 executable SHA256: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Explicit redacted staged scan and exact code-range scan `3a8e9f8..8612a749` each passed with0findings,58.54KB; code range scanned1commit. The redundant Git hook warned that gitleaks was absent on PATH; the actual pinned scans were executed explicitly, not skipped. Detailed logs/findings remain ignored and contain no committed private captures. The report commit is separately staged/scanned, and final range scan results/exact report SHA accompany the handoff.

## Self-review and remaining gates

One author self-review pass checked all owned files against the brief/producer seams and led to the three focused corrections above, each RED→GREEN. No independent reviewer was spawned; coordinator fresh review remains required. No known R2b source blocker remains at this handoff.

R3 must activate the shared pipeline, reuse eligibility/version/seed helpers, assess per-candidate social capability, consume detailed notes/quotas/coverage, and persist resulting trace/config through D3. New channels are not active in legacy output. Q2/R6 must measure representative warm/cold generation p95 (including full catalog SQL scans and public-feature writes), storage growth and replay/quality; this task does not establish the≤5s p95 gate. Q3 must scan the eventual integrated release head; task-range scans do not replace that gate. Live-library comparison, final integration/browser checks and human outcome gates remain later authorized tasks. No public launch is claimed.
