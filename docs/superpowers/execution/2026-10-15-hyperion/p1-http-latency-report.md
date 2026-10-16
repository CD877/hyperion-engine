# P1 HTTP latency investigation

Status: P1 implementation and scoped code review passed; final uninstrumented HTTP gate passed on the genuine 900-run/90-day fixture at frozen source9063018. GET100 p95=401.2685ms (limit500); POST100 p95=3569.2181ms (limit5000). Owned target is cleaned; protected snapshot and all failed observations remain. Final evidence-only review is pending. Overall private-release readiness is not claimed.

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

## Historical acceptance options before coordinator decision

Option1: retain the original900 physical result at its exact source; qualify fresh uninstrumented100GET+100genuine ordinary POST on the full catalog with a new minimal authentic profile/run fixture, clearly limiting the new latency claim to that smaller history. This avoids a blind refill but cannot claim exact900-history equivalence. Query plans and unchanged history-query definitions can support the rationale; coordinator must accept the narrower scope explicitly.

Option2: after the proven optimization, reconstruct90actual daily profiles and900ordinary canonical service successes through the original fixture pipeline, then run unchanged HTTP gates. This is the only available faithful exact900-history reconstruction; there is no dump/archive to restore. Its cost is real generation time for900runs plus105HTTP generations. It should happen only after bounded before/after evidence demonstrates the optimization, with exact counters and no discarded failures.

Synthetic cloned finished profiles/runs and the separate45offline outputs cannot stand in for the missing900fixture. No final benchmark is started without the coordinator's fixture decision.

## Frozen adapter checkpoint and further diagnostic controls

