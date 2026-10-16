# P1 HTTP latency investigation

Status: causal diagnosis established; fixed schema reuse passes affected tests. Discovery SQL optimization and final uninstrumented acceptance remain open. Readiness is false.

## Source, runtime and original evidence

Selected isolated checkout is `X:/Projects/Hyperion-worktrees/http-latency`, branch `codex/hyperion-http-latency`, exact accepted clean base `93c8bc2d29a98d53e585d2f65a60f637e0f50b64`. Created with native Git Bash `git -C /x/Projects/Hyperion-worktrees/private-release worktree add /x/Projects/Hyperion-worktrees/http-latency -b codex/hyperion-http-latency 93c8bc2d29a98d53e585d2f65a60f637e0f50b64`; existing paths were not reset. Sandbox Git Bash initially failed with `NtCreateDirectoryObject ... 0xC0000022`; scoped escalation succeeded.

The requested `finalr6b-report.md` filename does not exist. Actual `r6b-report.md` SHA256 is exactly `bf9329c96e597a1500634c5de176cbdb43eae5d3b373ff62b20ce96d58b83751`. Its measured producer is `1d1ff404a89be90160f83aafe03b3b97cfbddeb0`, not the later evaluator-only correction. Its real900 physical pass remains 234,938,368 private incremental bytes (224.0546875MiB); original real-TCP GET100 p95 546.6575ms and POST100 p95 8237.2310ms remain failures. Library50 p95 2246.5862ms versus discovery50 p95 8397.5526ms. The original target was torn down, and no900 SQL dump or output archive exists. The separate45 offline outputs are not a replacement fixture.

Exact Git comparison of measured source to selected base found every backend product source identical except `privacy/service.py`'s E1 export-acquisition retry/timeout changes. Those changes are confined to the export endpoint, which this benchmark does not invoke. The evaluation package is absent at this selected base; its retained capture-validator/transient projection helpers were explicitly loaded from the offline-evaluation checkout as diagnostic tooling only. `test-data-up.sh` adds the pre-Docker metadata diagnostic line; all D0 parser, connected identity, Compose labels, sentinel, loopback and teardown checks are unchanged. Each diagnostic `source.json` records every selected product file SHA256, actual imported `hyperion` origin, source head, interpreter and model identity. No product module is imported through the F1 venv editable installation.

