# R3 CORE implementation report — unactivated canonical ranking

## Identity and scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/shared-ranking`.
- Branch: `codex/hyperion-shared-ranking`.
- Exact accepted base: `8231c99d0201b76719fad34dd50d22b532c6d5c1`.
- Exact code head: `283b891ea29afa2df7bf1ef9701ea968641d714b`.
- Report head is the documentation commit containing this report; its exact SHA is supplied in the handoff (a commit cannot include its own hash).
- This is the coordinator-approved independently reviewable R3 CORE prefix. Existing engine, decision service, routes/main, legacy scorers/preferences registry and Redis precharge are not activated or removed here. Full R3/D3/M1 is not claimed.

The isolated branch/path were absent before creation. The integration checkout was clean at the exact accepted base. Native managed creation could not select X from C, so the authorized scoped Git CLI fallback created this branch without resetting existing state. No helpers/subagents, provider calls, live database operations, original-environment installation, migration against live data, public push or private-data commit occurred.

Read the actual selected CLAUDE.md, approved design, complete central recommendation section/contracts, R3 brief, A1–A9 amendments and latest coordinator CORE/affinity/metadata/compact-citation rulings. The current approved contracts supersede contradictory historical heuristic instructions in CLAUDE.md. Its shared status updates remain coordinator-owned.

## Implemented behavior

`policy.py` implements direct exclusion/completed/played_elsewhere/not_for_me rules and versioned explicit facet factors. Playing/paused/dropped remain eligible. Neutral inactivity/playtime/HLTB observations and soft aversions are not hard exclusions. Aggregate factors are capped to [0.25,4], with exact individual factors/revision and any aggregate cap retained.

`pipeline.py` applies direct policy, active dismissals and authoritative current membership/scope before scores; ineligible traces have zero scores and no preference adjustments. It uses one supported nonnegative tuple policy: Similar = maximum supported anchor cosine then overlap; Playstyle = supported tag/facet overlap then cosine; Mood = fresh recent cosine, falling back to lifetime anchors, then overlap. The shared anchor/overlap calculations consume R2b's current corrected projection. Explicit declarations can supply positive facet support when observations are unavailable. No duration/difficulty/review-ratio/HLTB/session/inactivity/social heuristic or learned weight is introduced.

Distinct tuples map to `1/(tier+1)` for union-wide MMR with existing lambda .7; stable app IDs break ties. Missing/invalid/zero vectors confer no similarity penalty. No per-pool normalization or display-limit retrieval exists. Series/edition behavior is identity without validated relations. Both pilots remain false; attempts to enable them fail closed.

`run_adapter.py` exposes real `generate_ranked_run(session, steam_id, request, inputs)`, using actual R2b retrieval and the captured inputs unchanged. It performs no profile rebuild, preference read, private write or quota operation. It returns bounded canonical candidates/items, conservative typed facts and exact seed. Public item facts select compact relevant citations. Verdict is null pending R4. Duration/energy remain not_assessed. A solo conflict needs explicit supported verified multiplayer-only capability; ordinary multiplayer tags and absent capabilities remain not_assessed. Diversity does not erase conflicts.

The pure `project_items(run, *, limit)` and `project_choices(run, *, dismissed_app_ids)` helpers preserve issued evidence and candidate snapshots. This-run hiding changes choices only. Active temporary-dismissal membership comes from captured D inputs; natural expiry re-admits a candidate when that set/digest changes. D4 still owns expiry/timezone/idempotency persistence and actual served-view wiring.

## Sole-producer contract amendments

Recorded in contracts-index.md:

1. Existing internal `channels.RetrievalResult.affinity: profile.affinity.AffinityProjection` retains the exact projection R2b already computed. There is no second feature load/projector. Candidate query/channel policy is unchanged.
2. `rank_candidates(candidates: tuple[Candidate,...], inputs: RankingInputs, request: RunRequest, flags: PilotFlags, *, affinity: AffinityProjection | None = None) -> tuple[CandidateTrace,...]` preserves four positional arguments. Canonical generation always supplies detailed.affinity. Without it, the existing projector receives empty observed sources/blobs and unverified encoder: declaration-only fallback, never stale aggregate vectors/citations. The projector's real missing-reference error is unchanged.
3. Additive `GeneratedRun.retrieval_metadata: ImmutableMapping[str, object]` defaults empty and is deeply frozen. It privately retains bounded effective quotas, per-channel coverage and observed query/rejection/latency diagnostics, including empty results. D3 StoredContent.generated persists it automatically; old serialized payloads hydrate with an empty map. No public DTO or schema migration changed. Diagnostics affect neither seeds/scores nor evidence strength.
4. Candidate citations are bounded to at most four typed refs and nine observed source examples. Exact total contributing-source count is separate. Relevant immutable catalog/source-feature hashes, profile snapshot/version and captured state revision remain linked. Examples explicitly say `cited_examples_only=true` and `per_title_similarity_assessed=false`; vector support is aggregate support, not an assessed per-title cosine. Relevant declared facet/value/revision is exact. Full source tags/vectors stay with immutable upstream features/profile sources; repeated trace/item payloads do not duplicate them.

