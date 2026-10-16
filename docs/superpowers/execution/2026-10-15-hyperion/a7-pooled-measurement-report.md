# A7 pooled storage measurement — physical lower-bound budget failure

**600 distinct successful ordinary runs grew private physical storage by 314,081,280 bytes (299.53125 MiB), excluding shared catalog data.** This already exceeds the 250 MiB budget by 51,937,280 bytes (49.53125 MiB) before the 900-run fixture completes. The fill stopped at its first over-budget 100-run checkpoint. This is an actual measured lower-bound failure; no 900-run result or extrapolation is substituted for it.

The overall private runner exited nonzero after the fill because its final aggregate query mistakenly used `count(c.id)` on the candidate table whose key is `(run_id, app_id)`. That owned accounting error was identified while the target was alive. A corrected, strictly read-only accounting invocation against the same guarded target succeeded separately. The saved 600-run physical inventory and per-success count precede the erroneous query and remain valid. The runner invocation is **not** described as an overall pass.

## Source, isolation and target

- Fresh selected checkout: `X:\Projects\Hyperion-worktrees\a7-pooled-measurement`, branch `codex/hyperion-a7-pooled-measurement`, exact accepted base and unchanged product head `1569c2bc4666466909cb5e0daa347b3efd9411b8` (includes accepted R4 reasons and Q1 tooling).
- Verified Git worktree fallback created that exact fresh path/branch. The earlier `a7-measurement` checkout remains at `3df33a3fd11d6b458c4b2c95bf7d7971e8560fa3`, with its prior untracked report and ignored tooling preserved. No reset, branch move or reuse of old generated payloads.
- Shared locked Python supplied dependencies only: `X:\Projects\Hyperion\backend\.venv\Scripts\python.exe`. Backend cwd and explicit PYTHONPATH selected this task. The runtime assertion/emitted module proof was `X:\Projects\Hyperion-worktrees\a7-pooled-measurement\backend\src\hyperion\__init__.py`. Existing D1b runtime dependency path remained available; no dependency install or network/model/provider call.
- Own strict D0 project/run: `hyperion-test-3cada317952f` / `3cada317952f`. Unchanged `parse_test_database`, `open_test_engine` Compose-label/loopback/port checks, connected database-resident identity checks and explicit head migrations ran first.
- Only after that unchanged guard validated the target did the ignored runner create a task-owned `pool_size=2, max_overflow=0` engine from the **same parsed URL**. Its first connection independently repeated `check_database`. AsyncExitStack disposed that engine before closing the original guarded context. The read-only accounting engine used pool size 1/overflow 0 and its own unchanged D0/connected identity checks. No guards, shared helpers, product source or host settings changed.
- Every fill insertion was serial through real `create_or_reuse_run`; no worker fan-out. No socket error occurred in this run. This observation does not establish the complete cause of the earlier Windows 10055 failure.
- The main physical baseline was saved at **2026-10-16 00:32:20.981528 UTC**, its final count at **00:35:27.061206 UTC**, and final physical inventory at **00:35:27.143715 UTC**. The later accounting error was saved at **00:35:27.183510 UTC**. Exact generated-project teardown completed afterward.

## Preserved input and realistic construction

Read the frozen integration capture directly, with no recapture/copy/rewrite: `backend/evaluation/local/2026-10-15`. Manifest SHA256 remained `1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f`. All 21 payload byte lengths/hashes were verified before import and again after cleanup; all 22 artifacts remained present. Source and derived output directories had protected current-user/SYSTEM ACLs. Git ignore checks passed for capture and task-local raw evidence.

The inspected R3 import allowlist projected current-model fields/datetimes from the frozen catalog, owned rows, unlocks and public achievement percentages, with a synthetic subject remap. Imported 19,219 catalog rows, 121 owned rows, 2,833 unlock rows and 2,833 public achievement-percentage rows. Current R1 built one observed profile and its source contributions; current R2/R3/R4 generated **ten new complete fixtures at this head**. No prior R3 GeneratedRun was reused. Historical embeddings retained absent encoder/input provenance and therefore used the honest tag/facet fallback. The membership fixture was the frozen owned set; the explicit preference declaration became revision 1.

