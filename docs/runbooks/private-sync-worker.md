# Private durable Steam sync worker

The API and worker are separate processes over the same PostgreSQL/Redis deployment.
Only run these commands against the operator's explicitly selected private environment.
Migrations remain an explicit separately controlled operation; starting the worker does not migrate.

## Configuration and lifecycle

- API: existing application entrypoint, with server-session identity.
- Worker: from backend, uv run python -m hyperion.sync worker.
- Bounded operator/test slice: uv run python -m hyperion.sync worker --once.
- Set SYNC_SCHEDULER_ENABLED=false for fixture/API/worker tests.
- STEAM_API_KEY is optional for app startup; absent credentials produce a blocked durable job
  with credentials_unavailable. The authenticated UI can retain last-good data or build a
  limited-evidence profile through the separate profile service.
- STEAM_ID is an optional legacy CLI account only. Explicit zero/negative/overflow values
  fail settings validation. HTTP identity always comes from the server session.
- ENCODER_DIRECTORY optionally identifies the exact verified local model directory from
  encoder-artifact-preflight.md. An absent/unverified directory gives tag-only support.
  No model download occurs. Embedding publication uses local_files_only and actual canonical
  inputs; historical vectors are never stamped from shape or artifact presence alone.

Use a host supervisor with automatic restart on failure, a short restart delay (for example
5 seconds), and graceful termination. A stopped/crashed worker leaves its durable job available
for reclaim after the 120-second lease expires. A live worker renews every20seconds; idle
polling is2seconds. Never delete jobs to clear a lease. Multiple workers claim through
FOR UPDATE SKIP LOCKED, and old lease tokens cannot checkpoint.

## Provider work and continuations

Library, recent, profile and achievement stage timestamps are independent. Only successful
stages advance last_success_at. Library imports accept complete unfiltered responses only;
explicit complete zero games reconciles absence, whereas unavailable/private/malformed data
preserves last-good presence and history. Owned app identities are admitted before corrections
or coverage references can point at them.

After library/recent commits, a limited profile is published before achievement/enrichment
calls. Achievement claims attempt at most50eligible apps per slice, keep durable original
eligibility/counts, and reschedule continuations. Untouched due apps precede failed retries.
Failures get at most4attempts with30/120/600second backoff; exhausted failures remain partial.
Successful/no-schema apps count as completed; failed attempts do not inflate completion.
Public achievement percentages share an app/version/freshness Redis cache across users.

A Steam app without an achievement schema completes as `no_schema`. Live 2026-10-27, two
shapes: `GetPlayerAchievements` answers HTTP 400 `Requested app has no stats` for an app
with no stats at all, and HTTP 200 `success: true` with a `gameName` and **no
`achievements` key** for an app with a stats schema but no achievements (Dota 2, betas). A
success without a game name still fails closed as `malformed_response`. The public
percentages request is made only for apps with a schema: Steam answers it with an empty
HTTP 403 for a no-stats app, which must never be recorded as `private_or_unavailable`
after the app itself answered. Before this, 19 of the owner's 126 apps never completed
and every sync job ended `partial`.
Verified 2026-10-28 on the first pass after the fix: 18 of the 19 completed as `no_schema`
(107 `succeeded`, 125 of 126 in all). The remaining app, a playtest (4180540), is answered
by Steam with HTTP 403 `Profile is not public` for that app alone while the profile is
public and every other app answers; it stays `private_or_unavailable`, which is Steam's own
word for it, and is retried weekly. Jobs still end `partial` until the metadata-enrichment
change for apps without public metadata is deployed.

Redis admits one provider HTTP request start persecond across worker processes; every
transport retry reacquires admission. A429 installs bounded1..900second cooldown.
An unavailable budget pauses provider calls with provider_unavailable; it is never bypassed.
PostgreSQL remains authoritative for jobs/checkpoints. Metadata enrichment uses the existing
stage_checkpoints pendingIDs/retry state and adapters, not another broker or queue service.

Metadata enrichment (`stage_checkpoints.metadata_enrichment`) covers owned apps whose catalog
row is still a name-only `minimal` identity. Each gets the same providers in the same order as
`python -m hyperion.catalog enrich-minimal`: SteamSpy tags, else the Steam store's genres and
play-mode categories. Three outcomes, each written in the job's own fenced transaction:

