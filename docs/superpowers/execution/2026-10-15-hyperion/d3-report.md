# D3 real saved-run activation and lossless trace storage

Status: implementation ready for fresh scoped review; no release acceptance.
Selected checkout: `X:\Projects\Hyperion-worktrees\run-activation`.
Branch: `codex/hyperion-run-activation`.
Exact accepted base: `08548b1dc4cc81e388f1307aa038014c59a56910` (reviewed R4, D5 and Q1).
The final commit identifier is supplied in the coordinator handoff after this report
is committed. No moving integration/UI base was adopted. Original main
`94e5559f1c0a45e275d0f92435c24511aa4da71a`, user files and protected capture remain untouched.

## Implemented behavior

- Real producer-owned current-profile lookup matches the existing full cache identity.
  The same metadata-only identity feeds live freshness. Missing-current preparation
  invokes the existing builder outside D3's short claim/finalization transaction,
  with at most two preparation attempts and two version-conflict attempts. Same-ID
  replay returns before preparation. Original auth generation and monotonic clock
  survive the entire operation. There is no latest-profile substitution or GET build.
- `recommendation_runs.inputs` is the only production loader: actual current membership,
  SQL preferences/state revisions, profile, successful stage clocks, D4 dismissals,
  verified encoder identity and existing R3/R4 generator. No second scorer/projector,
  provider work, live SQL, or successful-sync gate was added. Unknown sparse users
  can explicitly choose Either; restricted empty results are typed corrective 409s.
- Strict POST `/recommend/runs` and GET current/history return live RunEnvelope.
  Creation is 201; reuse/replay is 200; absence is owner-scoped 404. POST success
  records genuine activity; GET polling does not. Existing captured-session auth,
  D5 journal, lease/token, public-only generator transaction, final version and SQL
  successful-force quota guards remain. Corrupt generator/storage is refused; quota
  exhaustion carries 429 and Retry-After.
- Legacy recommend and decision-report now project saved canonical outputs and use
  SQL success quota only. Their wire shapes remain, optional current assertions are
  checked and identity comes from the captured session. No Redis precharge or old
  engine call remains in live routes. Legacy feedback's D5 fence is preserved.
  Caller-fact HTTP narration is explicitly unavailable (503), with no provider call.
- Candidate rows retain all relational owner/app/position/public-feature references
  while trace JSON contains strict versioned checked references. The complete
  GeneratedRun remains once. SHA-256/position/app/hash/owner/count/order validation
  rejects corruption, and old full traces require exact canonical equality.
  No migration, rank tuning, historical rewrite, dropped lineage or raised budget.
- D5 export expands old/new candidate formats completely, one bounded run at a time.
  SQL preflight checks run and candidate JSON before hydration; the exact canonical
  4 MiB bound is unchanged. Output chunks remain <=16 KiB and original oversized
  legacy rows retain chunked SQL streaming. No accumulating bundle/dedup set.

The sole private API fixture marks runs implemented and publishes NoEligibleCandidates.
The contracts index documents exact signatures, reason priority, retries, lock order,
storage format and compatibility. Shared-file changes are limited to profile.service,
read-only keywords in data_versions/D4, D5 candidate export, main router registration,
sole contract producer and the two actual adapters. D5 startup/journal/auth and legacy
feedback implementation are not replaced.

## Verification and observed failures

All SQL tests use strict disposable D0 infrastructure and unchanged db_guard/db_fixtures;
SQL is required, with no skips or live fallback. Test project was
`hyperion-test-2fac62e984c3`. Selected-source imports were checked explicitly:
`hyperion`, `recommendation_runs.inputs` and `privacy.service` resolve under this
worktree's `backend/src`. Executable is the original dependency-only
`X:\Projects\Hyperion\backend\.venv\Scripts\python.exe`; task overlay tzdata 2026.5
resolves under `private-data-lifecycle/.cache/d5-runtime` with PYTHONTZPATH empty.
No shared environment dependency was changed.

- RED/GREEN: initial trace-reference/reader tests failed against old duplicate storage;
  current-profile/loader tests failed before the real seam; HTTP activation and legacy
  no-precharge tests failed before wiring. These then passed against the implementation.
- Focused loader/routes/CORE/quota/legacy/fixture/retention command: **79 passed,
  1 failed** in 75.87s. The one failure was Windows WinError 10055 while allocating a
  new SQL socket in the unchanged old-source quota test. That exact test subsequently
  passed in isolation without host tuning or guard changes. This is a qualified
  recovery, not an aggregate all-green or full-suite claim.
- Final checked-storage/private-fixture/canonical-pipeline command: **59 passed** in
  25.83s. Includes actual retrieval/generator/public feature commit and FK retention,
  generation A erasure/B recreation, failure rollback/no charge, real R4 evidence,
  legacy full/new reference mixed export, complete trace equality and corruption.
- Final sole fixture regeneration check: **5 passed** in 5.74s.
- Earlier checked-storage plus complete `test_privacy_export_large.py`: **18 passed**.
  Includes original 32/128 MiB complete bounded export cases. Mixed-format export
  proof asserts peak Python memory <16 MiB and chunks <=16 KiB.