Each synthetic day used six balanced variants (similar/playstyle/mood × library/discovery) plus four familiar variants (similar/playstyle × library/discovery). This gives 50% library/50% discovery, 40% similar/40% playstyle/20% mood, and 60% balanced/40% familiar contexts. Ten different normalized mode/scope/context keys per UTC date and 60 distinct dates produced 600 distinct successful runs. Fresh request UUIDs ensure independent request receipts; UUID alone is not claimed to defeat ordinary caching. Every request used `force_refresh=false`; no quota setting or success validation was bypassed. This does not assert permission for ten forced refreshes/day.

The real generator ran once per variant, then each matching variant retained its **complete unchanged GeneratedRun** to isolate storage cost: all bounded candidate/item/replay evidence, immutable feature hashes, original seed and observed diagnostics remained present. Future server dates were synthetic persistence dates, not newly observed profile/import evidence. The normal service generation fence, lease/finalize transaction, generated-content bounds, FK validation and saved-content validation applied to every insertion; each returned `created=True`. Atomic protected progress was written after each success.

The fixture intentionally retains one profile snapshot and omits daily profile/source/membership/preference-ledger growth and reaction/event history. The trusted injected input seam is not acceptance of the future production input loader. Current membership/preferences/source-association relations were empty; the profile payload/source projections carried the representative evidence as in the accepted private audit. This omission prevents a below-budget full 90-day acceptance claim, but does not invalidate an already-over-budget retained-run lower bound. All 600 synthetic runs fit within the same 90-day retention window.

## Actual physical growth

Inventoried all 31 public-schema tables using exact row counts, `pg_relation_size`, `pg_table_size`, `pg_indexes_size`, `pg_total_relation_size` and each table's TOAST total. The excluded set was `catalog_games`, `catalog_features`, `game_achievement_pcts`, `catalog_versions` and `alembic_version`. Shared/excluded physical bytes remained **44,351,488** throughout; shared public feature blobs were not counted as private growth.

Private physical total: **1,400,832 bytes baseline → 315,482,112 bytes final**, increment **314,081,280 bytes**. Only the five relations below grew. Every other private relation stayed at its baseline size/count.

| Successful runs | Private increment bytes | MiB |
|---:|---:|---:|
| 100 | 52,723,712 | 50.28125 |
| 200 | 105,168,896 | 100.296875 |
| 300 | 157,368,320 | 150.078125 |
| 400 | 209,756,160 | 200.0390625 |
| 500 | 262,045,696 | 249.90625 |
| 600 | 314,081,280 | 299.53125 |

| Growing private relation | Final rows | Heap increment | Table increment including TOAST/FSM/VM | Main indexes increment | TOAST total increment | Total increment |
|---|---:|---:|---:|---:|---:|---:|
| recommendation_candidate_features | 84,660 | 102,268,928 | 206,962,688 | 10,911,744 | 104,636,416 | 217,874,432 |
| recommendation_runs | 600 | 491,520 | 77,086,720 | 122,880 | 76,570,624 | 77,209,600 |
| recommendation_impressions | 7,200 | 14,417,920 | 15,360,000 | 3,039,232 | 909,312 | 18,399,232 |
| generation_claims | 600 | 131,072 | 163,840 | 212,992 | 0 | 376,832 |
| recommendation_requests | 600 | 106,496 | 131,072 | 90,112 | 0 | 221,184 |

TOAST is included in table/total bytes; it must not be added again. Candidate relations account for **69.37% of actual private physical growth** (207.78125 MiB); saved runs use 73.6328125 MiB and impressions 17.546875 MiB. No manual vacuum, deletion or shared catalog growth was used to alter the outcome. Allocation and normal service update overhead are part of this measured workflow.

