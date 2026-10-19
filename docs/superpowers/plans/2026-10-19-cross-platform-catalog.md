# Cross-platform catalog implementation plan

> Execution: independent registry/backend/UI domains use dispatching-parallel-agents in this existing isolated checkout. Parent integrates, verifies, and requests one whole-change review. User explicitly requested implementation and continuing the private local app; no extra design approval gate is imposed.

**Goal:** Recommend actual PlayStation and PC catalog games using all connected history.
**Architecture:** Retain numeric relational keys with explicit namespaced identities and platform offers; stable negative internal keys for native games never touch Steam. Extend immutable features and saved cards compatibly, filter by availability while retaining full history.
**Tech stack:** existing Python/SQLAlchemy/PostgreSQL/Next.js stack, verified local encoder, no dependencies/credentials added.
**Spec:** docs/superpowers/specs/2026-10-19-cross-platform-catalog-design.md

## Global constraints
- Preserve historical runs/feature hashes, account fences, quota and idempotency. Positive app_id remains real Steam provider ID; negative is internal catalog key only; zero invalid.
- No false original/remake joins, reviews, playtime, ownership or current availability claims. Native records participate without Steam review counts.
- Private local deployment only; public source metadata only; no historical deletion or credentials output.

## Task1: Sourced PlayStation registry (metadata worker)
Files: catalog/playstation_registry.py; tests/catalog/test_playstation_registry.py; docs/runbooks/playstation-catalog.md.
Interface: frozen PlaystationCatalogEntry(catalog_id,name,platforms,tags,source_urls,description='',release_year=None,aliases=(),steam_names=(),cover_url=None), PLAYSTATION_CATALOG tuple; exact lookup helper.
- [x] RED assertions for≥56 sourced entries, all26 prior native identities, discovery exclusives, uniqueness, valid official destinations, PS4/PS5 distinctions, no fake IDs or remake equivalences.
- [x] Implement primary-source verified registry and document sources/coverage.
- [x] Focused tests; report public provenance and omissions.

## Task2: Catalog identities, publication, and canonical backend flow (backend worker)
Files: models/catalog_game.py, catalog_feature.py; migration0015; catalog/{feature_contracts,store,__main__,playstation,seeder-related guards}; recommender/{contracts,channels,pipeline,run_adapter,version}; private_api_contract; recommendation_runs/{inputs,repository,service,compatibility}; profile/connected+builder; routes/library+exclusions; necessary backend tests and fixtures.
Interfaces: ItemOut additive catalog_id:str|None=None, platforms:list[str]=[], store_links:list[StoreLink]=[], cover_url:str|None=None, steam_app_id:int|None=None. StoreLink(provider:Literal['steam','playstation'],url:str). RunContext.platform:Literal['all','playstation','pc']='all'. Native keys signed nonzero ints; namespaced catalog_id unambiguous. Registry consumed fromTask1.
- [x] RED: negative internal key validated only with explicit native identity; old feature hash preserved; old saved run/read/replay; duplicate same-game offers; original/remake kept separate; zero/unknown key rejected.
- [x] Add additive migration, public feature metadata/hash conversion and immutable retention. CLI publish_playstation_catalog idempotent; matched Steam offers merge without duplicates; native rows no fake Steam statistics; use verified local encoding; bump catalog once per meaningful batch.
- [x] RED: PlayStation-only discovery/library candidates, full-history cross-platform interest, platform-filter enforcement, zero-review native candidates, correct membership, bounded retrieval/freshness.
- [x] Integrate candidate identity/availability through canonical capture/rank/finalize/read and source evidence. Fresh versions; preserve old default platform cache keys. No double-counting native history promoted into catalog.
- [x] RED: native save/exclude/completed/dismissal/event replay and exported data; all providers correctly labeled. Guard every Steam-only catalog enrichment/backfill by real provider identity.
- [x] Verify focused backend suites, Ruff/mypy. Own disposable database exclusively, report envfile path without contents for final parent suite and cleanup.

## Task3: Platform-aware interface (frontend worker)
Files: frontend/src/lib/{decision-api,evidence-display,api,...}; components/{decision-card,recommendation-card,decision-settings,...}; app/decision-report; profile/PSN wording; tests only frontend.
Consumes exactlyTask2 ItemOut and RunContext fields. Older report fields absent => Steam defaults only for positive actual app IDs; native missing metadata => no invented links/assets.
- [x] RED: native card name/platform/PlayStation link, no Steam URL/asset, neutral artwork fallback, mixed offers, safe URL validation, save/feedback negative key, old report compatibility.
- [x] Add platform selector all/PlayStation/PC default all, normal request/context/cache state; filter control text plain; use actual offers for links/labels and accurate connected-history labels. Keep advanced details collapsed.
- [x] Remove obsolete Steam-only explanatory copy and eligibility wording where new behavior changes meaning. Handle no results by platform honestly.
- [x] Frontend full suite/typecheck/lint/build; report exact counts.

## Task4: Integration and private release (parent)
- [x] Reconcile contracts; full backend/frontend verification and fixture parity; local model public inputs only.
- [x] Independent whole-change review against5ae8eec; one focused repair wave with regressions.
- [ ] Commit reviewed clean revision, build pinned images, run additive migration and idempotent reviewed catalog publication in existing private stack. Preserve previous config/images and all history.
- [ ] Live verify new PSN catalog count, PlayStation-only recommendation card including unplayed candidate, cross-platform scope/platform filters and history membership, native feedback flow as safe tests, desktop/mobile UI.
- [ ] Cleanup disposable test stack and record exact release proof. Report initial curated coverage honestly.

## Review focus
- Old saved reports and feature hashes must still validate after added fields (Task2 compatibility tests).
- Internal native keys must never enter Steam URLs/API calls (Tasks2/3 provider guards).
- Regional releases/remakes/trophy-only identities must not collide or duplicate profile support (Task2 identity tests).
- Platform filters must affect candidates at retrieval/refill, ranking, cached identity and finalization without dropping history signals (Task2/3 tests).
- Source metadata/publication must remain deterministic, idempotent, bounded and preserve native games without fabricated popularity (Task1/2 tests).

## Pre-release verification

- Independent whole-change review: Ready after destination, history identity, provider-label and legacy type repairs.
- Backend full run: 1,310 passed; two Windows WinError 10055 setup/teardown errors. After host socket recovery, all 57 tests in the affected migration, retention and run-input groups passed. No application assertion failures remained.
- Frontend: 256 tests across 25 files passed against the final shared fixture; typecheck, lint and production build passed. Backend Ruff/format and fresh mypy passed (154 source files).
- Runtime release completion is recorded in the ignored local `.cache/cross-catalog-live-proof.json` and task progress record so the deployed image remains tied to this clean source revision. The release checklist above describes the required post-commit verification.
