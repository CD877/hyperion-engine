# R3 CORE review fix report — selected signal provenance

Author fixes both reproduced P2 findings from `r3-core-task-review.md`; independent same-reviewer closure remains pending. CORE remains unactivated and no full R3/D3/M1 acceptance is claimed.

- Checkout/branch: `X:/Projects/Hyperion-worktrees/shared-ranking`, `codex/hyperion-shared-ranking`.
- Exact fix base: `73db5f618fc2b228ed94db6c2a980f8a8b74f13e`.
- Exact fix code head: `27f26c6bef4b8debca4dfff346870dd2b6520589`.
- Original CORE code head: `283b891ea29afa2df7bf1ef9701ea968641d714b`.
- Report commit SHA is supplied in the handoff; it cannot be self-embedded.

## Findings addressed

The first failure copied all observational anchor IDs into vector-contributor citations. Those identities include vectorless/unverified observations that never entered a centroid. The second failure collected lifetime support unconditionally and rendered a reason from nonselected diagnostic lifetime cosine even when fresh Mood selected a recent cosine of zero.

The narrow producer extension is `profile.evidence.TasteAnchor.vector_app_ids: tuple[int, ...] = ()`. It is immutable and appended after the five existing constructor parameters. The sole `project_affinity` helper obtains each vector and its contributor IDs from the exact same filtered member list: verified encoder/input provenance, nonnull embedding and positive applicable lifetime/recent weight, after current not_for_me removal. Lifetime, each interest anchor and recent all carry their precise identities. Existing observational `app_ids` / `evidence_ids`, source values, centroid arithmetic and feature loading remain unchanged. There is no second projector or feature load.

Old payloads default to empty contributor metadata. Empty old metadata supplies no positive vector citation; it does not invent the identity of historical vector members. Canonical current projection recomputes the identities from immutable source features. Old five-argument callers and nested producer serialization remain compatible. No public DTO/schema migration, version constant, seed field or builder/ranking calculation changed. R4/D3 must use vector_app_ids for vector-specific provenance and continue treating app_ids/evidence_ids as observation membership.

The pipeline now chooses positive recent contributors when Mood actually selects available recent similarity, and positive lifetime/interest-anchor contributors only when lifetime is selected, including genuine recent-unavailable fallback. It combines these with positive contributors to the actual selected candidate tag/facet overlap component, then applies the existing compact example bound. A fresh recent cosine of zero never borrows lifetime contributors. Scalar vector_supporting_app_count / overlap_supporting_app_count retain the distinct totals; supporting_source_count is the actual union, with no unrelated observations inflating totals or displacing examples.

Public conservative reasons read effective support/basis from the compact citation. A Mood recent-zero/lifetime-positive/no-overlap candidate has no observed support citation and receives the limited-evidence reason. Genuine overlap can still explain a zero recent score; actual recent-unavailable fallback still explains lifetime aggregate support. Existing <=4 citation / <=9 observed-example bounds, immutable feature links and no-per-title-cosine qualification remain intact. This does not add R4 classification/enrichment or activate old surfaces.

## Verification and scope

Used receiving-review, debugging, test-first and verification workflows. The six reproduced R3 regressions first failed with the wrong contributor sets/Mood support. Two upstream tests first failed because vector_app_ids was absent. Final regressions cover verified/vectorless/encoder-mismatched/zero-weight/rejected members; lifetime/interest/recent exact membership; >9 unrelated observations; vector plus genuine overlap support; positive recent versus unused lifetime; recent-zero/no-overlap; recent-zero/genuine-overlap; unavailable recent fallback; immutable metadata; old payload default; and all existing source/candidate bounds.

Runtime was the shared locked `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`, with explicit selected source PYTHONPATH and pinned task-local `tzdata==2026.5` from `durable-sync/.cache/d1b-runtime`, PYTHONTZPATH empty. Import proof printed `X:/Projects/Hyperion-worktrees/shared-ranking/backend/src/hyperion/__init__.py`. No package installation or original environment change occurred. An initial invariance command lacking explicit PYTHONPATH failed before importing the canonical module; it was rerun with the selected path proof. An initial mypy result identified an object-valued metadata scalar comparison; explicit integer narrowing resolved it, and the final configured package check passes.

```text
RED: six new pipeline scenarios failed on reproduced citation/Mood findings.
RED: two new producer scenarios failed on absent vector_app_ids.

pytest tests/profile/test_affinity_contributors.py tests/profile/test_evidence.py
       tests/recommender/test_channels.py tests/recommender/test_policy.py
       tests/recommender/test_pipeline_parity.py -q -k 'not real_'
103 passed, 4 deselected (SQL cases included in the next command).

pytest tests/profile tests/recommender/test_channels.py
       tests/recommender/test_policy.py tests/recommender/test_pipeline_parity.py
       tests/data/test_profile_integration.py tests/data/test_private_api_fixture.py -q
191 passed /13.40s; no skips or failures.

ruff check: all checks passed.
ruff format --check:235 files already formatted.
mypy: no issues in124 source files.
git diff --check / staged diff check: clean; informational CRLF conversion notices only.
```

The bounded191-test command used one fresh own D0 target, `hyperion-test-7e84c8b905ff`, through the existing provisioning/db_guard/db_fixtures helpers. It includes real R1 builder/profile persistence/current rejection/encoder transition/public allowlist, R2 retrieval, R3 generator→D3 public-feature/readback/rollback/account-fence cases and unchanged public producer fixtures. Setup/assertion errors were not skipped. Exact verified teardown removed this target's Postgres/Redis containers, network and generated state file; sibling/live resources were untouched. No helper/subagent, provider call, production input loader, private corpus read or legacy activation occurred.

Before production edits, a task-local synthetic comparison captured mixed-vector and tag-only cases across all three modes. The after-fix projection is byte-identical for all six cases: candidate order, eligibility/exclusion, base/adjusted/selection scores, original component values, preference factors and sampling seed. Its payload SHA256 is `90dac4d9b2b94e75f48e575cf0886144461118a8389ba1b96f865aaab8e21de9`. The ignored synthetic evidence remains `.cache/r3/review-fix-before.json` and `.cache/r3/review-fix-invariants.json`. Permanent tests also verify that removing contributor metadata changes only evidence, and complete tag-only generated output is unchanged between current and old/default metadata.

The prior private preserved-input audit is not rerun: its embeddings were explicitly unverified and it supplied tag/facet fallback; these fixes change selected-vector provenance/Mood reasons while rank/score/seed expressions stay unchanged. Targeted tag-only compatibility/invariance and the191 relevant tests are the justified scope. Prior private source-hash/audit records remain historical evidence for their declared source, not a new factual-output certification of this fix. Final activated R3/R4/R6 corpus review and the actual900-run/p95/storage gates remain open, including the previously recorded A7 budget warning.

One scoped self-review inspected producer filtering, unchanged observation IDs, reason basis, compact bounds and the actual diff. No additional issue was found. Coordinator/same-reviewer closure is still required.

## Actual secret scan

Reverified Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Actual staged protect scan:0 findings, including the hook using a process-only tool PATH. Actual committed scan at27f26c6:139 commits/~3.63MB,0 findings. Redacted JSON reports remain ignored under `.cache/r3`; zero-finding report hash is `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`. The report commit receives its own staged/final scan, with exact report head supplied in the handoff. No raw library/Steam IDs or private payloads are committed or sent as review evidence.