At 600 runs each of the ten variants occurs 60 times. Similar and playstyle each have 240 runs (120 per surface); mood has 120 (60 per surface). Library candidates are 102 balanced/107 familiar; discovery candidates are 179 balanced/177 familiar. Their 1,411 candidates per ten-run day give the exact final 84,660 rows. Every run retains 12 items, giving 7,200 impressions.

## Detailed encoded/column sizing and exact duplication

The corrected accounting ran in one explicit `REPEATABLE READ, READ ONLY` transaction against the same validated target. Its consistent snapshot contained **361 runs, 50,898 candidate rows and 4,332 impressions**; it completed at **00:34:17.029695 UTC** while the serial fill continued. These column aggregates are for that 361-run snapshot, **not** claimed to be final 600-run column sums:

| Relation JSON column | Summed pg_column_size | Summed octet_length(column::text) |
|---|---:|---:|
| recommendation_runs.content | 44,121,063 | 176,796,211 |
| recommendation_candidate_features.trace | 99,295,062 | 141,678,988 |
| recommendation_impressions.content | 8,027,578 | 19,329,986 |

The PostgreSQL text encoding includes its own formatting; it differs from compact canonical JSON. Ten representative runs, one per actual variant, were hydrated through real `read_content`. For **all 1,411 candidate rows**, the relational `trace` JSON equaled the corresponding full `content.generated.candidate_snapshot` value exactly. For all 120 impressions, `content.generated` equaled the corresponding generated item. No evidence was truncated or rewritten to obtain equality.

| Variant | Candidates/items | Canonical run content | Canonical traces | Canonical impressions | pg-column content / traces / impressions |
|---|---:|---:|---:|---:|---:|
| similar/library/balanced | 102/12 | 364,592 | 273,654 | 50,330 | 92,948 / 199,518 / 22,138 |
| similar/discovery/balanced | 179/12 | 548,267 | 456,982 | 50,419 | 151,247 / 347,592 / 22,253 |
| playstyle/library/balanced | 102/12 | 367,848 | 276,731 | 50,510 | 94,004 / 200,075 / 22,236 |
| playstyle/discovery/balanced | 179/12 | 554,663 | 463,199 | 50,597 | 151,349 / 348,441 / 22,358 |
| mood/library/balanced | 102/12 | 364,586 | 273,654 | 50,330 | 92,933 / 199,518 / 22,138 |
| mood/discovery/balanced | 179/12 | 549,199 | 457,856 | 50,458 | 148,299 / 348,057 / 22,277 |
| similar/library/familiar | 107/12 | 376,446 | 285,552 | 50,330 | 96,462 / 208,685 / 22,138 |
| similar/discovery/familiar | 177/12 | 546,443 | 455,161 | 50,419 | 148,261 / 345,521 / 22,248 |
| playstyle/library/familiar | 107/12 | 379,864 | 288,785 | 50,510 | 97,512 / 209,225 / 22,234 |
| playstyle/discovery/familiar | 177/12 | 552,030 | 460,567 | 50,597 | 149,972 / 346,022 / 22,354 |

Across these ten samples, canonical JSON totals are 4,603,938 content + 3,692,141 traces + 504,500 impressions = **8,800,579 bytes**. The separate trace copies are **41.95%** of that encoded total. Summed JSON-column bytes are 1,222,987 + 2,752,654 + 222,374 = **4,198,015 bytes**; separate trace columns are **65.57%** of this sample payload sum. The verified repeated generated-item subset adds 222,538 canonical bytes inside impressions. These payload fractions are not guaranteed physical savings: row packing, compression and TOAST differ. The separate actual physical relation share above is the relevant observed allocation.

## Bounded D3/D5 handoff — no persistence change here

