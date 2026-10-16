# R3 final — review handoff

Ready for one fresh scoped review; no private-release/aggregate/security-runtime,
900-run/p95, physical recovery, actual Steam or efficacy acceptance is claimed.

- Checkout/branch: `X:/Projects/Hyperion-worktrees/ranking-finalization`,
  `codex/hyperion-ranking-finalization`.
- Fixed accepted base: `b6f074850784293dddf10be3a4211da05307185f`.
- Code head: `48abbb583657c45b965712f80e29f18948b4aa51`.
- Report-inclusive final SHA is supplied in the coordinator handoff; it cannot be
  self-embedded. Source/C reports are identical. No helpers, migration, dependency/
  lock update, provider/live SQL, original-checkout edit or publication occurred.

## Caller/deletion inventory and resulting behavior

| Old path | Actual callers and final disposition |
| --- | --- |
| `recommender.engine.run_recommendation` | Direct CLI/docs and old tests. Now an explicit-generation/run saved reader; limit1..20 affects display only. |
| `decision.service.build_decision_report` | `scripts/preview_decision_report.py` and old tests. Now saved projection, preserving sections/items/notes/source-mode tuple and DTOs; section limit1..20. |
| `recommender.scorers`, `diversify`, `explanation` | Only old engine/service/template graph and their tests. Removed old scorer, score-normalization/MMR and explanation chain; accepted pipeline remains sole ordering. |
| `decision.templates`, `diversity`, `preferences`, old `verdicts.classify` | Only old graph/tests/package export. Removed unsupported heuristics and neutral adapter; retained Verdict/Confidence/SourceMode. |
| `retrieval.fetch_candidates` | Only old engine/service. Removed legacy inactivity/review helper, retaining canonical SQLCandidateRepository/facet predicates. |
| `evaluation/export_baseline.py` | Only remaining imports naming retired preferences/scorers. Unchanged bytes; verifies/imports original ec25 source exclusively. Frozen clone/import boundary remains. |

`compatibility.saved_selection` uses accepted `application.saved_content` for SQL
incarnation/journal/owner validation, then rejects saved mode/scope mismatch. Local
wrappers require `expected_auth_generation` and `run_id`, never recapture/rebind or
charge. Preview CLI requires explicit trusted identity/incarnation; creation uses
accepted `application.save_run` and SQL quota. Ordinary correction-driven runs are
free. History rejects creation-only flags and cannot be relabeled. CLAUDE documents
the intentional local signature change with a synthetic example.

Actual HTTP routes, legacy feedback and narration503 are unchanged. D2's registry
retirement/0011 preference seed is not repeated. R4 support rules, current profile/
preferences, corrected vector contributors, D3 claims/quota/freshness and D5 fences
remain. No public DTO shape change.

Read-only executable-AST proof confirms exact base/final equivalence for
SQLCandidateRepository, facet_predicate, _tag_filter, Verdict, Confidence,
DecisionItem, DecisionSection, DecisionItemOut, DecisionSectionOut, DecisionReport
and to_out. Remaining retired-module imports are only the guarded original-source
exporter. Proof SHA256:
`b905718f279e9ca320153155a0b6c0181f875fae2f4ed427db6fbdbc595b6209`.
Automatic review initially rejected a schema-tail truncation (replaced by exact
label edits preserving DTOs) and the large retirement commit. The latter retry
was accepted after this inventory/AST evidence. No unresolved approval block or
bypass remains.

The coordinator-approved offline
`generate_ranked_run_from_repository(repository:CandidateRepository, steam_id:int,
request:RunRequest, inputs:RankingInputs, *, expected_encoder_version:str|None)`
calls existing retrieve_from_repository and the same factored retrieval-result→
rank/reason/metadata path as SQL. Original SQL signature/wrapper, owner checks,
evidence-v1/flags/seeds/order remain. Three real-SQL mode tests prove complete
GeneratedRun parity and wrong-owner rejection. None stays unverified. R6b owns
frozen-repository implementation/query equivalence and full comparison.

Only pyproject edit: approved `[tool.ruff.lint.isort] known-first-party=["hyperion"]`.
Deletion exposed Ruff classification of unchanged original-only imports; exporter
bytes are preserved. Coordinate this distinct tool section with security's later
dependency/lock edits.

## Tests and corrections

Dependency-only interpreter: `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`.
Selected backend cwd/src/backend PYTHONPATH and explicit pinned
`private-data-lifecycle/.cache/d5-runtime` tzdata2026.5 overlay, empty PYTHONTZPATH.
Printed origins resolve selected source and that overlay; original runtime unchanged.

```text
pytest tests/recommender tests/decision tests/profile
 tests/data/test_ranking_adapters.py tests/data/test_run_inputs.py
 tests/data/test_run_routes.py tests/data/test_run_trace_references.py
 tests/data/test_run_quota.py tests/data/test_private_api_fixture.py -q --tb=short
336 passed/87.51s; no skips/failures.
pytest tests/evaluation/test_export_baseline.py -q
 -k 'not immutable_legacy_sql_capture' --tb=short
9 passed/7.65s; one deliberate SQL-capture deselection, not passing SQL evidence.
ruff check: pass; ruff format --check:257 formatted; configured mypy:135 sources pass.
diff/staged whitespace: clean; CRLF notices informational.
```

