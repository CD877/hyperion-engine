# R6b scoped evaluation task review

## Spec compliance

**Issues found.** The offline implementation follows the canonical replay, frozen-corpus and honest-qualification requirements, but two evaluator defects prevent approval: explicit-interest claim provenance is not audited, and previously known titles can become unexpected wins on a later report. Neither finding demonstrates that the preserved 45 canonical outputs contain a false claim or that any human outcome exists.

Reviewed base `e8f37a66f7743911aa999aaf9a568647fd42ec09` to head `0579b67cce6e9d13d80c1bf3bfb5d047554c3db9`, using the supplied 3-commit/19-path package. Independently checked package SHA256 `9b8a1e67850578d0db1e9cb8a181bab826ea00169880b3e5d6e6508da10dca40` and C report SHA256 `bf9329c96e597a1500634c5de176cbdb43eae5d3b373ff62b20ce96d58b83751`. No Git rediscovery, source/index/branch changes, private payload reads, suite repetition, model audit or measurement replay.

## Strengths

- `backend/src/hyperion/evaluation/adapters.py:67` constructs the actual R1 inputs; `backend/src/hyperion/evaluation/runner.py:332` invokes the shared R3 generator. Evaluation introduces no second scorer. `backend/tests/evaluation/test_repository_sql.py:23` checks 54 SQL/memory query/scope/membership cases and `:107` compares complete generated outputs after removing only elapsed diagnostics.
- `backend/src/hyperion/evaluation/dataset.py:31` verifies the original schema/source and file hash/size/count identities. `backend/src/hyperion/evaluation/runner.py:59` rejects future feedback, preserves source artifacts and writes separate derived outputs. `backend/src/hyperion/evaluation/adapters.py:132` retains unsupported owned titles in title/playtime coverage denominators, with unverified historical vectors and unknown freshness explicit.
- `backend/src/hyperion/evaluation/runner.py:132` preserves hard membership/exclusion/dislike/dismissal safety across the frozen interventions. `:397` leaves relevance and human efficacy metrics unassessed and records confounding/inactive-channel limitations. The report discloses 27 identical arms rather than suggesting isolated causal gains.
- `backend/src/hyperion/evaluation/runner.py:275` and `backend/src/hyperion/evaluation/metrics.py:81` require complete explicit title grouping before semantic duplicate/acted-title counts are available. The basic app-ID counter remains separate. `backend/tests/evaluation/test_group_coverage.py:16` covers empty, partial, shared and independent groups. The report accurately preserves 0/720 annotations and all original output hashes.
- `docs/superpowers/execution/2026-10-15-hyperion/r6b-report.md:99` separates the 900-run physical storage endpoint from later HTTP runs; `:116` explicitly records both latency failures, and `:150` discloses that neither a SQL dump nor all 900 outputs survive teardown. Source `1d1ff40` is not relabelled as the later evaluator correction. No M2/release or behavioral-superiority acceptance is claimed.

## Important findings

### R6b-E1 — [P1] Validate explicit-interest facts against their frozen inputs

`backend/src/hyperion/evaluation/runner.py:209`–`:227`: the audit validates the fact DTO and checks that `shown_reason` equals `render_reason(facts)`, then applies factual checks only to `observed_play`. An `explicit_interest` fact therefore passes even when its facet was never declared, its preference revision is wrong and its candidate feature hash is unrelated. Renderer agreement establishes consistency of prose and supplied facts, not support by the actual declaration/candidate.

A focused synthetic probe used the existing pure pipeline fixture, replaced an explicit-interest fact with `facet_id='not-declared'`, revision `999` and `candidate_feature_hash='wrong-feature'`, and rerendered the reason. `audit_run` returned **unsupported_claims=0, lineage_violations=0 and explicit_preference_violations=0**. The existing altered-prose test does not cover a mutually consistent false fact and reason.

