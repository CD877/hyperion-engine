# Complete PlayStation profile implementation plan

> Execution: independent metadata/UI domains may run in parallel under dispatching-parallel-agents; integrate and verify once, with one fresh final review. User directly authorized the scope and existing private-app update.

**Goal:** Include every imported PlayStation game in useful profile/recommendation evidence and make the interface understandable without technical knowledge.
**Architecture:** Retain matched catalog contributions, add immutable platform-native sources in profile JSON, and project both through the same affinity/ranking policy. A primary-source public metadata registry enriches current unmatched titles. UI uses existing/additive fields with progressive disclosure.
**Tech stack:** Python/PostgreSQL/SQLAlchemy/pytest; Next.js/React/TypeScript/Vitest.
**Spec:** docs/superpowers/specs/2026-10-19-complete-playstation-profile-design.md

## Global constraints
- No fake Steam IDs, remake substitution or fabricated playtime/ownership. All current101 genuine game records represented; actual media excluded.
- Current account/incarnation isolation, immutable historical reports, per-source freshness and quota/replay behavior preserved.
- Existing private localhost deployment only, no new credentials or external private-data export.
- Only useful human-readable information visible by default; advanced details isolated, important errors/actions still visible.

## Task 1: Public PlayStation metadata
- [x] Research the 20 unique unmatched games, five additional unknown-category titles and FIFA 15 found only in trophy history using publisher/developer/PlayStation primary sources.
- [x] Add metadata module with the exact dataclass/lookup functions from spec; conservative genres/tags and provenance URLs; no fuzzy aliases or inferred personal preferences.
- [x] Test normalization, remake distinctions, unknown names, and known-game recognition. Record sources in a small metadata notes doc.

## Task 2: Platform-native evidence
- [x] Write failing tests: Bloodborne-only history contributes soulslike/action-RPG interests and favors relevant candidates; no fake catalog rows/IDs/Steam links; all listed titles included; true media excluded; unknown categories accepted only with validated game identity.
- [x] Add a trophy-only history supplement with conservative collection/alternate-name deduplication and no inferred duration or recent play.
- [x] Add immutable platform source contract to PlayerProfile JSON and default-compatible hydration. Capture retained provider history, dedupe matched/native sources conservatively, enrich with Task1 metadata and locally verified embeddings.
- [x] Extend affinity projection, retrieval/ranking reasons, profile output and counts. Filter source recency at request time and finalization; preserve owner fences and old snapshots. Bump builder/policy identities.
- [x] Add source-aware summary observations/status counts/optional title examples per spec and update profile freshness to consider PlayStation independently from Steam.
- [x] Verify backend targeted suites and types; report exact commands/results and integration limitations.

## Task 3: Friendly profile and recommendation interface
- [x] Simplify profile heading/layout with a compact summary and strongest interests. Keep sources truthful, show helpful examples, move measurements/unknown fields/versions into Advanced details.
- [x] Simplify PlayStation/Steam connection panels; history and trophies collapsed; sync/errors visible; diagnostics/credentials/renew/disconnect separate from daily actions. Refresh profile after connection changes.
- [x] Simplify recommendation sidebar/details and repeated disclaimers while preserving platform/access cautions where needed. Hide settings that do not meaningfully change behavior.
- [x] Add meaningful regressions for collapsed advanced content, account/error states and console-source copy. Run frontend tests/typecheck/lint/build.

## Task 4: Integrate, review and release
- [ ] Resolve interface mismatches, run full backend/frontend verification and inspect responsive live views.
- [x] Fresh whole-change review against base89607d; fix Important/Critical issues with regression coverage.
- [ ] Commit clean revision, build pinned backend/web images, update existing private stack and smoke-test.
- [ ] Verify live 101 genuine game records contribute, console-only sources appear in profile/recommendation evidence, main UI is plain-language, details remain accessible. Keep current account and data. Remove only disposable test stacks.

## Review focus
- New platform sources must change actual candidate ranking and citations, not only summary counters.
- Sparse/future metadata and same-name remakes must not produce false matching or fabricated traits.
- Stored and current projections must share rejection/freshness rules; disconnect/recreated accounts cannot retain active source support.
- UI must not hide actionable errors, source/platform warnings or privacy controls while removing clutter.
- Profile counts/hours must not double-count Steam overlap or regional PS4/PS5 records or imply a license.
