# D3 activation and measured storage fix — independent combined review

**Verdict: PASS for this completed D3 activation/storage task at `7b24f8769b6190ac83e214952aaa368ae756b660`.** No actionable Critical, Important, or Minor finding was confirmed. Ready for coordinator integration within the reviewed scope; this is not M1/M2, final storage/latency, or private-release acceptance.

Reviewed 2026-10-16 using the requesting-code-review reviewer template. One reviewer, no helpers, no product edits.

## Identity and scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/run-activation`.
- Branch: `codex/hyperion-run-activation`.
- Exact base: `08548b1dc4cc81e388f1307aa038014c59a56910`.
- Exact reviewed HEAD: `7b24f8769b6190ac83e214952aaa368ae756b660`.
- Independently checked root, branch, HEAD and empty `git status --porcelain` before review. The exact range contains 25 paths, 1,869 additions and 536 deletions. Final HEAD/status recheck matched; `git diff --check BASE..HEAD` passed.
- Read-only selected checkout/tree/index/HEAD throughout. The initial restricted X read was denied; the explicitly scoped read escalation succeeded. No checkout switch, branch change, commit, SQL target, provider call, private capture read, test runner or deployment occurred. Only this review record was written to the C staging workspace.

Read the D3 brief, activation handoff/preparation, amendments A1–A9, A10 account-context contract, current coordinator seam rulings, D3 source report and C final-scan attestation, relevant accepted D3 CORE/R1/D1b/R3/R4/D4/D5 review/closure and report evidence, A7 pooled measurement report, lifecycle runbook and selected contracts index. Reviewed every changed production file and the changed tests/fixture, with relevant unchanged producers and consumers: run contracts/models, real generator/projections, profile cache/builder persistence, preference/state readers, sync status, account/CSRF dependencies, catalog feature loading, D4 dismissal reader, D5 export transaction and retained-reference constraints. Accepted dependency algorithms and operational systems were consulted to assess D3's use, not reopened as separate reviews.

## Strengths and plan alignment

- **Current identity is shared and exact.** The new non-building profile lookup uses the existing `profile_cache_identity`, including captured generation, ingestion/catalog/builder, UTC day, declaration revision/timezone/minutes and verified encoder identity. It returns only an exact saved profile or missing; there is no latest-snapshot substitution. Live freshness derives the same key from metadata without profile-source hydration or initialization. Facet preference/state changes still join the ranking key independently of observed-profile rebuilding.
- **Preparation preserves the established concurrency boundary.** Same-ID replay precedes input capture and preparation. Missing-current preparation leaves the D3 claim/finalize transaction, calls the existing fenced producer, and retains the original generation and monotonic request clock. Both preparation attempts and input-key conflicts are bounded. Existing durable claim/token/lease, heartbeat, post-lock time refresh, public-only generator transaction, private finalization and successful-force quota checks remain intact. An erased/recreated generation cannot be rebound to new account data.
- **The real loader consumes the actual producers.** Current membership keeps unknown distinct from empty; preferences/state, successful library/achievement stage clocks, profile and dismissal digest come from their owners. No successful-import gate, alternate scorer, source projector, provider fetch or body-selected identity was introduced. Valid empty generation produces the frozen corrective 409 with established reason priority before private persistence/charge; malformed generated contracts retain sanitized failure behavior.
- **Read locking fixes the identified interaction narrowly.** `lock_account(..., read=True)` and the D4 dismissal reader retain both generation and journal checks. Their default remains UPDATE for writers. The actual envelope path holds User SHARE and no longer upgrades it through D4. The new two-reader regression synchronizes after real current-run reads and exercises both live envelopes. Finalization and activity writes still begin under User UPDATE.
- **HTTP activation uses the saved-run boundary.** Strict new routes consume the shared account-context/CSRF dependencies; current is registered before the UUID path. Creation/reuse status, owner-scoped absence, immutable history and live quota/freshness use the canonical DTO/service. Successful POST activity joins the fenced transaction; polling does not write activity or prepare a profile. Existing journal admission and legacy feedback fence are preserved.
- **Legacy adapters are thin.** Both actual legacy generation routes use saved canonical outputs with server UUIDs and explicit forced refresh. Their existing request limits fit the projection limits. SQL successful runs decide the shared quota; Redis precharge and old engine calls are removed from these live routes. Scores/reasons/verdicts come from issued items; legacy confidence maps evidence strength rather than score, and unsupported risk/time fields remain unknown. Caller-fact HTTP narration exits 503 before provider work. Temporary headerless legacy compatibility matches A10.
- **Measured deduplication retains lineage.** Full `GeneratedRun` remains in immutable content. Relational candidate owner/generation/run/app/position and restrictive public-feature FK remain present. The strict versioned reference binds run, app, position, hash and canonical trace digest. Reads compare count/order and every reference against canonical content; legacy full traces require exact equality, including no discarded unknown fields. No schema migration, score tuning, historical rewrite, dropped facts or raised bound is hidden in the change.
- **Complete export follows the new representation.** The new export branch reads one owner/generation run at a time in the existing repeatable-read/SHARE transaction. SQL checks uncompressed run JSON size before run hydration; the shared candidate reader checks count and uncompressed trace size before candidate hydration. Exact canonical 4 MiB validation follows the conservative PostgreSQL-text ceiling. Old/new formats expand to complete traces with owner fields and retained public features. No accumulating run bundle/dedup set was introduced; emitted slices stay at most 16 KiB, and the original SQL-chunked legacy-field path and outer cancellation/admission cleanup remain.

