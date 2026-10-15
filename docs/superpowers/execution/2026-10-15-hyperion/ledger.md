# Hyperion private-release execution ledger

Plan: [master](../../plans/2026-10-15-hyperion-delivery-master.md). Authority: [design](../../specs/2026-10-15-trustworthy-hyperion-design.md), with [binding amendments A1–A9](execution-amendments.md) prevailing over conflicting older packet text. Contracts: [index](contracts-index.md). Scratch recovery ledger: [.superpowers/sdd/2026-10-15-hyperion-delivery-master/progress.md](../../../../.superpowers/sdd/2026-10-15-hyperion-delivery-master/progress.md).

## Approval and identity

Dennie approved the full delegated private-release plan on 15 October 2026 and continuous execution without routine approval stops. Independent [architecture](architecture-challenge-report.md) and [product](product-challenge-report.md) pressure tests are complete; coordinator rulings A1–A9 are recorded in the binding amendments before affected implementation contracts freeze. No further plan-approval gate remains. This P0 slice is setup/docs/baseline only.

- Source: X:\Projects\Hyperion, main, 94e5559f1c0a45e275d0f92435c24511aa4da71a (verified, two commits ahead of cached origin/main).
- Integration: X:\Projects\Hyperion-worktrees\private-release, codex/hyperion-private-release.
- Plan commit: aa752608475d0bb7755853ac1d2982cb8e52f636 (exactly seven reviewed planning documents).
- Original untracked validation-log.md and all original planning files preserved. No reset, push, migration, ingestion, live DB mutation or product behavior change.
- Applicable project guidance: CLAUDE.md; no AGENTS.md found in source tree or X:/Projects/X:/ ancestors. Approved design supersedes its listed old heuristics; handoff/security reconciliation remains Q3-owned.
- Native worktree tools cannot select X: from C: staging; approved CLI fallback used after checking target/branch absence and exact baseline. Initial restricted Git failed; explicit approved escalation allowed verified access.

## P0 task record

| Field | Value |
|---|---|
| task_id / owner | P0 / execute_p0 |
| state | Accepted: setup/baseline done with recorded baseline concerns |
| dependencies | Owner-approved packet; completed pressure-test rulings bind subsequent work |
| base/reviewed head | 94e5559f1c0a45e275d0f92435c24511aa4da71a / 0d10430934803a3e598af1ad914444228ad190dc; packet aa752608475d0bb7755853ac1d2982cb8e52f636 |
| worktree | X:\Projects\Hyperion-worktrees\private-release |
| files | Seven planning docs; ledger.md; contracts-index.md; p0-report.md; ignored SDD workspace |
| checks | See p0-report.md for commands, exits and actual results |
| review verdict | [Independent P0 review](p0-review.md): spec PASS; quality PASS with recorded baseline concerns; no important blocker. Prior independent plan review remains closed; seven packet blob identities match. |
| concerns | gitleaks absent: pre-commit warned secret scan skipped; only reviewed docs committed. Required full SQL/ingestion tests held until D1 guard replacement. |

## D0 integration and active handoffs

D0 is complete after one fix/review round. [Independent review](d0-review.md) closure: spec PASS, task quality Approved, no remaining fix finding. The original fail-open enumeration finding is retained in the review for history and superseded by its closure addendum. [Implementer evidence](d0-report.md) records the six helper regressions and 33 passing focused tests after the fix; initial SQL/ingestion evidence includes 63 passes plus the unchanged zero-Steam-ID baseline failure. The latter remains D1b-owned; a fully green application suite is not claimed. gitleaks remains unavailable and its release scan is Q3-owned.

| Exact reviewed D0 commit | Integrated commit |
|---|---|
| d2cf3b494a4090236cb322aceb331282c743ef2c | 3abcecb6ab39f2f47cf4a684eb83f69bf7c5a90d |
| b092486a45aab1139ed0b3c0903e497e2116f696 | 227fd0c9df93df7c7ac2d3fc1a037ecff0a2e557 |
| 06bdffbfbcf98ac50daaafbe8cf14198febc464f | 74cfa3eae43b8522ef33e7c5c6117666be976f78 |

The cherry-picks applied without conflicts. A fresh diff comparison confirms all D0 helper/test/runbook/report content exactly matches reviewed 06bdffbf; committed whitespace checks pass. No concrete merge risk justified rerunning the already passing same-content tests. Integration performed no source database operation and changed no product module or migration.

The D0 handoff was consumed by R6a: reviewed schema0009 SQL tests and the completed read-only source capture are now independently accepted; see the R6a record below. [Runbook](../../../runbooks/disposable-test-data.md) defines generated environment handling, schema target selection and checked teardown. Downstream writers may independently adopt the exact three reviewed D0 commits above, in that order, in their own worktrees; they must preserve their local work and must not invent a second guard. R6a completion and restricted artifact transfer are recorded separately below.

