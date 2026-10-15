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

## Preflight ownership and interface table

These rows reuse the master ownership map and independent plan review; they do not redo the design review. All contract files below are planned, not asserted present.

| Producer / consumer task(s) | Shared file/interface and sole writer | Preflight result |
|---|---|---|
| D1a / all DB tasks, Q1, R6a harness | Alembic revisions/ORM schema; D1 schema lane | One linear schema lane; no live migration before R6a baseline. Existing destructive ingestion fixture must be replaced first (review H2). |
| D1 / R1, D1b, D3, U2 | profile/contracts.py; D1 | Immutable ProfileSnapshot and versions; R1 builder only wired at final integration. |
| D2 / R2b, R3, D3, U2, U4 | preferences/contracts.py; D2 | Explicit revision/state precedence; freeze before dependent consumers. |
| R2a / D1a, D3, R2b/R3/R4, U3 | recommender/contracts.py; R2a | Shared pure DTOs; agreement and review before dependent implementation. |
| R1 / D1, U2 | profile evidence projection / routes/profile.py; D1 owns route | R1 provides projection and evidence fixture; no two route writers. |
| R3/R4 / D3, U3 | recommender/run_adapter.py generator; R lane; run routes / legacy HTTP adapters; D3 | Frozen generate_ranked_run seam; D3 uses stub until final integration. |
| Data tasks / integration | main.py registrations; data/integration serial writer | Small patches handed over; no concurrent shared-file edits. |
| D1a/D2/D3/D4/D5 / U1-U4 | private-api-v1.json producer D; frontend/src/lib/api.ts writer U1 then serial handoff | Consumer clones shared fixture; no competing wire schema. |
| D1a / Q1 and task owners | shared DB guard first D1a; CI/shared fixtures later Q1 | Exact hyperion_test_<12 lowercase hex> plus matching Compose project/sentinel; no live/fallback config. |
| U3 / U4 | decision-card.tsx serial U3 then U4 | U3 display completes before U4 event controls. |
| All tasks / Q3 | SECURITY.md/release notes Q3; PM/old master/CLAUDE handoff release docs agent | Factual task amendments handed over; old claims not completion evidence. |
| R6a / R1/R2, D1 real sync/migration | schema0009 exporter and old engine baseline; R6a | Standalone read-only snapshot before behavior/data changes; no future D5 dependency (review M1). |
| D1/D3/D5 / U1-U4, Q1 | auth_generation/incarnation and final-write fencing | Review H1 lifetime fence required across sessions, jobs, run generation and frontend scope. |
| D3 / U3/Q1 | RunEnvelope quota/current-input freshness | Review M2/M3 distinguish live metadata from immutable content; free deduplicated regeneration after corrections. |
| D1b / U1/Q1 | achievement continuation/coverage | Review M4 requires 121-app retry/restart/two-cycle proof; partial slice cannot claim full freshness. |

Task-text consistency reuses the recorded independent review (all six findings closed); coordinator pressure-test rulings A1–A9 are now binding and must be reflected in producer contracts/fixtures before dependent work. Every master task is accounted for below, with its current preflight state rather than an implementation verdict.

| Task | Consistency / readiness record |
|---|---|
| P0 | Accepted by independent spec/quality review through 0d104309; setup-only boundaries met, baseline concerns retained. |
| D0 | Running in test-db-boundary from d456a59d; infrastructure prefix of D1a; isolated guard/schema0009 fixture only, independent review pending. |
| D1a | H1/H2 and contracts freeze prerequisites recorded; early isolated harness may precede full fixture work under parent ruling. |
| R2a | Contract collaboration before either D1a/R2a contract commit. |
| R6a | Running in baseline-export from 0d104309; preserved old engine/read-only schema0009 export; D0 target required before SQL proof/capture. No baseline completion claimed. |
| D1b | R1 final builder integration and M4 continuation proof required. |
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
| Q1 | Early harness after contracts; complete gate after core implementation. |
| Q2 | Packaging after process/data seams; final smoke after Q1. |
| Q3 | One release evidence/reconciliation gate after Q1/Q2/R6b. |
| U5 | Optional post-M2; does not delay core. |
| R5a | Disabled semantics pilot after M2/R6 harness; D schema lane. |
| R5b | Disabled series pilot after M2/R6 harness; reviewed fixtures allowed. |
| R6c | Human outcomes after M2; agents cannot fabricate study completion. |

## Queue and rulings

Running: D0 guarded disposable test infrastructure and R6a standalone baseline preparation in their isolated worktrees. Integrate only after their independent reviews; R6a captures/tests against reviewed D0 tooling. Verified baseline completion must precede live migrations, sync or profile/ranking behavior changes. Next contract producers D1a/R2a must incorporate A1–A9 in one agreed schema/fixture; no competing definitions.

Ruling: Record baseline failures and assign their downstream owner without asking routine permission — explicit user approval and P0 brief override skill baseline-stop suggestion — cost if wrong: later implementation starts with a documented existing defect rather than a clean check.

Ruling: The task-brief script only parses numeric Task headings, whereas this approved packet uses D1/R6 task IDs — extract each exact named task section with PowerShell plus shared contract/global constraints into a per-task scratch brief; do not rewrite approved plan headings — cost if wrong: a manual extraction requires parent verification of section boundaries.


P0 baseline: 271 backend targeted tests passed; ruff lint/format passed; mypy passed on 80 source files. Frontend 16 tests passed; types/lint/build passed; format check failed on 11 unchanged baseline files (owners in report). Source schema read-only query returned 0009. Full SQL intentionally held for D1a guard. Product source and lockfiles unchanged.