`recommender/version.py` remains the sole `EVIDENCE_POLICY_VERSION="evidence-v1"` producer. No duplicate DTO/version/input loader was added.

## Verification

All runtime commands used locked dependencies from `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`, selected-worktree cwd/PYTHONPATH and printed `hyperion.__file__` resolving to this checkout. SQL runs explicitly reused pinned `tzdata==2026.5` from `X:/Projects/Hyperion-worktrees/durable-sync/.cache/d1b-runtime` with PYTHONTZPATH empty. Original dependencies/lockfiles were not modified.

RED/GREEN evidence:

- Policy tests first failed on missing policy import, then 11 passed.
- Pipeline/projection tests first failed on missing pipeline import, then passed after implementation.
- Internal affinity handoff test first failed with missing RetrievalResult.affinity, then passed.
- Direct-ineligibility regression first showed nonzero excluded scores/adjustments, then passed with the early policy guard.
- Omitted-projection regression first retained an observed citation, then passed with the declaration-only path.
- Metadata regression first failed on absent private metadata, then passed; immutable nested map, empty output and old-payload compatibility are covered.
- Many-source regression first produced 123 refs per candidate; after compaction it verifies <=4 refs, <=9 observed examples, exact immutable hash integrity/counts, unchanged score components and <1MiB synthetic output for 121 sources/300 candidates.
- Fixture corrections during development: the first mode test accidentally tied both supported cosines; the fixture was changed to distinguish primary cosine from secondary overlap. The initial empty-result metadata assertion indexed a nonexistent item; corrected to iterate the empty item set. Neither correction changed production ranking rules.

Final relevant checks:

```text
python -m pytest tests/recommender/test_policy.py tests/recommender/test_pipeline_parity.py tests/recommender/test_channels.py -q -k 'not real_'
72 passed, 3 deselected (SQL cases run separately below).

python -m pytest tests/recommender tests/decision tests/profile tests/data/test_runs.py tests/data/test_run_quota.py -q
Earlier prefix: 422 passed.
Final expanded run: 428 passed, 2 failed from Windows WinError10055 socket exhaustion.

Serial rerun of both failed paths plus real rollback/fence siblings:
4 passed / 4.67s, no skips.

python -m ruff check
All checks passed.
python -m ruff format --check
234 files already formatted.
python -m mypy
Success: no issues found in124 source files.
git diff --check / git diff --cached --check
Clean, apart from Git informational CRLF-to-LF warnings.
```

The two infrastructure failures were `tests/recommender/test_pipeline_parity.py::test_real_retrieval_generator_public_commit_retained_feature_and_private_fk` and existing `tests/data/test_run_quota.py::test_old_unchanged_source_does_not_regenerate_current_day_run`. Both failed opening sockets with WinError10055; neither was skipped or converted into a pass. After concurrent target churn ended, the exact failed nodes plus rollback/fencing siblings passed on a fresh own D0 target. This report does not call the430-test invocation itself green.

Real R2b → generator → D3 tests prove new public-feature commit before private FK persistence, retained immutable readback after mutable catalog change, no public/private write after generation failure, captured A generation rejected after erase/recreate B, no stale run/impression/request/event/quota, and an old Redis session rejected despite deliberately failing its cleanup. Test-only trusted input injection preserves expected_auth_generation; it is not a second production loader. D0's existing helpers and db_guard/db_fixtures validate generated project/run/sentinel/loopback/database identity. All own projects were removed through the exact verified teardown helper; no broad prune or sibling/live cleanup occurred.

A single bounded self-review inspected actual source, sole-producer diffs and test assertions. It clarified aggregate-support wording, kept capability facts from inventing a feature association, and made corrected-source assertions check the real observed source category. Independent coordinator review is still required.

## Preserved-input audit and immediate sizing correction

Read-only dataset input: integration `backend/evaluation/local/2026-10-15`, manifest SHA256 `1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f`. All21 payload byte lengths/hashes were validated. The original capture was not rewritten. Only allowlisted current-model fields from captured catalog, owned rows, unlocks and achievement percentages were loaded into own generated D0 head-schema targets. Current R1 builder, R2b SQL retrieval/current affinity and R3 ranking ran; one result then used actual D3 service/persistence. The frozen explicit preference declaration was imported as editable revision1, with no trained values.

Historical embeddings were left without canonical-input/encoder verification; no old vector was stamped trusted. R1/R2/R3 correctly used tag/facet fallback. The frozen legacy owned-table set is an explicit membership fixture projection; the capture has no new complete-import ledger/freshness proof. Import freshness was unknown, so no recent-vector claim was manufactured. The comparison therefore cannot isolate ranking-policy quality from changed provenance/scope and cannot close verified-vector parity.