## Findings

### Critical

None confirmed.

### Important

None confirmed.

### Minor

None raised. No speculative fix or additional suite is requested from the author.

## Verification evidence and limits

Independent execution in this review was limited to exact Git identity/range/status and whitespace checks. Source/control-flow and committed regressions were inspected directly. No unresolved concrete risk justified another SQL target, repeated routine suite, private fill or raw-payload reproduction. The following remain author/coordinator execution evidence, not fresh reviewer test results:

- Final checked-storage, sole-fixture and canonical-pipeline selection: **59 passed in 25.83 seconds**; separate fixture check **5 passed**.
- Earlier checked-storage plus complete large-export selection: **18 passed**, retaining original 32/128 MiB cases; mixed-format test asserts complete traces, restrictive feature retention, peak traced allocation below 16 MiB and chunks at most 16 KiB.
- Loader/routes/CORE/quota/legacy/fixture/retention aggregate: **79 passed, 1 WinError10055 allocation failure**. The exact failed node later passed in isolation. This is qualified recovery, not an aggregate-green/full-suite result.
- Focused Ruff/format **21 changed Python files**, strict mypy **141 sources**, and whitespace checks passed. C attestation records verified Gitleaks executable hash and actual final range `08548b1..7b24f87`: one commit, 81,324 bytes, zero findings. The author reports exact removal of both own D0 targets; this reviewer created none.
- Preliminary sample: **100 real ordinary runs**, ten complete variants, **25,001,984 bytes / 23.84375 MiB** private increment versus prior comparable 50.28125 MiB. All 100 checked reads and the recovered explicit-UTF-8 offline export check covered **99,018,573 bytes / 14,110 full traces**. The runner's cp1252 checker failure, absent sample memory peak/final aggregate result, and unchanged protected capture manifest remain explicitly qualified. These aggregate reports were reviewed without requesting private payloads or repeating the fill.

The inspected regressions exercise real SQL/generator/HTTP boundaries rather than replacing the service under review with a success mock. They cover strict context ordering, current/history/replay quota, owner isolation, real correction during generation, journal revocation, simultaneous generation, no-build reads, old source success clocks, bounded preparation contention, corrupt reference fields, mixed historical traces, SQL pre-hydration checks and public-feature retention. Existing CORE proofs remain in place. Removed obsolete engine-route mocks are replaced by actual saved-route parity/identity/quota tests, while auth/validation/feedback coverage remains.

## Behaviors considered and declined to judge

1. **General hostile/admin-corrupted run-content hardening on every ordinary reader.** `find_run`/`find_cached` retain the accepted CORE full-row hydration pattern before canonical validation; the new run-size SQL preflight is specifically on D5's newly hydrating export path. Normal writes remain capped and immutable. No newly reachable unbounded normal-write case or changed-path regression was established, so this is not expanded into a general corrupted-database hardening finding. The shared candidate preflight and new export preflight were reviewed as required.
2. **Removal of unreachable old engine/scorers/decision service and neutral preference adapter.** Explicit R3 serial follow-on; actual live routes were checked for canonical use. Keeping unused definitions here is not a D3 task defect. D2's already-completed registry removal/seed migration is not rerun.
3. **Final 900-run/90-day physical storage and activated HTTP p95 acceptance, including daily profile/event growth.** Reserved for the single R6b/Q2 activated-head gate. A 100-run improvement and bounded tests do not establish that budget.
4. **Full aggregate backend suite and Windows socket reliability.** Q1 owns the fresh aggregate gate; isolated recovery is not relabeled an aggregate pass and no host tuning/root-cause claim is made here.
5. **Newer U2/U3 branch adoption, actual browser journeys and frontend producer-parity acceptance.** The selected D3 base is intentionally fixed. The actual NoEligibleCandidates producer/fixture was reviewed, but no frontend/base switch or browser acceptance is inferred.
6. **Q2 native host filesystem/ACL/power-loss, independent journal recovery, package deployment and physical backup/restore qualification.** Existing accepted D5 fences were traced, but D3 does not change or certify those operational gates.
7. **Broad R1–R4 model/policy efficacy, preserved-corpus final factual audit, real Steam/provider success and public release.** Existing producers were checked for correct consumption only. No scorer redesign, corpus rerun, provider provisioning or release authority is implied.
8. **Universal strict headers on legacy endpoints.** A10 explicitly permits absence temporarily while validating supplied assertions. This review accepts that bounded rollout rule, not an account-intent guarantee for old headerless clients.

## Assessment and next step

**Ready to merge: Yes, for the scoped D3 activation/storage change.** The implementation fits the clarified contracts and preserves the concurrency, erasure, quota, immutable-evidence and export boundaries across the changed producers. No author correction/closure cycle is required by this review. Coordinator integration and the explicitly retained R3, U/Q1, R6b/Q2 and release gates remain separate work.