One combined D1a/R2a agent is active in X:\Projects\Hyperion-worktrees\contracts-schema, branch codex/hyperion-contracts-schema, from 3c0a0609d8b35bb5a65ec270d3f60a6c2c138433. It owns the coordinated contracts/schema prefix and must carry binding A1–A9 into the producer contract/fixture. Verified R6a completion has now cleared the baseline barrier for authorized isolated product development and migrations. Live migration/sync remains an explicit deliberate command; no implicit checkout/database target change is allowed.

## R6a acceptance and preserved baseline

R6a is COMPLETE. [Independent review](r6a-review.md): spec PASS and task quality Approved through dc866229e9698cc6f5acc8b5a5812dfc55d99d4e; final report-only source commit f8091a8f42ae5cb716c13dbd05c7ee22771718f5. Integrated as 4aeb2e0aea2267da538b83a67aad75da39211281 and 6d676b114b85245d02266e58bb97d28a0f1bad0a, without duplicating D0. [Capture report](r6a-report.md) records 10 focused SQL passes and 492 backend passes plus the two known baseline failures. [Integration verification](r6a-integration.md) records exact reviewed code, completed-manifest provenance and restricted artifact transfer; no passing same-content tests were repeated.

The 22 private artifacts were copied from baseline-export to the exact same backend/evaluation/local/2026-10-15 path in private-release. Current-account/SYSTEM-only access was established and checked before private writes, all 22 file ACLs were checked after copy, and all 21 payload hashes/byte sizes plus completed manifest hash were independently verified. Total payload bytes 118116017; manifest SHA-256 1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f. Artifacts remain ignored and untracked; source worktree/capture is preserved. No raw payload is recorded here and no source DB mutation occurred.

Provenance is complete schema0009, original product SHA 94e5559f1c0a45e275d0f92435c24511aa4da71a, exporter SHA dc866229e9698cc6f5acc8b5a5812dfc55d99d4e. Catalog 19,219; owned 121; supported catalog/vector titles 111/121 (91.7355%); playtime-weighted support 96.8767%; 10 missing owned support remains unknown and validates A6 admission work.

Baseline barrier: CLEARED for authorized isolated product development and migrations. Live migration or sync still requires an explicit deliberate command in the selected owning task and target; no implicit verification/product/database target change. M0 still awaits independently reviewed D1a/R2a producer contracts. gitleaks and the two reviewed documentation EOF whitespace warnings remain Q3-owned; known zero-Steam-ID validation and anonymous rate-limit baseline failures remain D1b/Q1-owned. No release-readiness or human-efficacy claim follows from this baseline.

## Preflight ownership and interface table

These rows reuse the master ownership map and independent plan review; they do not redo the design review. Product contract files remain planned until their producer lands. The shared D0 DB guard/fixtures are now implemented and accepted as recorded above.

| Producer / consumer task(s) | Shared file/interface and sole writer | Preflight result |
|---|---|---|
| D1a / all DB tasks, Q1, R6a harness | Alembic revisions/ORM schema; D1 schema lane | One linear schema lane; R6a baseline captured and accepted, live migration still explicit and deliberate. D0 has replaced the destructive ingestion fixture with the accepted shared guard/fixtures (review H2); D1a reuses that boundary. |
| D1 / R1, D1b, D3, U2 | profile/contracts.py; D1 | Immutable ProfileSnapshot and versions; R1 builder only wired at final integration. |
| D2 / R2b, R3, D3, U2, U4 | preferences/contracts.py; D2 | Explicit revision/state precedence; freeze before dependent consumers. |
| R2a / D1a, D3, R2b/R3/R4, U3 | recommender/contracts.py; R2a | Shared pure DTOs; agreement and review before dependent implementation. |
| R1 / D1, U2 | profile evidence projection / routes/profile.py; D1 owns route | R1 provides projection and evidence fixture; no two route writers. |
| R3/R4 / D3, U3 | recommender/run_adapter.py generator; R lane; run routes / legacy HTTP adapters; D3 | Frozen generate_ranked_run seam; D3 uses stub until final integration. |
| Data tasks / integration | main.py registrations; data/integration serial writer | Small patches handed over; no concurrent shared-file edits. |
| D1a/D2/D3/D4/D5 / U1-U4 | private-api-v1.json producer D; frontend/src/lib/api.ts writer U1 then serial handoff | Consumer clones shared fixture; no competing wire schema. |
| D0 (D1a prefix) / Q1 and task owners | accepted backend/tests/db_guard.py and db_fixtures.py; CI orchestration later Q1 | Exact hyperion_test_<12 lowercase hex> plus matching Compose project/sentinel; no live/fallback config. Reuse reviewed tooling. |
| U3 / U4 | decision-card.tsx serial U3 then U4 | U3 display completes before U4 event controls. |
| All tasks / Q3 | SECURITY.md/release notes Q3; PM/old master/CLAUDE handoff release docs agent | Factual task amendments handed over; old claims not completion evidence. |
| R6a / R1/R2, D1 real sync/migration | schema0009 exporter and old engine baseline; R6a | Standalone read-only snapshot complete and accepted before behavior/data changes; no future D5 dependency (review M1). |
| D1/D3/D5 / U1-U4, Q1 | auth_generation/incarnation and final-write fencing | Review H1 lifetime fence required across sessions, jobs, run generation and frontend scope. |
| D3 / U3/Q1 | RunEnvelope quota/current-input freshness | Review M2/M3 distinguish live metadata from immutable content; free deduplicated regeneration after corrections. |
| D1b / U1/Q1 | achievement continuation/coverage | Review M4 requires 121-app retry/restart/two-cycle proof; partial slice cannot claim full freshness. |