New REDs first showed absent explicit-generation adapter boundary and missing
repository seam. Final tests cover real loader/generator/persistence,5/20 limits,
catalog-independent immutable facts, free persisted preference/state corrections,
mixed-source rejection without erasing observations/independent interests,
all-excluded corrective/no-charge behavior, both adapters' mode/scope and late-A/
same-ID-B rejection, CLI and repository parity. Accepted tests retain sparse,
unknown-ownership, no-vector, equal-score/context and D3 concurrency coverage.

Development failures corrected: synthetic weight3 exceeded producer max2; canonical
backlog needed retained OwnedGame import; immutable tuple/JSON-array assertion was
normalized; an initial cp1252 documentation edit failed and final UTF-8/AST checks
preserve DTOs; Ruff classification corrected as above. Optional audit aggregation
found stringified nested mappingproxy fields in derived row JSON. In-process
assertions/typed GeneratedRun JSON were valid; strict AST-literal normalization
created nine corrected derivatives and preserved originals/hashes. No score tuning.
No extra aggregate suite or corpus refill was run. Historical failures are not
relabeled current passes; updated security runtime/aggregate/browser belongs to Q1.

## Protected corpus audit and resources

Original capture: private-release/backend/evaluation/local/2026-10-15. All21 payload
lengths/hashes verified before/after unchanged;22-artifact capture/original ec25
checkout untouched. Manifest SHA256:
`1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f`.
Explicit schema0009 allowlists and synthetic-subject remap feed real persisted
preferences/membership, D3 loader/preparer, R1 builder, canonical generator/SQL save
and both adapters:9 ordinary runs across3 modes×library/discovery/either;
180 top20 rows/declared-interest facts,144 issued items,132 adapter overlaps,
zero factual/scope/exclusion/score/reason/seed/trace violations. Beyond-detail top20
rows use the same canonical renderer for audit only. A fresh final-formatted-source
process reproduced all9 retained runs/adapters with exact source hashes; no refill.

Coverage:19,219 catalog;121 owned,111 captured-supported plus10 minimal admitted
identities with unknown metadata. Membership is an explicit fixture, not new provider
freshness. Historical vectors remain unverified/tag-only; observed/vector support
is synthetic-test coverage, not certified by this corpus. No relevance/efficacy claim.

Protected/ignored output `backend/evaluation/local/r3-final-2026-10-16-audit`, verified
current-user/SYSTEM ACL; raw outputs never enter Git/C reports/reviewer messages.
Derived files share baseline erasure/expiry/90-day policy. Private manifest hashes:

- Audit: `5b06bd13a9b3d0340c205bf6f0305f2642a961207e69957f4c72be88078acc06`.
- Final-source confirmation: `85234f67a72f9d8d085004d16a8e88d9025d98a42ce53085d1fd21949f26105f`.
- Normalization: `ef4a842bfdd5ac2db3a7185e72efd9ca5e19db91516afaf88d4b9bfbb41ac37b`.

Unchanged strict D0 guards: generated target, Compose labels, loopback/nondefault
port, sentinel and connected SQL identity. Explicit shell
`C:/Program Files/Git/bin/bash.exe`. Recorded own ID `e2a3398392a1`, project
`hyperion-test-e2a3398392a1`, database `hyperion_test_e2a3398392a1`, role
`ht_e2a3398392a1`, env `/tmp/hyperion-test-e2a3398392a1.DBRMW5.env`.
Exact label-validated postgres/redis containers, default network and env removed;
subsequent own-project container/network counts0. No shared prune/host tuning.

Verified Gitleaks8.30.1 executable SHA256
`17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`.
Staged/hook and actual committed code delta base..48abbb5 scanned31,564B, exit0/
zero findings. Final report-inclusive delta scan is recorded with the final SHA
in the coordinator handoff. Full redaction, no baseline/allowlist/config override;
process-only tool PATH. Zero-findings JSON hash
`37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570`.

R6b retains full comparison/ablations/replay and definitive900-run/storage/HTTP p95;
security/Q1/Q2 retain runtime, aggregate/browser and package/recovery gates. Next:
one independent scoped review, then coordinator integration.

## Exact owned paths

- `CLAUDE.md`
- `backend/pyproject.toml`
- `backend/scripts/preview_decision_report.py`
- `backend/src/hyperion/decision/__init__.py`
- `backend/src/hyperion/decision/diversity.py`
- `backend/src/hyperion/decision/preferences.py`
- `backend/src/hyperion/decision/schemas.py`
- `backend/src/hyperion/decision/service.py`
- `backend/src/hyperion/decision/templates.py`
- `backend/src/hyperion/decision/verdicts.py`
- `backend/src/hyperion/narrator/__init__.py`
- `backend/src/hyperion/recommendation_runs/compatibility.py`
- `backend/src/hyperion/recommender/diversify.py`
- `backend/src/hyperion/recommender/engine.py`
- `backend/src/hyperion/recommender/explanation.py`
- `backend/src/hyperion/recommender/retrieval.py`
- `backend/src/hyperion/recommender/run_adapter.py`
- `backend/src/hyperion/recommender/scorers.py`
- `backend/tests/data/test_ranking_adapters.py`
- `backend/tests/decision/test_diversity.py`
- `backend/tests/decision/test_preferences.py`
- `backend/tests/decision/test_service.py`
- `backend/tests/decision/test_templates.py`
- `backend/tests/decision/test_verdicts.py`
- `backend/tests/recommender/test_diversify.py`
- `backend/tests/recommender/test_explanation.py`
- `backend/tests/recommender/test_scorers.py`
- `docs/superpowers/execution/2026-10-15-hyperion/contracts-index.md`
- `docs/superpowers/execution/2026-10-15-hyperion/r3-report.md`
