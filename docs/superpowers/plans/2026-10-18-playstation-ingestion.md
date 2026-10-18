# PlayStation ingestion implementation plan

Goal: connect the owner's PlayStation account in the existing private Hyperion app, import trophies, reported playtime and played-game history, and keep them updating.

Selected checkout: `X:/Projects/Hyperion-worktrees/private-release`, branch `codex/playstation-ingestion`, base `33c6c9ee4d583e9cd01f449a54fbd0c6a08ff383`.

Scope ruling: this delivery links PSN to the existing Hyperion login. Provider-independent onboarding and recommendation scoring follow after real PSN evidence is verified. No fabricated Steam catalogue IDs, ownership, sessions or personality traits.

## Task 1: Provider client and normalization

Write failing tests for NPSSO exchange, redirect restrictions, sanitized failures, pagination, durations, trophy namespaces and metadata. Implement a bounded Python/httpx adapter using the documented community PSN API protocol. Persist only encrypted renewable tokens, never NPSSO. Run focused pytest and lint.

## Task 2: Durable account-owned storage and worker

Add migration 0014 for PSN connections, two independent streams and normalized evidence. Use account-generation and connection/lease fences, encrypted credentials, bounded pages, retry/backoff, daily refresh, incremental trophy details, privacy export and deletion. Test with the guarded disposable D0 database: account isolation, reconnect/disconnect races, partial feeds and failed refresh preserving previous evidence.

## Task 3: Private API and connection UI

Add authenticated, CSRF-protected connect/sync/disconnect and status/data endpoints. A masked local NPSSO form must never put secrets in URLs, logs, exports or browser persistence. Show independent stream status, counts, reported duration and history. Test route security and frontend account-switch behavior; run typecheck and production build.

## Task 4: Review, deploy and connect

Request one fresh whole-change review, address important findings and rerun affected checks. Back up the selected private deployment, build pinned images, stop writers for the explicit migration and restart. Verify UI/API readiness. Ask the owner to sign in to Sony and paste their session token directly into the local masked form. Verify real imported counts and timestamps without exposing tokens. A fixture run alone is not proof of live PSN access.

Review focus: token leakage, ID confusion, stale workers after disconnect/erasure, partial pages treated as complete, refresh rotation, privacy export scope and unsupported claims about frequency or recommendations.

## Progress

- Baseline: existing parser suite 19 passed.
- Branch created from clean selected checkout.
- Provider protocol verified against achievements-app/psn-api source and authentication documentation on 2026-10-18.
- Tasks 1–3 implemented. RED: missing provider/storage modules, missing API route, exposed NPSSO log key, missing UI component. GREEN: 19 backend PSN tests, 2 UI tests, frontend typecheck.
- D0 test environment: `/tmp/hyperion-test-f618137a7871.yLhJZB.env` (credential contents never printed). Must tear down with guarded script after verification.
- Ruling: reusable current evidence plus 90-day daily cumulative observations; exact sessions/frequency and recommendation enrichment remain separate work, because Sony does not provide historical session intervals through this route.
- Task 4: whole-change review, deployment and actual owner sign-in pending.
- Final review found two important defects: incomplete page offsets accepted, and malformed optional metadata stranding a lease. Six regression cases reproduced these failures before fixes; fixes include continuity/duplicate checks and fixed-code parsing failures. Verification pending below.
- Minor deferred: daily trophy refresh currently revisits all known sets (at least two calls per set), rather than skipping unchanged versions. This costs requests and import time; bounded slices/backoff are retained. Version-based incremental refresh is follow-up optimization.
- Verification ruling: existing privacy tests require three additional export sections and real seed records for the PSN tables; the privacy coverage tests were extended, preserving checks that another owner's data is untouched and secrets are excluded.
- Final verification: 36 PSN/privacy tests passed after review fixes; all 208 frontend tests passed; production Next 15.5.27 build, frontend lint/typecheck, backend Ruff and configured mypy (148 modules) passed. Full backend run: 1,063 passed, three failures from two old 0013 assertions and missing explicit Windows Git Bash selection. Both schema assertions were updated; rerunning all affected files with `HYPERION_TEST_BASH=C:/Program Files/Git/bin/bash.exe` passed 24 tests, including the upgrade/downgrade/reupgrade check. No remaining failing checks from that run.
- Review rulings: live Sony compatibility and owner sign-in remain to verify in deployment; mocks are not live evidence. Deployment readiness is established separately through protected config validation, pinned model verification, backup, explicit migration and health/UI checks.
