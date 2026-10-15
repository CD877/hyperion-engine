# Hyperion d5 implementation brief

Prepared only: dispatch supplies the actual reviewed base SHA, worktree and cleared dependencies. Do not choose another checkout or start dependent work prematurely. User authorized full delegated private-release development and routine reversible checks without approval stops. Read approved design and execution-amendments.md; A1-A9 override conflicting older section text.

Implement complete stable streaming owner export, active erasure/retention and account-lifetime fencing. A7 overrides old whole-bundle25MiB refusal: >25MiB export must be complete, memory bounded and feature blobs included once. A8 is binding: durable append-only minimal erasure journal outside DB backup set, private ACL, independent recoverable copy, flushed before acknowledgement; fail closed on journal unavailable/write failure. Restore quarantine/reconciliation prevents erased generations resurrection, same-Steam new incarnation survives. Export decimal Steam IDs exactly; no provider/auth secrets. Own later auth lifecycle additions and routes/me serially after D1a; coordinate main/routes registration. No live deletion or backup overwrite for tests.

Consume actual sole-producer typed contracts and docs/contracts/fixtures/private-api-v1.json; no divergent DTOs. No helpers/subagents, unrelated refactors, raw-data commits, public publication, provider provisioning, or live-data tests. Use meaningful focused tests and one self-review; commit only owned changes. Write full report with commands/results/exact base/head/contract changes/limitations at docs/superpowers/execution/2026-10-15-hyperion/d5-report.md. Parent supplies independent scoped review and integration.

## Binding global constraints

- Source checkout is `X:\Projects\Hyperion`, baseline `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Reconcile a newer selected head before execution; never silently switch to another checkout.
- Preserve the existing untracked `validation-log.md` and any later user changes. No implicit resets, force pushes or production-data cleanup.
- Private Steam-first release; public ingress, payments, marketing email and B2B export remain separately gated.
- Keep the existing application/database stack and lockfiles. No additional broker, service split or frontend state framework.
- Identity comes from the server session. Mutations require CSRF. Steam IDs are strings over HTTP; `/me.account_incarnation` projects the internal `User.auth_generation` UUID. Fence sessions, jobs, in-flight runs and frontend caches by that account lifetime. Client score, rank, reason, user ID and observation source are never authoritative.
- Unknown values remain unknown. No invented session duration, inactivity-as-dislike, half-HLTB-as-completion, or score-as-confidence.
- All recommendation surfaces share candidate policy, preference/state inputs, ranking and evidence generation.
- First implementation work freezes contracts and baseline evidence. Production migrations have one owner and run only through an explicit command.
- Test databases are isolated and disposable. Required SQL tests must fail on infrastructure/setup/assertion errors; they must never silently skip.
- No private library, credential, raw personal export or model secret is committed to Git or sent to a reviewer unnecessarily.
- Product code and code fixes are delegated to subagents. Parent owns task readiness, contract decisions, integration and verification records.
- Four total agent slots: parent plus at most three children. Use focused briefs and bounded review; no worker spawns helpers or duplicate reviewers.


## Current observation retention handoff

D4's accepted coordinator ruling requires preserving one maximal known imported playtime anchor per app in existing PlaytimeSnapshot beyond the ordinary365-day window, so regressed counters recovering to a prior maximum cannot masquerade as new activity. This is a minimal numeric provider sample with its actual capture timestamp, not a second raw library store or current provider value. D5 must include it in the complete private export, erase it with the account and document this exception honestly in retention policy. Read latest coordinator-seam-decisions.md and actual reviewed D4 source before implementing retention; do not blindly delete the last anchor and invalidate observation semantics.

## Exact approved task section

### Task D5: Export, erasure, retention, and no-resurrection integration

**Files — create:** `backend/src/hyperion/privacy/{__init__,service,retention}.py`, `backend/tests/data/test_privacy.py`, `backend/tests/data/test_erasure_races.py`, `backend/tests/data/test_retention.py`, `docs/runbooks/private-data-lifecycle.md`.

**Files — modify:** `backend/src/hyperion/routes/me.py`, `backend/src/hyperion/auth/{deps,session}.py`, `backend/src/hyperion/sync/worker.py` (retention tick and finalization call), `backend/src/hyperion/recommendation_runs/service.py` (finalization guard). These finalization changes are narrow integration patches after their original owners hand over. D1 owns schema changes; Q3 owns final SECURITY.md edits.

**Interfaces:**

- Consumes all D schemas, authenticated CurrentUser, Redis session lifecycle, D1/D3 finalization locks.
- Produces `export_user_data(session,steam_id)->UserExport`, `erase_user_data(session_factory,redis,steam_id)->ErasureReceipt`, `prune_expired_data(session,now)->RetentionCounts`.
- Produces `destroy_user_sessions(steam_id,*,expected_auth_generation:UUID)->None`; new sessions maintain a Redis set `user_sessions:{steam_id}:{auth_generation}` of opaque session IDs. Transitional deletion scans only the existing session namespace and checks payload user/generation to revoke old-generation sessions lacking the index; use SCAN, never KEYS, and never log session values. Existing generation-less sessions are invalid after the D1a rollout and may be cleaned without creating a replacement generation.

- [ ] **Step 1: Write coverage and isolation tests, then run them red.** Create user101 with one row in every owned table, including legacy feedback/platform identity/exclusion, an active job, saved profile/run/impression/event, and observation; create equivalent user202 rows and a shared catalog game.

```python
from hyperion.privacy.service import erase_user_data, export_user_data