Private ignored output: `backend/evaluation/local/r3-core-2026-10-16-verified`, protected DACL verified for current user and SYSTEM using the existing exporter helper. It contains exact ranking inputs, six mode/scope top20s/generated runs, audit manifest, compact invariant verification and representative sizing. Source file hashes match the code-head worktree. Private runner design is retained at `.cache/r3/fixed-input-audit.py` / `.cache/r3/fixed-input-audit.sh` for R4/R6b: validate manifest/files, reuse ACL helper, explicit allowlist/datetime conversion and synthetic subject remap, migrate only guarded D0, build current observed profile, retain source public features, use real detailed retrieval/ranker, save private output, run one real D3 result, then exact-project teardown. It is task-local tooling, not a production loader/replay framework.

An initial private attempt stopped on the nested preference format before producing output; the exact `preferences.preferences.facet_weights` projection was corrected and the failed generated target removed. Subsequent full-reference output exposed the real4MiB blocker. The coordinator-directed compact representation fixed that blocker without changing rank, scores, exclusions, factors, original component values, selected items or seed. Exact invariants were checked across all six mode/scope outputs.

| Representative Playstyle output | Before compact citations | After compact citations |
|---|---:|---:|
| Library:102 candidates,12 items | 4,455,267 bytes | 289,850 bytes |
| Discovery:179 candidates,12 items | 7,210,669 bytes | 473,231 bytes |

These are compact canonical JSON bytes. The actual D3 library run, including observed retrieval metadata, encoded GeneratedRun as290,919 bytes. Its persisted content/trace/impression canonical JSON measured348,068 /270,225 /42,320 bytes, total660,613 bytes. Observed `pg_column_size` sums were89,994 /196,567 /19,625 bytes, total306,186 bytes. Shared public blobs, rows/indexes/events/claims and90-day incremental storage are outside that narrow measurement. A naive900-times JSON-column-size extrapolation is approximately262.8MiB before overhead, already above the250MiB budget; this is an early warning, not the required actual900-run test. Q2/R6b must measure and resolve the real budget before activation/release; no speculative D3 refactor or limit increase was made.

All three modes' private discovery top20s have zero overlap with old legacy top20s; canonical top20s coincide across modes under the explicitly unverified-vector fallback. Library output also changes scope relative to old discovery lists. Each current top20 had explicit interest support and no soft-averse factor among its members. These observations are not relevance/novelty/enjoyment superiority claims. Reasons remain conservative declaration/aggregate-support statements; no difficulty/session fit/bounce/completion/confidence/full-price claim appeared. R4's final reason/classification review remains open.

Private audit SHA256: `1e862a4906f8bfba53e1d046706ccc4aff8ed4757d3261f82e2eb5189ca63d05`.
Compact invariant verification SHA256: `667f707ba6da287fc369e62df3d5d202637d2e9dc4d61aeba8eae1748095a55c`.
Representative sizing SHA256: `8b486125e55548042c4fbeccff0c6b2aa59b8a7b823a4df8472f108bab9b5d76`.

Privacy inventory: task-created ignored directories `r3-core-2026-10-16` (empty failed attempt), `r3-core-2026-10-16-pass2` (pre-compaction), `r3-core-2026-10-16-final` (intermediate compact sizing) and `r3-core-2026-10-16-verified` are derived private study artifacts. Keep their deletion scope with the source capture: remove on account erasure or baseline expiry/90-day policy. None was staged, committed, mirrored to C or sent as a review payload. Reports contain aggregates/hashes, no raw library/Steam IDs or title lists.

## Secret scan and final gates

Verified Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` at the prepared task-local path. Actual staged protect scan returned0 findings. Actual committed-history detect scan at exact code head283b891 scanned137 commits/~3.60MB and returned0 findings. Both redacted JSON result hashes are `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`. The Git hook printed its missing-PATH-tool warning; the explicitly verified direct scans were performed and not skipped. No global PATH/install change was used. The documentation report commit receives a separate staged/final scan in the handoff.

Remaining serial gates:

- Independent scoped review and original-author fixes.
- R4 enriches the sole reason/classification path and audits the frozen top20 facts. This prefix's null verdict/conservative copy is not final classification acceptance.
- D3 real consistent input loader with captured `expected_auth_generation`, saved-run HTTP/legacy adapters and DB-success-only route quota; no dropping/replacing captured identity.
- Actual old engine/decision wrappers activate through that service; remove old duplicate scoring/state/HLTB/inactivity heuristics and hardcoded person registry only after D3/D2 seed wiring is reviewable. Current live surfaces still use old code until that explicit follow-on.
- D4 served this-run projection, timezone next-midnight expiry/digest and idempotent-event persistence integration. Pure membership/projection tests here do not certify that wiring.
- Final R3/R4/R6 preserved-corpus comparison with declared vector provenance and activated surfaces, actual900-run/storage and cold/warm p95 release measurements. This private fallback audit is usable preparation with explicit limitations, not full quality/release acceptance.