- Tags from a provider: the row becomes `ready` with those tags and the standard cover URL
  (`enriched_ids`). It is no longer minimal, so no later job asks for it.
- No provider has public metadata (betas, playtests, delisted apps): the row stays `minimal`
  and untouched (no tags, no cover, no catalog-version bump) with
  `catalog_games.metadata_outcome = 'no_public_metadata'` and `metadata_checked_at` set
  (`no_public_metadata_ids`). It leaves `pending_ids` for the job and is asked again only
  after 30 days. Nothing is invented; a terminal miss is a recorded fact, not a failure.
- A provider error: retried within the job with the same 30/120/600 second backoff, at most
  4 attempts, the last error code kept per app in `errors`. An exhausted app stays in
  `pending_ids`, the job ends `partial` and carries that error code.

A job is `succeeded` only when every stage succeeded and `pending_ids` is empty. Live
2026-10-27, 14 of the owner's apps had no public metadata anywhere; the miss was retried
like an outage, so every job ended `partial` and hid genuine partial outcomes.

Periodic daily library work is limited to accounts with genuine authenticated app activity in
the prior30days. Unknown historical activity is inactive. Status polling never records use.
Manual authenticated sync is allowed for a dormant account. Weekly per-app achievement due
times suppress redundant daily calls; material membership changes make coverage due again.
Current library rows may refresh daily; history snapshots are written at most weekly with
stable per-job timestamps and365day retention.

## Inspection and safe retry

Read GET /sync/status with the captured X-Account-Incarnation header. Polling has no provider side
effect. Stages expose separate success ages, eligible totals and successful/no-data counts.
Use a new request_id UUID for an explicit retry; repeating an old request_id replays its
durable alias. POST /sync also requires the captured assertion and strict CSRF token.
Active requests coalesce into the account's current job. Account generation is checked again
inside every final write transaction.

Operator health query (read-only, selected private DB):

    SELECT status, count(*) FROM sync_jobs GROUP BY status;
    SELECT count(*) FROM sync_jobs
      WHERE status='queued' AND available_at<=now();
    SELECT count(*) FROM sync_jobs
      WHERE status='running' AND lease_until<now();
    SELECT metadata_outcome, count(*) FROM catalog_games
      WHERE metadata_status='minimal' GROUP BY 1;

The last query separates owned apps known to have no public metadata (`no_public_metadata`,
re-checked every 30 days) from minimal rows the worker has not completed a check for (NULL).
A job that is `partial` with an empty achievements backlog and a non-empty
`stage_checkpoints->'metadata_enrichment'->'pending_ids'` has exhausted provider retries for
those apps; `->'errors'` names the last error per app. `enrich-minimal` re-checks every owned
minimal row explicitly, regardless of `metadata_checked_at`.

Investigate growing due backlog, expired leases, repeated profile_build_failed or persistent
provider/credentials codes. Inspect structured job_id/stage/error_class logs; do not add persona,
library contents, event notes, provider URLs containing secrets or raw payloads to logs.
A previous immutable profile remains retained when a rebuild fails. A partial achievement
cycle must not be described as a fully successful enrichment.

## Verification and rollout boundary

Use scripts/test-data-up.sh / test-data-down.sh as documented in disposable-test-data.md.
Every SQL test and worker subprocess verifies generated run/database/Compose identity.
Do not substitute a normal database URL, skip infrastructure failures, or run a live Steam
sync for automated proof. The worker's synthetic fetch hook exists as an injected function
for process-death tests, not a production environment bypass.

The A10 upgraded clients send captured account intent. See account-context-contract.md for
strict helper/status codes. Pre-upgrade headerless legacy clients retain temporary compatibility
and must be closed/reloaded during packaging; this is not a public-readiness claim.

The D1b implementation prefix uses the frozen R1 seam. Full D1b acceptance additionally
requires the reviewed R1 builder/current-affinity producer adopted and exercised in this
checkout; deterministic injected-builder tests alone do not establish that integration.


Activity and freshness: successful login, explicit sync mutation and canonical
profile view count as real use through the captured-generation activity helper.
Identity reads and status polling do not. A limited profile is usable even without
a successful import; fresh requires a successful library within 24 hours and
matching current profile inputs, including builder and verified local encoder.
Public percentage cache hits retain the original provider observation timestamp.