Approved adapter code/tests/report are committed as clean `87ad2e30f064e64baf7588a50e3b0debc1e8b706`. Pinned Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` was reverified. Staged, normal hook and exact `93c8bc2..87ad2e3` committed scans each reported zero leaks (15.44KB); the explicit committed scan covered one commit. No scanner baseline, allowlist or dependency change.

The coordinator authorized diagnostic-only index/function alternatives, one candidate index per new exact D0 fixture. No product query or migration is yet changed. First text-cast GIN target `adfe00d57612`, env `/tmp/hyperion-test-adfe00d57612.FHlCY8.env`, measured2,310,144shared index bytes; no index used in selected complex templates. The original empty-tags `EXISTS(...IN(NULL) AND1!=1)` remained an OR subplan and prevented bitmap planning. On target `d23749a78844`, env `/tmp/hyperion-test-d23749a78844.o0EJVm.env`, folding only that always-false branch enabled bitmap use and changed selective query224.90ms to6.16ms,205.52ms to12.70ms. But a broad tag worsened61.35ms to184.79ms. All30raw ordered pagination cases matched. Text-cast candidate remains rejected because SQLNULL and malformed JSONnull/array behavior differ from the original.

The next diagnostic used an immutable SQL normalizer built from the original `jsonb_object_keys` and `lower(key)` operations, coalescing a JSON key array. Target `37dd79fc6b01`, env `/tmp/hyperion-test-37dd79fc6b01.e2Qn0k.env`, retained exact SQLNULL/empty and malformed non-object error behavior; JSON GIN index size1,024,000shared bytes. Selective query217.55ms became8.29ms;207.53ms became18.85ms; complex735.58ms became456.88ms. A broad tag matching19,096rows worsened104.91ms to374.91ms despite Bitmap Index Scan, exposing expensive JSONB heap rechecks. This is not an overall speedup claim. A coordinator-authorized TEXT[]/array_ops alternative is being tested against full canonical outputs and cumulative generation calls.

**Invalid prior Unicode coverage:** an ANSI PowerShell read/write roundtrip corrupted non-ASCII fixture literals into mojibake. Those earlier tests do not prove the intended Unicode cases, despite their true equality flags. Corrected fixtures use ASCII Python `\u` escapes and distinct individual cases. All original receipts remain. A first array-probe builder had a truncated Unicode escape syntax error; missing-script target `56519d7d345e`, env `/tmp/hyperion-test-56519d7d345e.qd0VgZ.env`, exited before Python fixture work and was strictly torn down. The runner's staging now fails on missing files before launching. Current corrected array diagnostic is `9e601782be7e`, env `/tmp/hyperion-test-9e601782be7e.DfCKKK.env`, with receipts `provision-array-v2.log`, `process-array-v2.log` and `results-array-v1`. It has no HTTP app. All prior listed index/function targets completed exact teardown.

### Coherent array normalizer result

The `9e601782be7e` array probe failed because PostgreSQL does not implicitly provide `text[] && character varying[]`. That ProgrammingError and all partial receipts remain; its exact target was torn down. The corrected probe explicitly casts the bound key array to TEXT[]. At the clean boundary, coordinator-authorized accepted evaluator head `e8b0eb12b3f36f1d25f540efbe62706601adf9b1` was merged, preserving the adapter checkpoint, producing clean `fc9a7f87b2ac8118e782d9cf9e3acc94a13f5502`. That refresh adds evaluator code/tests/docs, not endpoint/retrieval/profile/auth producer changes. Diagnostic helpers now select this checkout's accepted evaluator module path explicitly.

Successful final diagnostic target: `8fcf8fb4406f`, env `/tmp/hyperion-test-8fcf8fb4406f.53Vxl2.env`, receipts `results-array-v2`, `provision-array-v3.log`, `process-array-v3.log`, `teardown-array-v3.log`. Normal process exit0 and strict target teardown completed; no HTTP app ran in this SQL/canonical comparison.

The disposable-only function returns `COALESCE(array_agg(lower(k)), '{}'::text[]) FROM jsonb_object_keys(value) AS k`, declared immutable/parallel-safe; GIN uses its returned TEXT[] with overlap `&&`. The matching empty-name branch is constant FALSE. Regex facet logic, ownership, exclusions, order, limit, offset, provenance, scoring and channel orchestration remain unchanged. Index build387.89ms; shared index size1,032,192bytes (0.984375MiB). No private storage or saved-content format changes.

All30raw ordered-ID/pagination comparisons passed (six actual query templates, five limit/offset combinations each). All17corrected semantic cases passed: mixed-case keys; individual accented/Greek/dotted-I/sharp-S Unicode cases; escaped keys; empty object; null-valued keys; values-only/nested-values rejection; SQLNULL; JSONnull and array errors; and the exact original empty-IN false/error boundary on SQLNULL, JSONnull, arrays and objects. Prior mojibake results are not used for this claim.

Selective actual SQL queries improved206.46→2.78ms and241.06→3.59ms with Bitmap Index Scan; the most complex query improved724.84→335.40ms. The broad common-tag query still worsened99.77→138.26ms (original-repeat65.70ms), so that limitation is retained. The **cumulative actual generator experiment**, including every fetch at its real frequency, demonstrates the net effect:

| Scope | Original retrieval ms | Indexed retrieval ms | Original fetch sum ms | Indexed fetch sum ms | Fetch count unchanged |
| --- | ---: | ---: | ---: | ---: | ---: |
| Library | 1418.44 | 1198.42 | 761.08 | 547.11 | 47 |
| Discovery | 7543.91 | 2383.83 | 6852.45 | 1646.99 | 44 |

Complete indexed canonical generator wall time was1283.87ms library and2513.23ms discovery. These are instrumented component timings, not HTTP acceptance. Original and indexed complete `GeneratedRun` values match byte-for-byte after removing **only** `retrieval_metadata.diagnostics.elapsed_ms` and each coverage elapsed_ms. Scores, ordering, reasons, seed, candidate facts/provenance and all non-time diagnostics remain equal. Library retains102candidates/12items, discovery178candidates/12items in this day-specific fixture. Normalized canonical hashes: library `f8d4560607fe57fa722ef391c8e6080d1eaf0a0d9a3c8ab827ceb838a77b7b29`; discovery `d7cb5be74045efd9c66aee3f7ac5da67680106b4dc1f54f7a232d2337c7c2f42`.

Proposed smallest production exception is one Alembic migration owning the SQL normalizer and functional public GIN index, plus `_tag_filter` using that expression and exact empty-name FALSE. No runtime DDL, new cache/framework, table/column, private-format, dependency or policy change is proposed. Production query/migration remain untouched pending the coordinator's exception ruling; final full HTTP acceptance and fixture decision remain open.

## Approved production implementation and regression proof

The coordinator granted the one explicit migration exception after the complete array normalizer experiment: P1 owns Alembic0013. Implementation adds `public.hyperion_catalog_tag_keys(jsonb)` returning coalesced TEXT[] using the same `jsonb_object_keys` and `lower` operations, marked IMMUTABLE/PARALLEL SAFE and deliberately non-STRICT. One shared-public GIN array_ops expression index is represented in both the migration and CatalogGame index metadata. `_tag_filter` uses overlap with an explicitly TEXT[]-cast bound array and exact empty-names FALSE. No runtime DDL, private format, schema table/column, dependency, regex, provenance, cap, rank, policy or authentication change.

The normalizer preserves original malformed-query errors (SQLSTATE22023), rather than interpreting arbitrary JSON. An expression index necessarily evaluates on existing rows during creation and on future writes: malformed non-object catalog tags therefore fail migration/index maintenance instead of being silently accepted until a later tag read. Full authorized catalog ingestion succeeds. No error suppression or data repair is included.

RED: target585341a4d6b6, env `/tmp/hyperion-test-585341a4d6b6.WngCc2.env`, `test-index-red-v2.log`: the real selective tag read returns exact expected IDs/pages but has correlated SubPlan/catalog primary-key scanning and no tag index, so the index-use assertion fails. The prior target8ed1f38a5dfe (`/tmp/hyperion-test-8ed1f38a5dfe.dvpCZg.env`) failed earlier because SQLAlchemy interpreted a JSON-literal colon as a bind parameter; corrected fixture whitespace, retained original log. Both strictly cleaned.

First affected run c47823a2d9b1 (`/tmp/hyperion-test-c47823a2d9b1.EW93kE.env`) was182passed/5failed in80.15s. Four new malformed-error tests caught expected SQL errors inside a nested transaction then attempted RELEASE on an aborted savepoint; moving the exception assertion outside the nested context enables rollback first. The migration test received PostgreSQL internal `char` flags as bytes; explicit `::text` casts fix decoding without weakening IMMUTABLE/PARALLEL SAFE/non-STRICT assertions. All failures are retained in `test-index-green.log`.

GREEN: f8cc8398a006 (`/tmp/hyperion-test-f8cc8398a006.H0cbqC.env`),187passed in81.60s. Exact invocation from backend with selected PYTHONPATH/F1 Python:

`python -m pytest tests/recommender/test_tag_index.py tests/data/test_schema_contract.py tests/data/test_migrations.py tests/recommender/test_channels_sql.py tests/evaluation/test_repository_sql.py tests/recommender/test_pipeline_parity.py tests/data/test_run_schema_reuse.py tests/data/test_runs.py tests/data/test_run_trace_references.py tests/data/test_run_routes.py -q --tb=short`

This includes real0012→0013 upgrade, downgrade0012 and reupgrade0013 with unchanged catalog row; actual SQL function flags; ORM/migrated index DDL parity and array_ops; structural index use without timing assertion; exact literal IDs/pagination; mixed case/Unicode/key-only/NULL/malformed behavior; existing full canonical/repository and run-route compatibility. Both affected targets completed exact teardown. Scoped Ruff check/format passes. Mypy passes query/model files after an explicit type-only cast for SQLAlchemy's untyped comparator result. No suppression added.

## After-change bounded HTTP diagnostic (not acceptance)

Target91fa6e95d59e, env `/tmp/hyperion-test-91fa6e95d59e.0YnV0p.env`, normal exit0, app awaited/pools disposed/exact D0 teardown complete. Launcher/app PIDs27652/63168 were recorded in `production-processes.json`; both belong only to this runner. `results-production-v1/source.json` records actual per-file hashes, selected origin and fixed model. This probe uses the same initial one-profile/two-run diagnostic and6POST/6GET stage wrappers, and alternates library/discovery current payloads. The original900 GET body size/scope was not established from its retained receipt, so no larger-payload comparison is claimed; this probe is not a substitute for that acceptance fixture.

| Non-profiled request | HTTP ms | SQL ms | SQL count | read_content inclusive ms | response bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| POST library0 | 1844.89 | 368.18 | 227 | 109.49 | 54597 |
| GET library0 | 186.36 | 31.01 | 20 | 72.35 | 54597 |
| POST discovery1 | 3508.25 | 1822.59 | 301 | 297.31 | 54917 |
| GET discovery1 | 418.33 | 39.46 | 20 | 277.44 | 54917 |
| POST library2 | 1793.25 | 338.30 | 227 | 241.01 | 54684 |
| GET library2 | 205.07 | 33.24 | 20 | 84.36 | 54684 |
| POST discovery3 | 3319.22 | 1748.30 | 301 | 182.88 | 55004 |
| GET discovery3 | 440.59 | 43.32 | 20 | 285.67 | 55004 |

Library GET improves from original diagnostic279.45/296.37ms to186.36/205.07ms, but discovery GET does not improve consistently (original314.36/418.76ms versus418.33/440.59ms). Do not claim universal GET improvement from this bounded noisy diagnostic. Remaining complete-content validation is retained. Discovery POST SQL drops from6842.56/7102.02ms to1822.59/1748.30ms. The profiled final pair remains separate: GET library302.33ms/discovery609.59ms, POST2677.95/4894.58ms. These include profiler overhead and are not gate samples. No samples discarded or thresholds adjusted.

## Authorized final acceptance reconstruction

Coordinator approved genuine90×10 serial service reconstruction after the clean P1 code checkpoint and accepted Q2 merge. Original per-day profile/ingestion revision, as_of, request identity, canonical seed, trace and events stay genuine; there is no identity rebinding or synthetic finished-output cloning. Ten mode/scope/context variants per day use the same canonical generator and service pipeline as the original retained harness, full19,219-row public catalog plus same admitted minimal identities. Expected untimed fill cost35–50minutes. Bounded output reuse is not justified because daily profile/version/as_of/seed identity changes.

Final acceptance retains real loopback TCP/Uvicorn/full create_app/httpx paths,100GET+100genuine POST after5warmups each, unchanged500/5000ms p95 thresholds, all samples, no instrumentation or concurrent workload during measured requests. Historical storage pass stays at original source; new fixture inventory verifies shape only. Protected target-local pg_dump after900 will preserve future debugging only if exact D0/connected identity and ACL checks succeed; no private data enters Git, build context or review output. Heavy app-image build must complete before the explicit HTTP release marker. Final readiness remains false pending receipts and fresh combined review.
## Clean implementation checkpoint and accepted Q2 refresh

Index/query/tests checkpoint `7afd788` was committed after staged and normal-hook pinned Gitleaks scans, each0leaks/22,773bytes. At the clean boundary accepted Q2 `82b82fb5444f1b77bb789650b38c867bd32d0c95` merged without conflicts, producing `026aede52647c31e18317d1606efc031165180e5`. This refresh adds accepted runtime logging/service-operation handling; final acceptance must use it. Full cumulative scan from exact original93c8bc2 base through that merge scanned22commits/466,049bytes with zero leaks, pinned executable hash unchanged.

Relevant post-merge regression command: `python -m pytest tests/observability tests/data/test_run_routes.py tests/data/test_runs.py tests/recommender/test_tag_index.py -q --tb=short`:82passed in44.44s. Targetd76a6817a785, env `/tmp/hyperion-test-d76a6817a785.C8ZatN.env`, receipts `test-q2-merged.log`, `provision-q2-merged.log`, `teardown-q2-merged.log`; normal strict cleanup completed. No active target remains at this code freeze.

The coordinator additionally requires a preliminary uninstrumented5warmup+30GET risk check after the first real fixture day, before the remaining89days. It retains every value/status/size and proves zero GET profile builds. If p95 exceeds500ms, stop early and retain a separate CPU profile; do not proceed with the long fill or claim final acceptance. If it passes, continue original serial reconstruction. This preliminary check is not the final retained900-history gate.

Acceptance runner is ignored `.cache/p1-latency/acceptance.py`, SHA256 `dec9390f2026400a4f03f7fbfe248ad771dc31cada003e35a3c1ced6608873ee`; C staging copy is identical. It records every product-file hash, model-file hash, actual module/runtime identity, exact target/env/PID, all final5+100samples per route, fixture counts and protected snapshot metadata. No wrappers are enabled during measured final HTTP. Runner/source hashes and the final clean source head are separately bound in its source receipt.
## Preliminary GET failure and narrow local validation reuse

Initial combined P1 code at0bbd9f4 was independently approved by the coordinator's fresh Astra reviewer, conditional on the actual latency gate. The short risk check then correctly stopped the prospective acceptance fill before wasting900generations: targetf2b2a92d1096, Bash env `/tmp/hyperion-test-f2b2a92d1096.jXFwds.env`, Windows env `C:/Users/owner/AppData/Local/Temp/hyperion-test-f2b2a92d1096.jXFwds.env`, Python/app PID56620. Only10genuine canonical runs/one daily profile were committed. All5warmups+30measured GET values remain in `acceptance-v1/preliminary-get.json`: all200, zero GET profile builds,54986-byte initial body; p50=389.3709999974817ms, p95=568.4767999919131ms, max=586.8833999993512ms. This fails unchanged500ms; no final100GET/100POST gate or900fill was performed. Runner exited1 after normal awaited app shutdown, pool disposal and exact D0 teardown. No active target remains from this attempt.

Separate3GET cProfile evidence is `acceptance-v1/preliminary-get-profile.json`. It identifies9calls to read_content (1.045008s inclusive) and9validate_generated (0.7308165s). Nested freeze_mapping44,607calls/0.4978906s, freeze_value195,366calls/0.4430232s, validate_json9calls/0.4954341s, dump_python1179calls/0.320226s. Times overlap and must not be summed.

Actual chain: current route→get_current_run→get_run→_read→read_saved_content→read_content is the first complete canonical/candidate/digest validation. envelope_for→build_run_response performs its owner check/find_run→_read→read_saved_content→read_content, the second complete validation. Immediately afterward build_run_response calls read_content on the same row a third time solely for the generation key used in freshness. No intervening await or mutation occurs between the second return and third parse.

Coordinator explicitly authorized only3→2. The service now has private `_read_stored_content` returning the already complete validated StoredContent with identical ValueError/TypeError→sanitized502/log mapping; `_read` remains a compatibility wrapper returning `.run`. build_run_response retains that local content, obtains persisted run and generation key from it, and does not perform the redundant third parse. Both independent owner/generation/journal and complete candidate/digest boundaries remain, as do live identity_loader, quota and envelope construction. No SQL query changes, cross-request cache, session cache, validation split, stored-format or3→1 shortcut.

Meaningful RED: target739baa33337e, env `/tmp/hyperion-test-739baa33337e.H34fWj.env`, `test-envelope-red.log`:2failed in6.59s solely because the actual persisted current+envelope path performed3reads instead of2. Exact issued-output and both fresh/stale-state assertions already passed. GREEN: target1f6f2015d306, env `/tmp/hyperion-test-1f6f2015d306.NImWrj.env`,62passed in45.69s. Invocation: `python -m pytest tests/data/test_run_schema_reuse.py tests/data/test_runs.py tests/data/test_run_routes.py tests/data/test_run_trace_references.py tests/observability/test_operation_fields.py -q --tb=short`. New actual-SQL/hydrated-row checks retain issued-reason, trace-digest and trace-owner corruption rejection; existing account generation, journal, route, legacy trace and export tests pass. Both targets completed strict teardown. Scoped service Mypy and service/test Ruff check/format pass.

Next ignored runner `acceptance-v2.py` SHA256 `49799d8c9b76ad10dd045888b9ada5f21c3417b124a7d3b36eac07b56bb8fecd` preserves the same5+30precheck and900+5+100each final protocol. Preliminary app shutdown correctly disposes/clears the globally injected database binding; the new phase boundary reconnects the same explicit AsyncEngine, repeats unchanged Compose/connected identity guards, checks pool2/max_overflow0, and restores that original fixture factory before continuing. Final app startup again verifies actual factory/engine identity, exact guarded URL and connected sentinel, records `phase-binding.json` and `http-runtime.json`, and asserts the original pool2 protocol. No production pool/config tuning. A considered normal-default-pool tooling variant was never launched; that fallback is not part of the final protocol. Final measured HTTP still waits for coordinator heavy-build completion. All preliminary failures and unused tooling remain retained.

## Final retained-history HTTP acceptance — PASS

Measured code was frozen at `9063018057ba087803636f4c4149f874f79028d3`, including accepted Q2 `82b82fb5444f1b77bb789650b38c867bd32d0c95`. The fresh Astra initial combined review approved0bbd9f4; the same reviewer subsequently approved the scoped3-to-2 fix at9063018. The coordinator accepted all nine owned paths into integration `adbd17e32ee676b92b4218c04654ebee6e59c42f`. No code was adopted mid-fill or during sampling; later integration-only changes are not relabeled as measured906source.

The corrected short preflight retained every5warmup+30GET value in `acceptance-v2/preliminary-get.json`: all200, zero profile builds,54986-byte initial response; p50=234.73950001061894ms, p95=389.1944000060903ms, max=397.3847999877762ms. This passed the unchanged500ms risk threshold, allowing the approved genuine reconstruction to continue. The earlier568.4768ms failure remains intact and is not replaced by this receipt.

Final exact target was `2bbd61e42cd2`, Bash env `/tmp/hyperion-test-2bbd61e42cd2.XLcED6.env`, Windows env `C:/Users/owner/AppData/Local/Temp/hyperion-test-2bbd61e42cd2.XLcED6.env`, Python/Uvicorn PID64328. Launch command was native Git Bash `.cache/p1-latency/run-acceptance-v2.sh`; it first asserted clean906HEAD, used unchanged D0 up/strict guard, set the explicit selected-source PYTHONPATH, and ran read-only F1 Python against `acceptance-v2.py`. The retained wrapper records the exact D0 env before Docker use and installs exact-target teardown on exit.

Before final HTTP, actual SQL proof recorded900committed genuine service runs,900requests,90daily profiles,126941candidate rows,10800impressions,7200events and19229catalog rows (full19219 plus the same admitted10minimal identities). Each of ten real mode/scope/context variants has90runs on90distinct dates; profile dates span2026-07-19 through2026-10-16. Daily ingestion revisions, canonical profile/seed/as_of identities, generation and persistence remain genuine. No cloned finished outputs or reassigned lineage was used. Current GET is playstyle/discovery/familiar with177candidates and12items. `fixture-final.json` and `fixture-shape-proof.json` preserve exact counts. This verifies the requested retained-history shape; it does not repeat or supersede the historical224.0546875MiB physical-storage certification.

The coordinator released the final HTTP window only after all heavy builds, checks and provider operations were idle. Sampling began2026-10-16T06:44:08.742052Z; the post-HTTP inventory receipt is06:52:50.040111Z. Transport is actual127.0.0.1 TCP through Uvicorn.Server/create_app and normal httpx.AsyncClient. Each perf_counter includes request through fully buffered body; session/CSRF bootstrap, body construction, subsequent JSON assertions and at least1.05s spacing after each completed request remain outside the timed span. Authentication, CSRF, account incarnation, journal, owner, version, current identity, generation, persistence, live quota/freshness and envelope paths are unchanged. No stage profiler or timing wrapper ran during final samples.

| Route | Warmups retained | Measured n | p50 ms | nearest-rank p95 ms | max ms | Limit ms | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| current GET | 5 | 100 | 254.9641000077827 | 401.2685000052443 | 465.4848999925889 | 500 | PASS |
| genuine generation POST | 5 | 100 | 2146.7558999866014 | 3569.218099990394 | 3632.882099991548 | 5000 | PASS |

All105GETs returned200 and built zero profiles. All105POSTs returned201 with paid quota0. The100measured POSTs are50library (p95=2033.0379999941215ms) and50discovery (p95=3603.5583000048064ms). All200measured durations and all10warmup durations are retained in `http.json`; per-POST mode/scope/status/quota/warmup attribution remains in `http-attribution.json`. No samples were discarded, thresholds changed or failures suppressed. After the additional105genuine HTTP generations, inventory has1005runs/requests,90profiles and12060impressions. `result.json` reports fixture_shape_passed=true and http_passed=true.

`phase-binding.json` proves the preliminary app's normal shutdown was followed by reconnecting and strictly revalidating the same guarded engine, then restoring the original explicit factory. `http-runtime.json` verifies actual db module origin in this checkout, engine/sessionmaker identity, exact connected D0 guard, pool size2 and max_overflow0 at final app startup. This matches the original R6 explicit pool2 protocol; the considered production-default-pool fallback was never executed. No product pool/host configuration changed.

## Final source, model, snapshot and cleanup receipts

All final receipts are under protected ignored `X:/Projects/Hyperion-worktrees/http-latency/.cache/p1-latency/acceptance-v2/`. `source.json` binds906HEAD, every backend product-file hash, actual selected module origin, F1 Python3.12.13, Windows runtime, schema0013, fixed verified model and runner SHA256 `49799d8c9b76ad10dd045888b9ada5f21c3417b124a7d3b36eac07b56bb8fecd`. The unchanged dependency lock SHA256 is `b43b4d8706ab6311e2257b738ef52d8d0344dcf131ce2d7663ad596b0bec84cf`. The runner rechecked HEAD and all product hashes immediately before HTTP, and the protected capture manifest `1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f` after completion.

The original source receipt keyed model files by basename, collapsing one duplicate basename into ten entries. It is retained unchanged; supplementary `model-files.json` uses all11relative paths, SHA256 `7b9911a248a2c410ec1c7263e3b396a271791c93c5b768e9fa820ba6de691352`. Guarded fixture proof verified all11files unchanged. This corrects receipt completeness, not the model or runtime. The retained38-script diagnostic tooling hash manifest is `.cache/p1-latency/tooling-hashes.json`, SHA256 `8def32527a5fff653c45d15558e95235e2bdd6a5d8c8190377b24fc5746056d9`.

The shared catalog GIN index in the actual migration-before-ingestion acceptance fixture occupies5054464bytes. Keep this separate from the post-load diagnostic index's1032192bytes. No unsupported explanation for the size difference, private-storage waiver or new storage certification is claimed.

After900and before HTTP, exact guarded target-local `pg_dump -Fc --no-owner --no-acl` produced `fixture-before-http.dump`,111486279bytes, SHA256 `e80884b1b4f3f5ba07d9c39f676a353d2faba70ec7dbe9bd6261c0ce70f52b36`. Its snapshot metadata binds target/project/database/schema0013. The output directory has a protected DACL restricted to current account and SYSTEM; the dump inherits exactly those two principals. The file itself does not disable inheritance. The earlier generic snapshot ACL wording refers to this protected directory policy; final effective file ACL and unchanged size/hash were checked explicitly after teardown. Preserve the snapshot only for a new guarded disposable restore if later needed; it is never a production restore, Git artifact, build context or reviewer payload.

Normal runner completion returned exit0 and `complete=true,fixture_successes=900`. In the HTTP finally block, server.should_exit was set, the serving task awaited, and the socket closed; the enclosing finally disposed the owned pool and cleared globals. Only then the wrapper ran exact D0down against its recorded env. `teardown-acceptance-v2.log` records both owned containers and the owned network removed. Post-cleanup exact-label Docker listings show no owned containers/networks/volumes, PID64328 is absent and its generated env file is absent. No failure.json exists for this successful run. Protected snapshot/receipts and all prior failed observations intentionally remain; no unrelated scratch or permanent operator target was touched. A read-only Git Bash check initially hit the existing sandbox NtCreateDirectoryObject restriction; the same scoped verification succeeded with escalation and made no product change.

| Final receipt | SHA256 |
| --- | --- |
| source.json | 7dfdf0cdaf4af930a464f86696f08e083c52c34c0c7a98051c3559537fcc95af |
| preliminary-get.json | bfa1824ba7223382e3625bbdeb5c11b55a85e998e9769f0d7f6dd41feb3d272c |
| fixture-shape-proof.json | 855b5f499098eac615e4ad08ae1c65741aef080f9469cd7b9efdd96f3fc162e6 |
| http.json | 70656daf1d2146b647c9823ca30f40430a68f287ce592472161eaddedf7801a8 |
| http-attribution.json | f134f06b602de8d17055357eb0081dcc0255826c18c116ee49bbee7e15fad62e |
| http-runtime.json | fa1faa8172a9da881667fa5238d7d353426e9cde21407e8f6fb957cc57841b71 |
| phase-binding.json | 3cc7fc708a1520bc421a674b1afe4fcc4ed7a44f1d10f7a494c867f3fa49cb23 |
| result.json | b28625bae70298e250d2675a02070d6eb58a8a303dda20d7e4e9f5976b251f58 |
| snapshot.json | b15586cc5b7ced81ad1049cf32704d6dd0bf7bc4760e421f88d1d81e52725fae |
| snapshot-acl-check.json | 3f75f788ccf3cfc8772aaa6c94ac5d6d49151647637ffa5d021a355e52d119fa |

Pinned Gitleaks executable remains SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Actual literal code-range scan `0bbd9f4416be94cb24bf6481eb031e1890567148..9063018057ba087803636f4c4149f874f79028d3` scanned1commit/9248bytes with0leaks. Actual cumulative code scan `93c8bc2d29a98d53e585d2f65a60f637e0f50b64..9063018057ba087803636f4c4149f874f79028d3` scanned24commits/477986bytes with0leaks. Separate final report-only commit scans are supplied with the clean evidence handoff, avoiding a self-referential report commit hash. No baseline, allowlist or suppression changes.

P1's measured latency requirements now pass. The same reviewer's final evidence-only closure, common aggregate gates, actual operator validation and final branch review remain coordinator-owned; this report does not declare overall private-release readiness.