Task-text consistency reuses the recorded independent review (all six findings closed); coordinator pressure-test rulings A1–A9 are now binding and must be reflected in producer contracts/fixtures before dependent work. Every master task is accounted for below, with its current preflight state rather than an implementation verdict.

| Task | Consistency / readiness record |
|---|---|
| P0 | Accepted by independent spec/quality review through 0d104309; setup-only boundaries met, baseline concerns retained. |
| D0 | Complete; one fix round, independent spec PASS/quality Approved through 06bdffbf; integrated through 74cfa3e; helper/test contents match reviewed source. |
| D1a | Active combined D1a/R2a agent in contracts-schema from 3c0a060; reuses accepted D0 guard; H1/H2 and A1–A9 contracts/schema prerequisites apply. |
| R2a | Active with D1a in one contracts-schema agent from 3c0a060; one agreed producer contract/fixture before dependent implementation. |
| R6a | Complete; independent spec PASS/quality Approved, manifest and 22-artifact transfer verified; integrated through 6d676b1. Baseline barrier CLEARED; source capture preserved. |
| D1b | R1 final builder integration and M4 continuation proof required; owns unchanged zero-Steam-ID validation baseline failure. |
| R1 | R6a baseline and immutable contracts precede behavior changes. |
| D2 | Sole preferences/state producer; revision contract precedes consumers. |
| R2b | R1/D2/R2a precede channels. |
| U1 | Producer fixtures precede transport; real sync proof follows D1b. |
| R3 | R2b/D2 precede policy; generator seam shared with D3. |
| R4 | R3 precedes reasons; no fabricated confidence. |
| D3 | Frozen contracts allow stub generation; final proof requires R3/R4. |
| D4 | D3 event attribution precedes outcomes. |
| D5 | All data producers precede complete export/erasure proof. |
| U2 | U1/R1/D2 precede profile; privacy controls integrate after D5. |
| U3 | U1/D3/R4 precede current/history UX; M2/M3 closure applies. |
| U4 | U3/D2/D4 precede feedback/state UI; serial card ownership. |
| R6b | Same frozen corpus after R1-R4/D3/D4. |
| Q1 | Early harness after contracts; complete gate after core implementation; owns known anonymous rate-limit baseline failure. |
| Q2 | Packaging after process/data seams; final smoke after Q1. |
| Q3 | One release evidence/reconciliation gate after Q1/Q2/R6b; unavailable gitleaks and two reviewed documentation EOF whitespace warnings remain outstanding. |
| U5 | Optional post-M2; does not delay core. |
| R5a | Disabled semantics pilot after M2/R6 harness; D schema lane. |
| R5b | Disabled series pilot after M2/R6 harness; reviewed fixtures allowed. |
| R6c | Human outcomes after M2; agents cannot fabricate study completion. |

## Queue and rulings

Complete: reviewed D0 infrastructure through 74cfa3e and R6a implementation/capture through 6d676b1; completed manifest and restricted transfer verified. Baseline barrier CLEARED for authorized isolated development/migrations; live migration/sync stays explicit, deliberate and target-bound. Running: combined D1a/R2a contracts/schema agent in contracts-schema from 3c0a060. M0 awaits its independently reviewed producer contracts/fixtures incorporating A1–A9; no competing definitions. Downstream writers may adopt the exact reviewed D0 sequence recorded above.

Ruling: Record baseline failures and assign their downstream owner without asking routine permission — explicit user approval and P0 brief override skill baseline-stop suggestion — cost if wrong: later implementation starts with a documented existing defect rather than a clean check.

Ruling: The task-brief script only parses numeric Task headings, whereas this approved packet uses D1/R6 task IDs — extract each exact named task section with PowerShell plus shared contract/global constraints into a per-task scratch brief; do not rewrite approved plan headings — cost if wrong: a manual extraction requires parent verification of section boundaries.


P0 baseline: 271 backend targeted tests passed; ruff lint/format passed; mypy passed on 80 source files. Frontend 16 tests passed; types/lint/build passed; format check failed on 11 unchanged baseline files (owners in report). Source schema read-only query returned 0009. Full SQL intentionally held for D1a guard. Product source and lockfiles unchanged.
