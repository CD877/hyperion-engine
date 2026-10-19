# Connected recommendations implementation

**Goal:** Make imported PlayStation history affect suggestions and library classification, and make explicit refresh present alternatives.
**Architecture:** A read-only projection maps retained PSN evidence onto catalog identities, consumed by profile building and captured ranking inputs. Existing ingestion revisions invalidate snapshots; immutable run explanations retain platform provenance. Refresh uses previous issued items as a bounded novelty input.
**Tech stack:** Python, SQLAlchemy/PostgreSQL, pytest; Next.js/React/TypeScript, Vitest.
**Spec:** docs/superpowers/specs/2026-10-19-connected-recommendations-design.md

## Task 1: Project connected history into profiles and input identity

Files: new backend/src/hyperion/profile/connected.py; profile/builder.py, psn/worker.py, psn/service.py; tests/data/test_connected_history.py and tests/psn.
Produces: immutable connected-history projection containing matches, platform playtime/recency, source identity, coverage; builder source contributions; transactional version updates.
Consumes: PSN evidence and catalog names, authenticated owner/incarnation, current account lock.
1. Write pure matching/aggregation tests and database invalidation/isolation tests; run and observe failures.
2. Implement conservative normalization and explicit aliases, excluding media and ambiguity, then integrate matching playtime into profile source contributions with source-aware evidence and version bump.
3. Invalidate on relevant worker writes and disconnect, preserve lock ordering and independent streams. Verify all related tests, lint/types. Expected: tests pass and no mutation of Steam imported rows.

## Task 2: Use connected history throughout ranking and refresh

Files: recommendation_runs/inputs.py, recommender/contracts.py, channels.py, retrieval.py, pipeline.py, run_adapter.py, version.py; tests/recommender and tests/runs.
Produces: unified positive membership, unknown negative coverage preserved, platform provenance in generated explanations, refreshed alternatives and limited-pool note.
Consumes: Task 1 projection; previous saved run scoped to account, mode and scope. Immutable historical content remains unchanged.
1. Add regressions for Steam-known/unknown + PSN presence, discovery filtering, PSN profile affinity, forced-refresh alternatives and exhausted pool.
2. Wire projection into captured inputs; SQL and pure policy use identical scope rules. Persist source labels in existing explanations. Capture latest issued IDs for forced requests only and rank eligible unseen alternatives before repeats; stable normal ranking and idempotent replay.
3. Run recommender, runs, profile and privacy/security relevant suites. Expected: no contradictory scope or source claims, invalidation works for existing imports.

## Task 3: Correct UI claims, verify and release

Files: frontend decision-report client, decision-card/options, playstation-panel, profile-evidence/evidence-display as needed; tests; docs/runbooks/playstation-connection.md.
Produces: truthful library/history labels, source-aware cards and profile provenance, matching coverage and media counts, refresh fallback explanation.
Consumes: backend generated explanation and PSN status projection. Old saved items remain renderable without invented platform claims.
1. Add failing UI tests for PSN cards and absence/ownership wording; implement consistent labels and visible matching coverage.
2. Run relevant then complete backend/frontend suites, types/lint/build; inspect changes with fresh reviewer. Fix important findings with reproducing tests.
3. Commit clean revision, build pinned images, update existing private stack, smoke test. Verify real account recommendations now use PSN support, known PSN matches never appear in discovery, and explicit refresh produces alternatives. Preserve no-push/no-merge scope.

## Review focus

Check edition ambiguity, per-account isolation and disconnect races; false ownership from incomplete coverage; doubled regional/PS4/PS5 playtime and stale recent support; historical schema compatibility; forced request quota/idempotence and repeated-report starvation; user-facing provenance conflicting with persisted facts. Consider test gaps for unmatched console exclusives, private Steam libraries, partial PSN imports and failed refreshes. Do not broaden into a new identity/catalog migration.