The measured failure justifies reviewing a small existing-repository dedup seam. Keep the complete immutable GeneratedRun once in run content. Retain every relational candidate's owner/run/app key, public-feature FK and position, preserving shared-feature retention and relational provenance. Replace only the duplicated relational trace JSON with a versioned checked reference into that canonical run snapshot, validating app, position and immutable feature hash; add a canonical trace digest if needed. Keep strict old full-trace read compatibility. No ranking/reason/bound change, new loader or second store is proposed.

D3 must own producer/readback/reference validation. D5 must explicitly consume the resulting checked evidence in complete owner export, keep old/new snapshots readable, preserve issued reasons/items and include referenced public features once. Verify mixed old/new export/replay, account/ownership fences, corrupt/mismatched references, FK retention, rollback and immutable reasons. Use actual new physical sizing to assess savings; do not promise that the 65.57% JSON-column fraction translates directly to allocation reduction. Existing impression/presentation duplication is secondary and need not expand the first fix.

After any fix, rerun the necessary storage/export checks on the final activated frozen head. This head precedes D5 integration and D3 HTTP/input-loader activation; no current-GET latency, generator p95, provider performance, full 90-day pass, M1/M2 or final private-release acceptance is claimed. No performance phase was added to this task.

## Commands, evidence and cleanup

Execution from the selected X checkout used Git Bash:

```powershell
& 'C:\Program Files\Git\bin\bash.exe' .cache/a7/measure.sh
& 'C:\Program Files\Git\bin\bash.exe' .cache/a7/sample.sh
```

The first wrapper provisioned via unchanged `scripts/test-data-up.sh`, sourced only its generated private environment and registered exact `scripts/test-data-down.sh` cleanup. The second located only this exact generated run's environment and added no target, fixture or write transaction. Target/credentials were never printed or put in command-line literals. Initial task-local adapter preparation had a syntax error before any target was created; saving the adapter as a private file corrected that invocation. The later post-fill candidate-count typo remained a strict visible failure; no query/SQL error was skipped or reclassified as success.

Ignored protected evidence lives at `backend/evaluation/local/a7-pooled-measurement-2026-10-16`. Important SHA256 values:

- baseline.json: `bdf4a2cecfb35678625297712a474370da1c3246043706863aea0037eb08dee5`.
- physical-600.json and physical-final.json (identical): `4072c6fb6e499f3a1dd477de254ece6cded34e2eb5fe7c5f7f8768d04426faba`.
- progress-count.json (600): `284771b46a9b76c9a64322dfb455b5c954c711f15b76b0644fbb4ef7690811ab`.
- progress.json (all six physical checkpoints): `e941ca59b7d2ac2380073d3c7ae3b3c37e5c3f5bafded69fe94dcd6133db4be5`.
- sample-accounting.json: `7fd03ce8408b3a2357e1b8e474f46517564c1cc353ceff61691d89edb3f2180b`.
- Ignored measure.py: `145afbff48c7b3315f7d6d64159948f6218359995dfafd8ad14c03789601973f`; sample.py: `88f5244b0d41d3a20a75c41113b973ec739faa9f4181044b25467c456a6943f3`.

Private failure stack/SQL context and ranking-input payload were retained only under that protected directory. They were not mirrored to C or supplied as review data. Derived data uses the capture's account-erasure/baseline-expiry/90-day deletion scope.

Fresh checks confirmed complete source hashes/22 artifacts, protected source/output ACLs, ignore rules, exact selected head, original main still `94e5559f1c0a45e275d0f92435c24511aa4da71a`, and preserved earlier A7 checkout/report. Exact target cleanup completed successfully; fresh container/network enumeration for `hyperion-test-3cada317952f` returned empty. No sibling/live container cleanup, broad prune, host tuning, baseline recapture, production edit, helper agent or private/raw Git commit occurred. Only this shareable report is mirrored to C and the selected source checkout; no tooling commit was made.