Validate explicit facts against the frozen current preference declaration, positive interest weight, revision, candidate identity/feature hash and actual candidate facet; reject unsupported kind/source combinations. Add a synthetic regression that changes both fact and prose and requires a nonzero audit. This is required for trusting the reported zero unsupported-claim gate; it does not require reranking the preserved outputs or changing production policy.

### R6b-E2 — [P2] Preserve earlier known status across later exposures and editions

`backend/src/hyperion/evaluation/metrics.py:62`–`:73`: eligibility removes each `already_known=True` row independently, then accepts a later row for the same app with `already_known=False`. It never reconciles prior awareness across the supplied history or frozen edition groups. That violates A3's requirement that known status cannot later become an unexpected win.

A focused synthetic probe supplied a saved-visible, attributed known report for app 10 on run `r1`, followed the next day by a saved-visible, attributed unexpected started report for app 10 on run `r2`. With complete explicit grouping, the function returned **acted_unexpected_titles=1 and eligible_reports=1**.

Use a chronological awareness record keyed by app and, where explicitly annotated, title group. Earlier known testimony must fence later unexpected-win eligibility across runs/editions. Reject inconsistent later unknown declarations or retain the earlier known status. Preserve a legitimate earlier unexpected action when a later exposure is naturally known; future knowledge must not retroactively rewrite that earlier result. Add same-app and explicitly grouped-edition regression cases. Keep unannotated semantic counts unavailable and keep the basic app-ID counter unchanged.

## Minor findings

- `docs/superpowers/execution/2026-10-15-hyperion/r6b-report.md:43` still says the target remains active, and `:77` labels the definitive gate “running”, despite the completed failure/cleanup record at `:116` and `:152`. Remove these draft remnants so status is consistent throughout; the lead status and substantive failure disclosure are already correct.

## Cannot verify / remaining gates

- The supplied patch contains evaluator/tests/report, not the private measurement harness or protected physical/HTTP receipts. The reported **224.0546875 MiB storage pass** and **GET p95 546.6575 ms / POST p95 8237.2310 ms failures** are explicitly qualified report evidence, not independently rerun results from this review. Both HTTP limits remain failed; the separate production performance owner must resolve that P1 gate before M2. No host-cause inference or threshold waiver is justified.
- No SQL dump or 900-output archive exists after teardown (`r6b-report.md:150`), so individual measured-run lineage cannot be independently reconstructed from this review package. This limitation is disclosed, not concealed by the separate 45 offline outputs. Do not repeat the fill to manufacture missing evidence.
- Original private payload bytes, protected ACL/ignore state, before/after 58-file comparison integrity and actual test/static/scanner receipts were not opened. Their hashes/counts and the 19-test SQL-inclusive plus 27-test grouping results are reported evidence. The report's disclosed hook scanner-PATH warning is accompanied by explicit verified-executable scans; it is not evidence of an unscanned pass.
- Q1 aggregate/browser acceptance, Q2 final package/restore/runtime qualification, Q3 actual Steam use and M3 prospective outcomes remain separate. Zero human outcomes, absent relevance labels, 111/121 original catalog support and 0/720 edition annotations cannot establish efficacy, semantic edition uniqueness or release acceptance.

## Review checks and quality verdict

Focused unchanged-producer checks were limited to named risks: `recommender/policy.py` and `pipeline.py` for audit score/preference semantics; `channels.py` for fresh affinity projection after interventions; `recommender/retrieval.py` for SQL predicate/order/page correspondence; `decision/evidence_rules.py` for the renderer-versus-fact-support distinction; and `evaluation/export_baseline.py:232` for the reused output ACL helper. No unrelated producer crawl or Git commands were performed. The unavailable requested name `current-coordinator-seam-decisions.md` was resolved to the actual `coordinator-seam-decisions.md` referenced by the brief.

Only two synthetic read-only probes ran, both against the selected checkout with the supplied secure interpreter, selected PYTHONPATH and bytecode writes disabled. They used no database, network, private history or model runtime; both exited 0 and reproduced the findings above. The patch was read in bounded sections; one tool-truncated test section was recovered from the supplied package, without rereading changed source files separately.

