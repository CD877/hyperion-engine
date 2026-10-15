# Hyperion d4 implementation brief

Prepared only: dispatch supplies the actual reviewed base SHA, worktree and cleared dependencies. Do not choose another checkout or start dependent work prematurely. User authorized full delegated private-release development and routine reversible checks without approval stops. Read approved design and execution-amendments.md; A1-A9 override conflicting older section text.

Implement attributed intentions/self-reports/observations/readback using reviewed run/impression and generation fences. Reject forged owner/run/app provenance. Clicks/Steam visits/intents do not become actual played/bought/enjoyed. Preserve immutable issued reasons and report source. Acquisition and ownership changes use complete membership snapshots; partial/unknown is not acquisition/loss. Dismissal scope and correction revisions must match current regeneration. Study worksheet additions follow A3 without inventing efficacy data.

Consume actual sole-producer typed contracts and docs/contracts/fixtures/private-api-v1.json; no divergent DTOs. No helpers/subagents, unrelated refactors, raw-data commits, public publication, provider provisioning, or live-data tests. Use meaningful focused tests and one self-review; commit only owned changes. Write full report with commands/results/exact base/head/contract changes/limitations at docs/superpowers/execution/2026-10-15-hyperion/d4-report.md. Parent supplies independent scoped review and integration.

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


## Accepted producer observation handoff

The accepted D1b producer already writes/flushed ActivityObservation in ingestion.store.reconcile_library. D4 must link existing same-job observation rows rather than write duplicate deltas. Coordinator-seam-decisions.md grants narrow ownership of ingestion/store.py and sync/worker.py for this integration: pass actual clock() in successful import transaction as observed_at, preserving job.snapshot_at for stable job/playtime-snapshot provenance; guard first-ever new-ledger import baseline even when legacy OwnedGame rows exist (no initial acquisition or positive-delta observation). Add delayed enqueue, baseline, rollback, repeat-job and temporal-order regressions. This is not authorization to reopen unrelated worker/parser behavior or schema. Canonical EventCreate/EventReceipt/ObservationOut already exist in private_api_contract; re-export/use them rather than duplicate DTOs.

## Exact approved task section

### Task D4: Distinct intentions, reports, observations, and feedback read path

**Files — create:** `backend/src/hyperion/recommendation_events/{__init__,schemas,service,read_model}.py`, `backend/src/hyperion/routes/recommendation_events.py`, `backend/tests/data/test_events.py`, `backend/tests/data/test_observation_links.py`, `backend/tests/data/test_event_routes.py`.

**Files — modify:** `backend/src/hyperion/routes/decision.py` only to document/deprecate legacy feedback and keep it separate; D1's sync service calls `record_sync_observations` at a successful stage transaction. D1 owns ORM/schema changes. Do not edit UI or ranking policy from this task.

**Interfaces:**

- Consumes D3 owned-impression lookup, immutable run metadata, D1 activity observations and user feedback revision.
- Produces `record_event(session,steam_id,run_id,event_request,now)->EventReceipt`, `list_run_events(session,steam_id,run_id)->list[EventOut]`.
- Produces `record_sync_observations(session,steam_id,job_id,before,after,observed_at)->int` with only bounded successful-import deltas; first-ever user import is baseline.
- Produces `summarize_outcomes(session,steam_id,run_id)->RunOutcomeSummary`, exposed as authenticated `GET /recommend/runs/{run_id}/events`. Return typed event records (including dismissal reason/scope/expires_at) plus separate intent/report/observation groups; never one synthetic conversion field. Produces `get_active_dismissals(session,steam_id,now)->ActiveDismissals` with app-ID frozenset and SHA256 digest of active(app_id,expiry,event_id) tuples; D3 passes these into R RankingInputs.

- [ ] **Step 1: Write event replay/source/ownership tests, then run them red.**

```python
from datetime import UTC, datetime
from uuid import uuid4
from hyperion.recommendation_events.schemas import EventCreate
from hyperion.recommendation_events.service import record_event, list_run_events

async def test_intended_play_is_not_a_started_outcome(db_factory, saved_run, account_generations):
    event = EventCreate(event_id=uuid4(), impression_id=saved_run.impression_id,
                        kind="intended_play")
    at = datetime(2026, 10, 15, 12, tzinfo=UTC)
    async with db_factory.begin() as s:
        await record_event(s, 101, saved_run.run_id, event, at,
            expected_auth_generation=account_generations[101])
    async with db_factory.begin() as s:
        replay = await record_event(s, 101, saved_run.run_id, event, at,
            expected_auth_generation=account_generations[101])
    async with db_factory() as s:
        events = await list_run_events(s, 101, saved_run.run_id,
            expected_auth_generation=account_generations[101])
    assert replay.replayed is True
    assert len(events) == 1
    assert events[0].kind == "intended_play"
    assert events[0].source == "user_report"
    assert all(e.kind != "started_reported" for e in events)
```

