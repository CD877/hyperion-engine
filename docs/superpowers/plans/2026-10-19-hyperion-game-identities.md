# Hyperion Game Identity Implementation Plan

> Execution: the user explicitly approved implementation. Use the existing isolated private-release checkout; no additional approval gate. Backend identity work and frontend identity presentation are separate domains under the parallel-agent skill. Parent owns integration, private release and proof.

**Goal:** Give all listed games permanent Hyperion identities without damaging provider history or conflating editions.
**Architecture:** Add normalized game/release/reference identities while preserving legacy relational keys and immutable history. Expose live identity metadata beside recommendation snapshots and account-scoped PSN data.
**Tech Stack:** existing Python, SQLAlchemy, PostgreSQL, Next.js; no new dependencies.
**Spec:** docs/superpowers/specs/2026-10-19-hyperion-game-identities-design.md

## Global constraints
- Permanent UUID-backed hyp_g_ / hyp_r_ IDs; old app_id/catalog_id remain compatibility keys.
- Separate remakes, editions and platform releases; no fuzzy/IGDB-only merging.
- Raw history/trophies and immutable saved feature/profile/report payloads remain unchanged.
- Keep account isolation, privacy export/erasure, ownership uncertainty and unlimited testing refreshes.
- Private local deployment only; no credentials output, public deployment or history deletion.

## Task 1: Durable identity model and provider mapping (backend)
Files: new models/game_identity.py, catalog/identities.py, migration0016; model registration; catalog/store.py, playstation.py and other actual insert paths; PSN ingestion/service as needed; privacy projections if adding private bindings. Tests in catalog/data/psn identity-specific files.
- [ ] Add RED tests for populated migration/backfill, all rows covered, repeat/rename stability, concurrent assignment and future inserts.
- [ ] Add schema and idempotent assignment/publication with real Steam refs and typed PlayStation aliases; expose CLI `python -m hyperion.catalog assign-identities` with non-sensitive aggregate output.
- [ ] Add RED tests for originals/remakes, base/complete/director editions, PS4/PS5, ambiguous source titles, trophy associations and media exclusion; implement conservative mappings and durable source identities.
- [ ] Validate account scoping/export/erasure for any private associations. Keep raw evidence and historical payload hashes unchanged.

## Task 2: Usable API and compatibility (backend)
Files: catalog/identity_contracts.py; routes/catalog.py; main registration; recommendation_runs/service.py; private_api_contract.py; PSN service; shared fixture; relevant tests.
Contract: `CatalogIdentityOut` contains `hyperion_game_id: str`, `releases: list[ReleaseIdentityOut]`, and `legacy_app_ids: list[int]`. Each release has `hyperion_release_id: str`, `name: str`, `platforms: list[str]`, `provider_references: list[ProviderReferenceOut]`. Each reference has provider (steam/playstation), namespace and external_id. All prefixes/UUIDs validated; no unreviewed URL construction.
`RunEnvelope.catalog_identities: dict[str,CatalogIdentityOut] = {}` is live optional metadata keyed by legacy decimal app_id. PSN response records add nullable hyperion_game_id/hyperion_release_id, with unresolved associations explicit. Resolver route `GET /catalog/games/{hyperion_game_id}` is authenticated and read-only.
- [ ] RED: old snapshots hash/read unchanged, new response has real lookup metadata, invalid/unknown resolver IDs rejected, native refs never look like Steam IDs.
- [ ] Implement resolver, live envelope lookup and source-response annotations; update shared producer fixture.
- [ ] Run backend focused/integration tests, Ruff and mypy; hand off disposable environment exclusively to parent.

## Task 3: Advanced identity presentation (frontend)
Files: frontend/src/lib/decision-api.ts and related types/validators; decision-report-client.tsx or focused component; tests.
Consumes Task2 contract; no edits to backend or generated shared fixture.
- [ ] RED: additive identities validate, malformed prefixes/UUIDs/references fail, legacy missing map remains supported.
- [ ] Show concise Hyperion ID and edition/platform identity rows within existing collapsed Advanced details. Keep primary cards unchanged and provider labels accurate.
- [ ] Run frontend suite/types/lint; parent production image build supplies build check.

## Task 4: Integration, review and private release (parent)
- [ ] Record pre-change aggregate/fingerprint baseline without credentials or private history export.
- [ ] Integrate contracts and run appropriate combined checks; independent whole-change review and bounded repairs.
- [ ] Commit clean source, build pinned images, backup with writers stopped, additive migration, explicit backfill, repeat idempotency check, private health checks.
- [ ] Live resolver/PSN/recommendation verification, compare baseline, confirm unlimited refresh; clean disposable test stack and record release proof.

## Review focus
- Every production insertion path gets IDs; concurrent/repeated assignment cannot rotate or duplicate them (Task1).
- Same-name originals/remakes and differently named editions cannot be silently reclassified (Task1).
- Trophy-set to title ambiguity does not create false release ownership (Task1).
- Added live metadata cannot change saved snapshot hashes or break old client fixtures (Task2/3).
- Account replacement, export and erasure cannot expose another account's bindings (Task1/2).