async def test_export_and_erasure_cover_every_owned_table(
    db_factory, fake_redis, complete_user_data, account_generations,
):
    async with db_factory() as s:
        bundle = await export_user_data(s, 101,
            expected_auth_generation=account_generations[101])
    assert bundle.schema_version == 1
    assert bundle.preferences["facet_weights"] == {"jrpg": 1.2}
    assert len(bundle.recommendation_events) == 1
    assert bundle.legacy_feedback[0]["provenance"] == "legacy_client_report"
    await erase_user_data(db_factory, fake_redis, 101,
        expected_auth_generation=account_generations[101])
    async with db_factory() as s:
        other = await export_user_data(s, 202,
            expected_auth_generation=account_generations[202])
    assert other.steam_id == 202
    assert other.owned_games
```

The fixture `complete_user_data` is defined in this test module with real ORM inserts for the rows above and returns the seeded identifiers; it does not rely on production users. Extend assertions with SQL table counts proving every user101 row removed, every user202 row unchanged, and catalog/shared achievement percentages retained.

- [ ] **Step 2: Implement owner-scoped export.** GET /me/export returns downloadable JSON with schema_version/exported_at and all user-owned raw imports, unlocks, snapshot rows, profile snapshots, preferences, game states, exclusions, linked identities, jobs, per-app achievement coverage/cursors, run requests/runs/impressions/events, activity observations/links, and original legacy feedback. Extend complete_user_data/test_privacy to seed/export/erase coverage rows and unfinished continuations. Include internal profile vectors in this explicit owner's export if retained; omit them in ordinary profile/run responses. Never export provider credentials, application secrets, Redis session identifiers, CSRF/nonce values, or other users' rows. For this private dataset, bounded in-memory JSON is acceptable with a25MiB ceiling; above it return413 with manual export support instruction rather than truncating. Build the bundle in one repeatable-read transaction. Stable ordering and provenance labels support inspection.

- [ ] **Step 3: Implement erasure as one data transaction plus session revocation.** DELETE /me requires CSRF, locks User, checks the session-captured auth_generation, deletes that incarnation's user-owned rows, then User, and clears the cookie. New tables have FK cascades; explicitly delete legacy tables with no FK, particularly recommendation_feedback, in the same transaction. Shared catalog and achievement-percentage tables remain. Revoke indexed and transitional sessions and their nonce/CSRF keys plus that incarnation's user quota/rate/cache/sync-coalescing keys; remove only exact scoped namespaces, never shared/IP counters or a replacement incarnation's new session. Redis failure cannot roll back SQL deletion, so session validation checks User existence AND exact generation equality before accepting Redis state. A later same-Steam-ID login creates a new generation; old Redis sessions remain invalid. Return204 after SQL success and retry safe Redis cleanup through worker scanning of indexed sessions whose user/generation no longer matches; no durable copy of deleted game data is needed. Cleanup captures old-generation session IDs rather than deleting an entire new incarnation's user_sessions index. Do not invent a soft-delete window or email system for this private release.

Lock/check order is User then job/run finalization. D1 worker finalization validates job.auth_generation equals the locked User generation, the job still exists, and the lease token matches; D3 compares session-captured and RankingInputs generation with current User before version checks. If erasure wins first, late work cannot recreate rows; if an import commit wins first, erasure removes its rows afterward. A later login creates a new generation; old sessions/jobs/in-flight rankings cannot target it even if Steam ID and numerical revisions are identical. Do not silently recreate users or substitute the new generation in data services. Session Redis index namespaces include generation, e.g. user_sessions:{steam_id}:{auth_generation}, to keep asynchronous old cleanup from revoking a new login.

- [ ] **Step 4: Add bounded retention without deleting necessary references.** Defaults: sync jobs/request aliases30days after terminal finish; saved recommendation runs/request aliases/impressions/events/linked observations90days; activity observations without retained links90days; weekly playtime snapshots365days; unreferenced old profile snapshots30days. The latest active profile and any referenced profile snapshots survive. Activity observations retain immutable source job UUID as provenance without a cascading job FK, so pruning a30day job cannot delete90day evidence. Snapshot history pruning never alters current owned-game rows. The scheduler tick performs bounded batches of100 oldest records, cascading descendants consistently and reporting counts only. Preference/game state/current source data do not expire automatically. Legacy feedback is preserved until account deletion; it is excluded from automatic evidence conversion. Expired run GET404 is distinct from an available run with stale inputs; never serve orphaned event records. The review/Stage A gate can use user-approved external evidence artifacts, but analytics retention must not silently imply evidence will exist forever.

- [ ] **Step 5: Verify race conditions and security documentation truth.** Use barriers around mock provider fetch and rank generation: begin work, erase101, release barrier, assert old work fails closed and every owned table stays empty. Repeat with erase waiting behind a short import commit; assert imported rows removed. Add the exact erase→Redis-delete-failure→same-Steam-ID-relogin regression: capture session/job/RankingInputs generationA, erase while Redis delete raises, create/login generationB with reset revision counters, assert A!=B, new sessionGET /me200, old session401, old worker finalizefalse/no writes, old rank finalization401/no new run. Run delayed Redis cleanup and prove the new generationB session still works. Test sessions created before/after the new index and another user's session survives. Export includes ledger rows and original legacy values with string-safe HTTP provider IDs; no secret/session/CSRF strings appear. Retention preserves referenced snapshots, removes expired descendants/aliases, and leaves current state/other users untouched.

```powershell
uv run pytest tests/data/test_privacy.py tests/data/test_erasure_races.py tests/data/test_retention.py tests/auth tests/security/test_no_secret_leak.py -v
uv run ruff check
uv run ruff format --check
uv run mypy
```

Deliver to Q3 exact SECURITY.md updates: implemented DELETE versus prior documentation-only claim; export fields/owner authentication/size behavior; full cascade and explicit legacy cleanup map; session invalidation and failure recovery; sync/run finalization fencing; successful forced-run quota semantics; retention periods; vectors restricted to explicit owner export; continued Tailnet/private perimeter. Q3 verifies citations in the final integrated branch.

**Acceptance/failure handling:** owner export is complete and isolated; erasure removes user data even with in-flight work; stale sessions fail closed independently of Redis cleanup; no public-readiness claim follows from this task. Backup retention is documented separately in the runbook: deletion removes active data immediately, backups age out under the existing operator backup policy and must not be restored without replaying erasure records or a documented manual reconciliation. Do not promise immediate erasure from existing offline backups.

- [ ] **Step 6: Commit:** `feat: integrate recommendation data export and account erasure`.



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.

A10 is binding: read C execution/account-context-contract.md and account-context-review.md. D1b owns expected-incarnation/CSRF helpers, D2-D5 use strict new private dependencies, U1 transport captures originating-view scope, U2-U4 pass it, Q1 verifies two-page account switching, and Q2/Q3 document the limited legacy compatibility. New privacy endpoints never permit missing account context. Do not auto-rebind an old action after re-bootstrap.


Reviewed0011 intentionally preserves original excluded_games rows byte-for-byte while copying platform/note prefixes into new bounded state (platform40,note500). D2 preserves values present in new state; new inputs exceeding bounds reject rather than truncate. Export must include original legacy exclusion text as well as current states, so full historical overlength values remain recoverable. Do not claim state-only projection is a lossless64-character legacy compatibility view; no schema rewrite/reseed authorized for this known bounded projection. Existing user's captured baseline had no exclusions.
