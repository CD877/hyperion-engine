# A7 early storage measurement — incomplete, infrastructure failure

Status: **no 900-run result and no measured post-fill storage increment**. The strict persistence run failed with Windows `WinError 10055` before its first 100-run checkpoint. Successful run count and post-insert physical bytes were not captured before exact teardown; they are unavailable, not zero. No A7 storage pass, measured lower-bound failure, performance acceptance, M1 or M2 completion is inferred. The coordinator requested the reserved slot back for R4 review; no third target or performance expansion was started.

## Selected source and boundaries

- Measurement checkout: `X:\Projects\Hyperion-worktrees\a7-measurement`, branch `codex/hyperion-a7-measurement`.
- Exact base and unchanged product head: `3df33a3fd11d6b458c4b2c95bf7d7971e8560fa3`. Created with verified `git worktree add` fallback because the native C-host worktree tool cannot select the explicitly requested X placement. No reset or product edit.
- Dependency executable only: `X:\Projects\Hyperion\backend\.venv\Scripts\python.exe`. Backend cwd and explicit PYTHONPATH selected the measurement checkout. Runtime assertion and emitted proof resolved `hyperion.__file__` to `X:\Projects\Hyperion-worktrees\a7-measurement\backend\src\hyperion\__init__.py`.
- The existing D1b runtime dependency directory remained on PYTHONPATH for dependencies only. No package installation, network/provider call, live database fallback, migration of the original source target, host tuning or helper agent.
- Original main remained `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Existing untracked files and sibling/live containers were not mutated.
- This head precedes final R4 reasons, D5 lifecycle and D3 activation. Even a completed measurement here would be pre-final evidence requiring the activated frozen-head gate later.

## Preserved corpus and guarded imports

Read the original integration capture in place at `backend/evaluation/local/2026-10-15`; did not copy or recapture it. Manifest SHA256 stayed `1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f`. All 21 payload lengths and SHA256 values were verified before import and again after cleanup; the directory still contained 22 artifacts. Git ignore checks passed for that capture and all task-local raw evidence. Source and derived output directories had protected access for the current Windows account and SYSTEM.

The inspected existing R3 audit supplied the fixed current-model field allowlist, datetime conversion, synthetic subject remap and private-output ACL helper. Only selected columns from the frozen catalog, owned games, unlocks and public achievement percentages were inserted. Historical vectors retained absent encoder/input provenance and were not stamped trusted. Current R1 built the observed profile and source contributions, current R2/R3 generated ten real representative fixtures, and referenced immutable public features were ensured before persistence.

Observed imports: **19,219 catalog rows, 121 owned rows, 2,833 unlock rows, 2,833 public achievement-percentage rows, one synthetic account and one profile snapshot**. Baseline public feature rows: 348. The trusted captured-input injection used the frozen owned set as explicit current membership and the frozen preference declaration as revision 1. It did not reconstruct a complete-import freshness ledger or persist a new membership/preferences/source-association ledger. Those relations were empty at baseline. This is a persistence-cost fixture at the accepted CORE seam, not proof of the later production input loader. Missing ledger/event overhead would make a successful final budget claim incomplete; it cannot conceal a measured failure.

Both attempts used generated strict D0 targets, existing `parse_test_database`, Compose-label/port validation, database-resident run/project/sentinel verification and explicit head migrations. SQL/setup/assertion failures remained errors; no skips or alternate database path. Existing `open_test_engine` uses NullPool and always disposes its engine. Inserts were serial, not a worker fan-out.

## Attempts and physical baseline

1. Generated project `hyperion-test-287fd7e871de`: stopped at the additional read-only source ACL probe. Windows PowerShell could not autoload `Microsoft.PowerShell.Security` for `Get-Acl`; direct scoped inspection showed the protected current-user/SYSTEM ACL was correct. Corrected only the ignored runner to use the exporter-style .NET `Directory.GetAccessControl` API. Exact teardown succeeded.
2. Generated project `hyperion-test-4e3653ac20b2`: import, ACL/module/manifest proofs and all ten real generated fixtures completed. Physical baseline saved **2026-10-16 00:04:47 UTC**. The serial `create_or_reuse_run` loop failed **00:05:32 UTC** with `OSError: [WinError 10055]`, an operation on a socket lacking buffer space or a full queue. No 100-run checkpoint was emitted. This observed failure does not prove the complete root cause. NullPool connection churn and concurrent disposable work are relevant context, not a demonstrated diagnosis. Exact teardown succeeded.

Every public table was inventoried using `pg_relation_size`, `pg_table_size`, `pg_indexes_size`, `pg_total_relation_size`, its TOAST relation size and exact row count. Baseline physical totals were **1,425,408 private bytes (1.359375 MiB)** and **44,326,912 separately excluded bytes (42.2734375 MiB)**. The latter comprises catalog games, immutable catalog features, public achievement percentages and Alembic metadata. Catalog-version bytes remained in the conservative private inventory but did not change. These are populated baseline allocations, **not per-user growth**.

| Baseline relation | Rows | Heap bytes | Table bytes including TOAST/FSM/VM | Main indexes bytes | TOAST total bytes | Total bytes |
|---|---:|---:|---:|---:|---:|---:|
| catalog_games (excluded) | 19,219 | 24,518,656 | 41,484,288 | 966,656 | 16,932,864 | 42,450,944 |
| catalog_features (excluded) | 348 | 278,528 | 1,310,720 | 114,688 | 1,007,616 | 1,425,408 |
| game_achievement_pcts (excluded) | 2,833 | 204,800 | 245,760 | 180,224 | 8,192 | 425,984 |
| owned_games | 121 | 16,384 | 40,960 | 32,768 | 0 | 73,728 |
| player_unlocks | 2,833 | 270,336 | 311,296 | 278,528 | 8,192 | 589,824 |
| profile_snapshots | 1 | 8,192 | 73,728 | 49,152 | 65,536 | 122,880 |
| recommendation_runs | 0 | 0 | 8,192 | 24,576 | 8,192 | 32,768 |
| recommendation_candidate_features | 0 | 0 | 8,192 | 24,576 | 8,192 | 32,768 |
| recommendation_impressions | 0 | 0 | 8,192 | 49,152 | 8,192 | 57,344 |
| recommendation_requests | 0 | 0 | 8,192 | 16,384 | 8,192 | 24,576 |
| generation_claims | 0 | 0 | 8,192 | 24,576 | 8,192 | 32,768 |

TOAST is a component of table/total bytes and must not be added to those totals again. The complete 31-table baseline inventory is protected locally. Final private increment, successful counts, per-surface encoded/pg-column totals, duplication readback checks and completed fixture sizes were not emitted. No representative JSON-column extrapolation is substituted for those missing measurements.

## Intended 900-run construction and limitations

The runner prepared six balanced variants (three modes × library/discovery) plus four familiar variants (similar/playstyle × library/discovery). Each day therefore has ten different normalized mode/scope/context keys. Across 90 days the server-supplied UTC date adds another distinct key dimension. Request UUIDs are fresh; **request UUID alone is not claimed to defeat non-forced caching**. Every request had `force_refresh=false`; the normal service account-generation checks, claim/finalize transaction, generated bounds, immutable feature FKs and saved-content validation remained active. No daily force-refresh limit was raised or bypassed, and this construction does not claim the free quota permits ten forced refreshes/day.

The ten fixtures were produced once by the real generator. Reusing the complete unchanged GeneratedRun per matching mode/scope/context intentionally isolates persistence rather than reranking 900 times. Candidate/item/replay evidence, immutable public hashes, original sampling seed and observed retrieval diagnostics remain the original fixture's evidence. Later server dates would be synthetic persistence dates, not independently regenerated or newly observed profile/source evidence. No evidence fields were dropped to save bytes. Full per-run saved readback validation and duplicate-payload accounting were planned, but the interrupted fill did not reach their final stage. No additional HTTP, cold/warm generator or p95 claims are made.

## Bounded D3 proposal for review, not implemented

Existing R3 evidence, separately attributed: its representative library run measured 660,613 canonical JSON bytes and 306,186 summed JSON-column bytes, including 270,225 trace JSON bytes and 196,567 trace column bytes. Thus trace rows account for about **40.9% of encoded JSON** and **64.2% of the measured JSON-column sum**. The prior 900× column extrapolation is about 262.8 MiB before physical overhead; it is an early warning from R3, not this task's physical result. No new duplication fraction was successfully measured here.

Current repository source serializes complete candidate traces inside `StoredContent.generated.candidate_snapshot`, then serializes the same typed traces into relational `RecommendationCandidateFeature.trace`. Relational rows also retain each candidate's immutable public-feature FK and position. This creates a concrete dedup seam without changing ranking or issued facts:

1. Keep the complete immutable GeneratedRun in run content as the canonical candidate/replay evidence. Preserve candidate relational run/app ownership, public-feature FK and position so referenced public blobs remain protected.
2. Version only the duplicated relational trace JSON as a small checked reference to that run's canonical candidate; validate run, app, position and feature hash, plus a canonical trace digest if required. Retain strict support for existing full-trace rows. No loosening of snapshot bounds or deletion of candidate evidence.
3. Use the sole repository producer/reader to check references and return complete evidence. Keep persisted issued item/reason snapshots immutable. Avoid a second loader or scorer. Existing ItemOut/group and impression duplication is an additional observed source seam, but is outside the first bounded fix.
4. Coordinate explicitly with D5's actual export stream so exported candidate evidence remains complete, old snapshots remain readable and public blobs remain emitted once. Test complete export/readback, FK retention, immutable reasons, cross-owner/account-generation refusal and corrupt-reference rejection on mixed old/new stored rows.
5. Rerun real physical 900-run sizing, complete export and final activated-head replay after this change. Removing trace duplication should reduce cost; the amount and budget outcome remain unmeasured. Do not describe the 64.2% JSON-column share as guaranteed physical savings.

For resumed measurement, a task-owned engine with a bounded pool of 2 and `max_overflow=0` after the unchanged strict D0 target/database validation is a narrow resource-control proposal. Dispose it deterministically and record a per-run aggregate count plus physical checkpoints early enough to survive a strict later failure. No shared fixture change, host tuning or relaxed guards is needed. This proposal was not run during the scheduling yield.

## Evidence, checks and cleanup

All private runner/raw files remain ignored and unstaged. No tooling or product commit was made. Protected local artifacts:

- `.cache/a7/measure.py`: SHA256 `e6772bec754e2b18e58e9318cda8d7d111d5a355c8183379d5bffba496ffd27d`.
- `.cache/a7/measure.sh`: SHA256 `44272f2034e57bfefd90872e028dde417f150e7fe77eb5424cc4d80076e86907`.
- `backend/evaluation/local/a7-measurement-2026-10-16-pass2/baseline.json`: SHA256 `04e1f70ca6779c9c9807c15e67e9ed6492828402dc8eba832ab2d3b08504d7e7`.
- Same protected directory `failure.txt`: SHA256 `26f05fc776cfb021e411a0e38aa6533fac5ddc4917261d0a06f3ec7fb3dcda30`; raw stack/SQL context is private and was not mirrored into this report.
- First failed attempt evidence remains under ignored `backend/evaluation/local/a7-measurement-2026-10-16`. Derived artifacts share the source capture's account-erasure/baseline-expiry/90-day deletion scope.

Fresh final verification rehashed all 21 original payloads and the manifest, confirmed 22 capture artifacts and Git ignores, confirmed selected source/head and original main, and enumerated exact-project containers/networks for both generated IDs. Both exact container/network enumerations returned empty. Both test-data-down helpers completed successfully and removed their generated state files. No broad Docker prune or sibling cleanup.

The report alone is mirrored to C staging and the selected X task checkout. No private runner, capture, title list, personal history, identifier or credential is committed or sent as a review payload. No final acceptance suite was claimed: this lane provides a reproducible failure boundary, protected baseline and concrete fix proposal; the 900-run physical budget remains open.