Runtime is the read-only F1 interpreter `X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe`, Python3.12.13. Every run sets `PYTHONPATH=X:\Projects\Hyperion-worktrees\http-latency\backend\src;X:\Projects\Hyperion-worktrees\http-latency\backend`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONTZPATH=''`. Fixed model directory remains `C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q2-runtime-preflight/context/model`; verified identity must be nonnull. No dependency, model, embedding, policy, host TCP or shared-environment change occurred.

## Faithful bounded fixture and instrumentation

Tooling under the task's ignored `.cache/p1-latency/` derives from the actual R6b `measure.py` and `final-gate.sh` retained in C `.cache/r6b-stage/`. Original manifest and all original capture files are hash-validated at the protected source `X:/Projects/Hyperion-worktrees/private-release/backend/evaluation/local/2026-10-15`. Private captured fields are used solely for the authorized diagnostic reproduction, never printed or copied to C. Full19,219 public catalog rows, original profile-input shape and real membership reconciliation are preserved; the same pipeline admits ten minimal catalog identities, so current fixture universe is19,229. Historical embeddings remain unverified.

The diagnostic reduces90days/900runs to one actual synthetic import day, one real persisted R1 profile and two genuine ordinary canonical initial runs (library/discovery). It then issues six genuine ordinary POSTs and six following current GETs through real loopback TCP, Uvicorn, `create_app`, normal httpx transport, authenticated Redis sessions, CSRF and account-incarnation headers. Every POST201 has paid quota0. GETs build zero profiles. The last library/discovery pair adds cProfile; those timings are explicitly separate from the simpler stage-instrumented samples. No diagnostic sample is an acceptance percentile.

Wrappers preserve arguments/returns and wrap existing producer functions. Stage wall/CPU timings are **inclusive and overlapping**; do not sum nested stages. SQL events measure awaited database round trips without logging bound parameter values. Query plans retain operator shape, cardinality, buffers and timings while dropping filters/private values. cProfile retains function metadata only. Response byte count and buffered-body timing are recorded; client JSON assertions and1.05second pacing are outside the timed span.

## Causal stage evidence

Initial unchanged-source results, milliseconds:

| Request | HTTP wall | Process CPU | SQL wall sum | SQL statements | read_content wall sum |
| --- | ---: | ---: | ---: | ---: | ---: |
| POST library0 | 2214.74 | 1859.38 | 400.55 | 227 | 206.83 |
| POST discovery1 | 9027.03 | 2328.12 | 6842.56 | 301 | 470.56 |
| POST library2 | 2408.46 | 1937.50 | 416.54 | 227 | 335.18 |
| POST discovery3 | 9293.23 | 2218.75 | 7102.02 | 300 | 405.40 |
| GET library0 | 279.45 | 234.38 | 37.92 | 20 | 142.10 |
| GET discovery1 | 314.36 | 312.50 | 44.72 | 20 | 166.75 |
| GET library2 | 296.37 | 250.00 | 37.26 | 20 | 153.61 |
| GET discovery3 | 418.76 | 375.00 | 55.63 | 20 | 235.08 |

Discovery1 canonical retrieval took7660.54ms;44 SQL repository fetches took6923.42ms with515.62ms process CPU. Library0 had47fetches totaling648.00ms. Thus discovery's extra delay is catalog SQL evaluation, not a demonstrated socket/Windows cause. One repeated single-tag query shape accounts for27statements/3064.42ms. The largest actual query evaluates a full catalog scan and23correlated `jsonb_object_keys` subplans; the first Function Scan loops19,108times. All2993shared blocks were hits, with zero physical reads. Its observed execution plan took666.49ms; other captured tag plans took96.72–196.15ms.

Current GET calls `read_content` three times (two checked saved-content reads and one further envelope read), reconstructing and validating all candidate data. Library retains102candidate traces, discovery179; both show12items/~55KB response bodies. This is a much smaller history than the original900target, so the observed GETs do not qualify that retained-history shape. FastAPI response serialization was0.42–0.55ms; model identity checks7.56–10.05ms per GET. Neither dominates. Profiled discovery GET has36GeneratedItem TypeAdapter constructions consuming0.110s of0.703s wall; schema generation consumes0.100s. Full JSON/dataclass validation consumes more, but it remains unchanged.

## Controlled SQL experiments and rejected hypotheses

Exact same selected SQL/bound parameters ran on the same isolated fixture, retaining ordered raw app-ID hashes. For the largest query JIT-on727.85ms, JIT-off376.01ms and JIT-on-repeat770.29ms produced identical ordered IDs. EXPLAIN JIT compilation was346.54/357.95ms. The other four selected queries had no JIT and did not improve reliably. JIT is a partial cost (~0.35s), not the explanation for ~7s retrieval; no host/session tuning is proposed.

A corrected diagnostic-only alternative replaces correlated case-insensitive tag-key EXISTS with `lower(tags::text)::jsonb ?| ARRAY[bound_lower_keys]`. All five sampled raw ordered selections matched exactly. It improved the largest query800.68→313.31ms (original repeat928.48ms), but worsened four smaller queries226.57→295.04,221.63→262.82,131.60→170.28,137.27→166.34ms. This unindexed blanket rewrite is rejected as insufficient. It remains diagnostic tooling, absent from product code.

Coordinator subsequently authorized the following diagnostic-only experiment on a new D0 target: one public functional GIN index on that expression plus its exact predicate, followed by broad raw-query edge-case/parity and canonical-output proof. It would change shared catalog indexing/migration, so a production migration/query change still requires an explicit exception ruling. Request-local full-catalog caching would be a broader alternative and is not implemented. Smaller candidate caps, changed ordering/quota, inferred metadata, skipped guards and reduced catalog are not options.

## Approved fixed-schema delta and tests

Coordinator approved module-level `TypeAdapter(GeneratedItem)` and `TypeAdapter(RunContext)` in `recommendation_runs/repository.py`, following existing `_GENERATED`/`_TRACE`. Per-read/per-prepare schema construction is replaced; serializers, validators, provenance checks, ownership, canonical stored bytes and data lifetimes remain unchanged. This is compiled schema reuse, not a private-data cache.

New real-SQL regressions first failed with exactly2item schema constructions across two persisted reads and4item/context constructions during persistence. They compare complete stored-content JSON and check corrupted shown evidence is still rejected. After the narrow change:

```text
python -m pytest tests/data/test_run_schema_reuse.py tests/data/test_runs.py tests/data/test_run_trace_references.py tests/data/test_run_routes.py tests/recommender/test_pipeline_parity.py -q --tb=short
91 passed in 51.13s
```

This covers repository lifecycle, mixed old/new trace references, complete export, legacy/private routes and canonical pipeline parity. The full Q1 aggregate is independently owned and is not claimed here. Focused Ruff check and formatting pass (2files); strict mypy passes (1source file). Post-change HTTP component timing, fresh review and final acceptance are still pending.

## Exact runs, failures and cleanup

Every wrapper uses `C:/Program Files/Git/bin/bash.exe`, unchanged D0 up/down scripts, exact persisted run/env metadata and strict identity validation before SQL/migrations. It supplies a pool2/max_overflow0 only after connected identity proof. Own app is stopped/awaited, then engines disposed, then exact D0 teardown executes. No original production or permanent operator database was targeted.

| Probe | D0 run | Env pointer | Outcome |
| --- | --- | --- | --- |
| unchanged HTTP/stages | a327282897b6 | /tmp/hyperion-test-a327282897b6.JwyS3E.env | complete; normal app shutdown/teardown |
| erroneous duplicate HTTP | 3df7a25eae9e | /tmp/hyperion-test-3df7a25eae9e.JjSD03.env | retained duplicate diagnostic; normal shutdown/teardown |
| SQL v2 | 956c84ca26db | /tmp/hyperion-test-956c84ca26db.nlV71h.env | JIT experiment valid; alternate labels were unchanged SQL; teardown |
| schema RED | 79e4b02c8820 | /tmp/hyperion-test-79e4b02c8820.dT3tHz.env | expected2fail; teardown |
| SQL v3 and schema GREEN | 59e1cfbbb7c3 | /tmp/hyperion-test-59e1cfbbb7c3.o7SrFR.env | corrected expression parity;91passed; wrapper teardown |

The duplicate probe resulted from PowerShell newline-sensitive substring generation failing before replacement; a compile-checked Python builder now verifies the replacement. An attempted strict own-process identification refused stopping because the venv launcher and child both matched; no process was killed and the existing normal cleanup completed. SQLv2's regex did not match newline-separated SQL; v3 normalizes whitespace and asserts the candidate SQL actually changes. SQLv2 alternative labels are explicitly excluded as expression evidence. Raw receipts remain intact. A separate reporting-only PowerShell pipeline parse error produced no mutation.

Task receipts live under `.cache/p1-latency/`: `targets.tsv`, per-run `provision*.log`, `process*.log`, `teardown*.log`, `test-red.log`, `test-green.log`; `results-v1`, `results-sql-v1` (duplicate HTTP), `results-sql-v2`, `results-sql-v3` contain complete source/timing/profile/plan/control receipts. C tooling stage contains code and this sanitized report only, never protected captured data or outputs.

## Acceptance fixture decision still required

Option1: retain the original900 physical result at its exact source; qualify fresh uninstrumented100GET+100genuine ordinary POST on the full catalog with a new minimal authentic profile/run fixture, clearly limiting the new latency claim to that smaller history. This avoids a blind refill but cannot claim exact900-history equivalence. Query plans and unchanged history-query definitions can support the rationale; coordinator must accept the narrower scope explicitly.

Option2: after the proven optimization, reconstruct90actual daily profiles and900ordinary canonical service successes through the original fixture pipeline, then run unchanged HTTP gates. This is the only available faithful exact900-history reconstruction; there is no dump/archive to restore. Its cost is real generation time for900runs plus105HTTP generations. It should happen only after bounded before/after evidence demonstrates the optimization, with exact counters and no discarded failures.

Synthetic cloned finished profiles/runs and the separate45offline outputs cannot stand in for the missing900fixture. No final benchmark is started without the coordinator's fixture decision.