`saved_run` is the D3 fixture creating one persisted owned run/impression under user101; it is not a MagicMock with `added_rows`. Add the fixture in `tests/data/conftest.py` through D1 fixture owner using D3 service.

- [ ] **Step 2: Implement event ledger validation/idempotency.** Source is mapped server-side from the enum; observed kinds are excluded from client DTO. Derive all shown facts from owned impression; store only the immutable impression/run reference and minimal event facts rather than duplicating full snapshots. Same event ID compares canonical kind/impression/note/reason/scope; equal=>replay200, changed=>409. Conditional unique insert handles races. Atomically bump feedback_revision for a newly accepted user report; client visibility/Why/store interactions do not alter ranking input versions. Until-tomorrow dismissal also bumps state_revision and captures the server-calculated expiration. This-run dismissal is a view filter returned by events GET. Event receipt never changes imported playtime or automatically turns intentions into game state. D2 explicit PATCH is the persistent correction mechanism.

- [ ] **Step 3: Add truthful observation join and feedback read path.** An observation includes baseline and resulting playtime or ownership membership plus import job ID; its observed_at is import time, not fabricated session start. Select earlier impressions for that user/app within30days, linking the latest eligible one for presentation with an attribution label `temporal_association`; retain independent event rows. No first-import observations, no negative-playtime delta observation, no purchase inference from first ownership, and no enjoyment inference from repeated play. Legacy rows appear in a separate legacy list with original values and provenance; no promotion to the new ledger. The run events GET allows UI outcome confirmation/reload and QA inspection of what was actually saved.

- [ ] **Step 4: Verify misuse and denominator correctness.** Route tests cover401/403, own run/foreign impression mismatch404, extra forged facts422, server observation kind422, unknown kind422, note length422, duplicate replay200, changed replay409, independent-user equal event UUID allowed, transactional failure leaves feedback revision unchanged. Test this-run dismissal survives event GET/reload without mutating saved run, until-tomorrow is excluded from a new free run, expiry changes active digest even without worker ticks, timezone DST boundaries use ZoneInfo, and unknown timezone uses UTC. Observation tests cover baseline, positive playtime delta, stale provider values, rollback, duplicate job processing, and attribution time ordering. Analytics distinguish cards issued, client visible reports, intended action, started report, enjoyed report, returned report, and imported activity; they never call every issued card a viewed impression.

```powershell
uv run pytest tests/data/test_events.py tests/data/test_event_routes.py tests/data/test_observation_links.py tests/decision/test_routes.py -v
uv run ruff check
uv run mypy
```

**Acceptance/failure handling:** the current Playing tonight mistake becomes intended_play only through U4; later actual-start/enjoyed/returned reports are distinct and inspectable after reload. A failed event save remains retryable with its original event ID. Legacy played/wishlisted is preserved and explicitly unverified; event history is not rewritten when a user changes current state.

- [ ] **Step 5: Commit:** `feat: record distinct recommendation intentions and outcomes`.



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.

A10 is binding: read C execution/account-context-contract.md and account-context-review.md. D1b owns expected-incarnation/CSRF helpers, D2-D5 use strict new private dependencies, U1 transport captures originating-view scope, U2-U4 pass it, Q1 verifies two-page account switching, and Q2/Q3 document the limited legacy compatibility. New privacy endpoints never permit missing account context. Do not auto-rebind an old action after re-bootstrap.


Genuine-use activity handoff: D1b owns data_versions.record_app_activity(session,steam_id,now,*,expected_auth_generation)->None; it generation-locks existing user and advances last_active_at. Auth callback/login and explicit sync are recorded; canonical profile view is being added during D1b integration. GET/me bootstrap, sync-status polling, generic auth dependency and scheduler must remain inactive. D3/D4 record genuine run/view/actions through the existing helper in their generation-fenced transaction; no browser heartbeat or new app-entry service. Internal preference/state/profile SQL readers must not themselves count activity. Client focus/visibility bootstrap is identity validation, not reported play/use outcome.