- Self-review caught corrupt oversized run JSON hydration and added SQL preflight.
  A second RED specifically demonstrated a 9,000,000-byte corrupted candidate payload
  hydrating before refusal; final 59-pass run verifies the added candidate count/size
  preflight. Corruption fixtures preserve immutable-row triggers (delete/insert rather
  than disabling them). These guards reject corruption before driver JSON hydration.
- Real loader cases cover no initialization/latest fallback, sparse explicit Either,
  old successful source clocks versus attempts, confirmed timezone and next UTC day,
  unchanged-source cache reuse, live quota, replay without build, bounded preparation
  contention, real correction during generation, real journal revocation before
  finalize and concurrent single flight. Two simultaneous actual current/envelope
  readers synchronize after User SHARE and finish without upgrades/deadlock.
- Real HTTP/legacy cases cover strict assertion/CSRF ordering, forged body rejection,
  owner isolation, current/history/replay live quota, shared successful forced limit,
  Retry-After, session owner ignoring caller query identity, saved score/reason/verdict
  parity, old headerless compatibility and narration unavailable. Obsolete mocked
  old-engine route tests were replaced by these actual SQL producer tests; existing
  auth/validation/feedback coverage remains (feedback fixture now uses real SQL).
- Focused Ruff check and format check: **21 changed Python files passed**.
  Configured strict mypy: **141 source files passed**. Whitespace diff check passed.
  Secret scan and teardown results are recorded below before final handoff.

No broad redundant suite was run. Q1 still requires a fresh full aggregate suite pass.
No full M1/M2, real Steam auth/provider success, host deployment, final storage budget
or activated HTTP p95 result is claimed by these tests.

## Actual preliminary physical result

The prior A7 600-run/60-day physical gate failed at 314,081,280 B (299.53125 MiB)
private growth, excluding shared catalog; candidate trace rows contributed 69.37%.
This justified the bounded reference format. No speculative tuning was used.

One post-dedup sample used 100 ordinary distinct saved runs over 10 days, ten actual
R4 variants, existing protected baseline capture and a bounded SQL pool only after
unchanged D0 validation. Target was `hyperion-test-87340fea8e44`; exact teardown
completed. It did not rerank 900 inputs. The capture was read in place without
recapture; manifest SHA-256 remained
`1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f`.

Measured private increment: **25,001,984 B / 23.84375 MiB**, versus prior comparable
100-run **52,723,712 B / 50.28125 MiB** (about **52.58% lower**). This measurement
predates the final read-only candidate-corruption preflight, which does not change
stored bytes. It is not an extrapolated final budget pass.

All 100 checked database readbacks completed; all ten variants' references resolved.
The complete export was written, then the runner exited **1** because its checker
opened UTF-8 JSON using the Windows cp1252 default. The protected file was recovered
and checked offline with explicit UTF-8, without another fill: **99,018,573 bytes**,
**100 runs**, **14,110 candidate traces** exactly equal to canonical run positions,
matching owners/generations and complete referenced public features. Export SHA-256:
`bbe9881ee61ea8fb94c89649e4503ff2b81a03d431d99b68436d06e0e993f5cf`.
The sample's memory peak and final aggregate result.json were not recorded before
that checker error and are not claimed. Separate bounded-export tests provide memory
proof. Private payloads remain protected/ignored under
`backend/evaluation/local/d3-post-dedup-2026-10-16`; only aggregate facts appear here.

Final R6b/Q2 owns one definitive actual activated-head 900-run/90-day physical gate
including daily profile/event fixture and real HTTP p95, after integration. No further
small fill was performed. Final storage and latency acceptance remain open.

## R3 serial follow-on inventory

D2 already removed the runtime per-person registry and migration0011 saved editable
preferences once. Do not repeat that migration or recreate a registry. Actual residuals:

- `recommender/engine.py::run_recommendation` and its old scorer imports.
- `recommender/scorers.py::{SimilarScorer,PlaystyleScorer,MoodScorer}` and old helpers.
- `decision/service.py::build_decision_report`, its old pool normalization/template/
  diversity path and call to `decision.preferences.get_preferences`.
- `decision/preferences.py::get_preferences` is already a neutral legacy adapter;
  `FacetPreferences.adjust_score` still documents old per-pool min-max behavior.
- Old templates/classify and direct-engine tests/docs should be inventoried by R3;
  preserve shared Verdict/Confidence wire enums and any real canonical consumers.

No old engine reference remains in the two active routes or new saved-run application.
R3 removes unsupported unused definitions/callers serially and verifies saved-output
parity; it must not introduce a second loader. D3 deliberately did not expand into
that cleanup. Fresh Astra review should cover storage/export, loader/preparation,
shared-lock mode and actual routes together.

## Final review preparation

Focused staged Gitleaks 8.30.1 scan (verified executable SHA-256
`17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`):
80,668 bytes scanned, no leaks. Staged whitespace check passed. Protected capture,
measurement payloads/runners and task runtime are ignored and are not staged.
The label-validated D0 teardown removed test project `hyperion-test-2fac62e984c3`;
Docker container/network queries for it and sample project `hyperion-test-87340fea8e44`
returned empty. The generated test env was removed by the approved teardown script;
its local target pointer was then removed. No shared resources were pruned.