**Task quality: Needs fixes.** The separation of storage adaptation from canonical policy, meaningful SQL parity test and honest failed-gate disclosure are sound. Close R6b-E1/E2 with focused regressions before accepting the evaluator; retain the independently owned HTTP failure and all study/release qualifications.

## Fix round 1 — scoped closure

**Spec compliance: Approved for the reviewed evaluator fixes.** Reviewed only R6b-E1/E2, stale status wording and important breakage introduced by their fix, from `0579b67cce6e9d13d80c1bf3bfb5d047554c3db9` to clean reported head `2419188d931412476c61236137eb43bc581cffa6`. Verified the narrow package SHA256 `3c91868fa92a741f5ca036931dd4e856bbb6495d4001fc6d78e4ae6a4e9d2994` and updated C report SHA256 `17575b55d31cccfb3db06e00f3040daa306158d42430a26d23408f43591f9a9d`. This closure supersedes the initial Needs fixes verdict for these findings only.

- **R6b-E1 — ADDRESSED.** `backend/src/hyperion/evaluation/runner.py:227` now rejects unsupported fact kind/source pairs and validates explicit-interest facts against positive current declaration weight, strict integer revision matching both frozen revision fields, actual candidate/trace/app identity, recomputed feature identity, real candidate facet, displayed facet and absence of observed app IDs. Consistent false facts/prose can no longer bypass these checks. `backend/tests/evaluation/test_review_regressions.py:51` mutates each provenance component and rerenders the reason; `:75` covers neutral/averse declarations, and `:83` checks unrelated candidate and stale current declaration identity. The supported explicit-interest control at `:31` guards against rejecting valid facts.
- **R6b-E2 — ADDRESSED.** `backend/src/hyperion/evaluation/metrics.py:68` keys prior awareness by app and only explicitly supplied edition group. `:74` computes chronological earliest awareness/known testimony before attribution filtering; `:83` fences later exposures independently of list order. Later known testimony does not invalidate an earlier unexpected response, and a follow-up preserving its original exposure/awareness remains eligible. `backend/tests/evaluation/test_review_regressions.py:115` covers earlier known testimony without attribution across the same app and grouped editions; `:125` preserves the earlier valid win despite future-known testimony; `:133` checks introduction/follow-up behavior; `:146` keeps independent and unannotated identities separate. The basic app-ID counter and nullable semantic counts are unchanged.
- **Stale status wording — ADDRESSED.** `docs/superpowers/execution/2026-10-15-hyperion/r6b-report.md:43` now records teardown after the completed latency failure; `:77` explicitly labels storage PASS / HTTP FAIL. Source identity and cleanup wording consistently distinguish the completed measured source from evaluator-only corrections.

**New important issues in this fix: None found.** The added checks remain evaluator-only, reuse frozen facts and do not introduce a scorer, ranking changes, inferred title groups, retrospective human outcomes or a release claim. The tests cover the original reproductions plus valid-input and chronology controls.

**Verification scope:** Read the supplied narrow package once; no source/Git mutations, private payload reads, new probes, suite repetition, SQL/model/900-run/HTTP replay or producer recrawl. The author's reported 14 RED failures plus 4 controls, 18 focused GREEN regressions, 45 pure evaluation passes and statics are consistent with the added tests and bounded changes; they were not independently rerun. Reported audit-v3 checks on the same 45 saved outputs/input hashes, 432 explicit-interest and 288 overlap facts, unchanged 45/58/21 artifact hashes and 135 producer blobs remain protected report evidence, not independently opened private evidence.

**Task quality: Approved for scoped closure.** Both original evaluator defects are addressed without changing the basic metric contract, preserved outputs or production policy. The 0/720 semantic annotation gap, absent human efficacy evidence, unavailable 900-output archive and separate failed HTTP P1 gate remain unchanged; M2/release acceptance remains false and no latency threshold is waived.
