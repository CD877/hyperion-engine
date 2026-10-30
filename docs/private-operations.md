# Private Hyperion operations

This package is a private loopback release. API/web bind127.0.0.1:8000/3000; PostgreSQL/Redis have no published ports. Container listeners use their private network. No public ingress, DNS/firewall change, Tailscale setup, payment or external monitor is part of these commands.

## Fixed inputs and preparation

Use the selected reviewed checkout, its exact Git revision, frozen backend/frontend locks and the image IDs built from that revision. API, worker and explicit migration share one backend image. Images use the named UID/GID10001, no Linux capabilities, no-new-privileges, a read-only root, bounded writable tmpfs and rotated local logs. App secrets are a read-only protected host file; the model and license texts reside in the read-only image. No database migration or journal initialization runs on app startup.

Backend Python3.12.15 and uv0.11.7 are digest pinned. Web retains Node22 and pnpm9.15.9, using published Node22.23.3 and an immutable amd64 digest. The [October21 Node security announcement](https://nodejs.org/en/blog/vulnerability/october-2026-security-releases), updated October14, announces HIGH fixes across22/24/26 without released details. Reachability remains unassessed. Recheck the actual released patch and revalidate before a freeze on/after October21. This package does not claim a vulnerability-free Node runtime or remote/public deployment security. OS findings and application dependency audits are separate evidence.

The private overlay pins same-major PostgreSQL16.15 with pgvector0.8.2 and Redis7.4.11 by immutable amd64 digest, using minimal derived OS security patch layers; the baseline/D0 pins are unchanged. The [PostgreSQL16.15 security fixes](https://www.postgresql.org/docs/16/release-16-15.html) include server and backup-client fixes; [Redis7.4 release notes](https://redis.io/docs/latest/operate/oss_and_stack/stack-with-enterprise/release-notes/redisce/redisce-7.4-release-notes/) identify security updates after the former7.4.8 image. Before changing an existing private datastore image, stop/wait apps, make and checksum a backup, confirm the same major and measured server/client versions, and prove a separate controlled restore. No automatic database major upgrade or migration downgrade is provided.

Prepare only the existing public11-file MiniLM snapshot at upstreamc9745ed1d9f207416be6d2e6f8de32d1f16199bf, canonical manifest338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d. Recheck each size/hash and canonical manifest before building. A model context contains only model/ and licenses/; Apache2.0 license text and upstream attribution sit outside the fixed model directory. Use the verified preparation context from the Q2 report or make an equivalent checked copy, never a whole user cache. On the qualified Windows host the Q2 context under OneDrive disappeared on 2026-10-30; the replacement at `X:/Hyperion-Private-Model-Context` (`model/` + `licenses/`) was extracted from the preflight-verified backend image, its model files hash-identical to the upstream snapshot, and `PRIVATE_MODEL_CONTEXT` points there. Keep it off synced folders. No first-request model download occurs; the package fails explicitly if its artifact is missing or changed. HF_HUB_OFFLINE/TRANSFORMERS_OFFLINE and pinned tzdata2026.5/PYTHONTZPATH ensure controlled runtime inputs.

Example explicit build (replace REVISION/MODEL_CONTEXT with the recorded exact inputs):

```bash
docker build --platform linux/amd64 --build-arg REVISION="$DATASTORE_REVISION" --iidfile postgres-image.id infra/private-postgres
docker build --platform linux/amd64 --build-arg REVISION="$DATASTORE_REVISION" --iidfile redis-image.id infra/private-redis
docker build --platform linux/amd64 --build-context encoder="$MODEL_CONTEXT" --build-arg REVISION="$REVISION" --iidfile backend-image.id -f backend/Dockerfile backend
docker build --platform linux/amd64 --build-arg REVISION="$REVISION" --build-arg NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 --iidfile web-image.id -f frontend/Dockerfile frontend
```

Build contexts use allowlists plus final nested-secret/log/cache/backup exclusions. `just private-package-test` resolves only synthetic configuration, rejects deliberate unsafe variants and actually builds/exports temporary COPY probes containing synthetic nested sentinels; probe containers/images are checked and removed by exact task labels/IDs. Never interpolate real secrets into a printed Compose config.

## First setup and ordinary commands

PowerShell7 (`pwsh.exe`) is required for the qualified Windows ACL/topology helpers. Windows uses the explicitly configured C:/Program Files/Git/bin/bash.exe via lowercase justfile. Bare host bash can resolve to WSL and is unsupported here. HYPERION_PYTHON selects an already prepared Python with the existing project dependencies; setup never installs/decrypts secrets or changes the original runtime.

```powershell
$env:HYPERION_PYTHON='X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe'
& $env:HYPERION_PYTHON scripts/private_init.py --backend-image sha256:EXACT --web-image sha256:EXACT --postgres-image sha256:EXACT --redis-image sha256:EXACT --revision EXACT40HEX --model-context C:/EXACT/model-context
$env:PRIVATE_ENV_FILE='C:/Hyperion-Private-Config-EXACT12HEX/compose.env'
just private-migrate
just private-up
just private-smoke
just private-down
```

private_init is an explicit fresh-store action for this qualified Windows host. It creates only absent marker-owned C:/Hyperion-Private-Config-ID, X:/Hyperion-Private-Erasure-ID and I:/Hyperion-Private-Erasure-ID. Protected Windows ACLs allow the current user and SYSTEM only. It checks independent physical disk topology, actual mount marker visibility, then uses a stopped, offline UID0 helper with only CAP_CHOWN to harden NEW mount roots. All ordinary journal/app processes run capability-free as named10001. It creates fresh distinct app/datastore secrets and explicitly initializes both journals only for the new project with no earlier backup history. Existing roots/history are refused. It initially leaves Steam disabled. Never call this to recover a missing or stale operator journal.

On Linux prepare separate verified operator-owned roots on independent recoverable storage. Establish private POSIX ownership/modes (runtime10001, directories0700, files0600), no links/aliases, fsync and cross-process flock qualification, and known latest-copy provenance before explicit `python -m hyperion.privacy initialize --quarantined --empty-backup-set-confirmed`. Supply the same PRIVATE_* env/build inputs and invoke `just private-migrate; just private-up` from the selected checkout. The Windows helper deliberately refuses to claim untested Linux storage topology.

The protected Compose env file is canonical. Conflicting inherited Compose interpolation values are rejected before mutation; clear stale exports rather than overriding the file. Up, migration and catalog commands compare the resolved images, runtime/journal/model paths, ports, revisions and credentials with that same selection without printing expanded configuration.

private-up validates configuration and image revision labels, uses baseline+private Compose explicitly, starts healthy datastores, checks exact Alembic head/model/existing mirrored journals, then launches API/web and the actual `python -m hyperion.sync worker` consumer. It never merges the dev override. Behind/absent schema fails with the exact explicit migration command. Before later migrations stop API/worker and make a verified backup. private-down stops/waits only this project and preserves its data volumes.

The local endpoint uses matching127.0.0.1 frontend/CORS/Steam realm and /auth/steam/callback, HTTP Secure=false and existing SameSite=lax cookies. An operator-selected Tailnet HTTPS endpoint requires separately reviewed matching origins/cookies/build-time API URL and actual login proof. Current scripts qualify loopback only. Close/reload pre-upgrade browser tabs: the upgraded UI captures X-Account-Incarnation, new private routes require it, and legacy headerless callers retain limited session/CSRF compatibility until deliberately retired before public exposure.

private-smoke makes readiness and worker checks only. If PRIVATE_COOKIE_FILE and PRIVATE_ACCOUNT_INCARNATION are explicitly supplied, it performs sanitized authenticated GET /sync/status and GET /recommend/runs/current, accepting a truthful no-saved-run404. It never creates a paid/forced run, sync or external write.

After synthetic qualification, reuse only the existing authorized local Steam key while private API/worker are stopped:

```powershell
just private-down
& $env:HYPERION_PYTHON scripts/private_use_steam_key.py --private-env $env:PRIVATE_ENV_FILE
just private-up
```

Only STEAM_API_KEY is copied to the new protected runtime file. Original configuration is read-only and remains unchanged. Provider validity/actual interactive Steam login and owned-profile usefulness require Q3 evidence. Optional narrator/IGDB remain disabled.

## Shared catalog bootstrap

A new database starts without a catalog. Model packaging alone does not populate it. The supported explicit bootstrap reads ONLY catalog.jsonl plus its completed manifest from the protected R6a capture. No account bundle, SQL dump, library/history or source database connection is transferred.

The approved input is X:/Projects/Hyperion-worktrees/baseline-export/backend/evaluation/local/2026-10-15/{manifest.json,catalog.jsonl}; manifest SHA2561d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f. Catalog is19,219 rows,112,291,575bytes, SHA256395e7cfc4692ed736d97893f55523a8e328e1b1f3dc7b294e2fbe5c765707633; schema0009 source ec25e4cf, snapshot2026-10-15T20:43:15.659898+00:00. These are historical public metadata, not newly fetched Steam facts.

Stop API/worker, keep current migrated datastores running, set PRIVATE_CATALOG_MANIFEST, PRIVATE_CATALOG_FILE and PRIVATE_CATALOG_MANIFEST_SHA256, then run `just private-catalog-bootstrap`. The host verifies protected source ACLs and fixed file paths/hashes/counts, checks the explicit private project is stopped, and mounts only those two files plus the importer. The importer requires exact current schema/target database and empty users/catalog, streams bounded250-row batches in one transaction, rejects unsupported/malformed columns and writes a public provenance receipt only after commit. Any later-row error rolls the whole import back. Input and receipts remain outside builds/distribution.

Historical vectors keep unknown encoder/input provenance; no freshness or verification stamp is invented. Tag/minimal-evidence support remains honest. The existing `python -m hyperion.catalog embed --batch-size 64` may be explicitly run on this private target to rebuild with the packaged local encoder after checking capacity and coordinating performance measurements. It is never a startup operation or a public metadata recrawl. Do not reuse a full account capture to seed personal data. Actual current Steam owned membership/profile comes from authorized login/sync.

## Owned games with only a minimal catalog identity

An owned Steam app missing from the catalog seed is admitted as a name-only `minimal` row with no tags, so it adds nothing to the profile. `python -m hyperion.catalog enrich-minimal` gives those rows real public metadata for apps some account owns: SteamSpy tags, or when SteamSpy has none the Steam store genres and play-mode categories, plus the standard cover URL. A row becomes `ready` only when a provider returned tags; a provider miss leaves it minimal and untouched, an error is retried by the next run, and nothing is invented. It runs under the shared Redis provider budget (one request start per second; a 429 cooldown applies), commits per row, and is safe to interrupt and rerun. It prints aggregate counts only. It is an operator command, never a startup or worker step.

Run it with the stack up (selected env file as for `just private-up`), then re-embed so the enriched rows get vectors; the profile key includes the catalog version, so the next profile build uses the new tags:

```bash
source scripts/private-common.sh && private_config
"${compose[@]}" run --rm --no-deps --entrypoint python api -m hyperion.catalog enrich-minimal --check
"${compose[@]}" run --rm --no-deps --entrypoint python api -m hyperion.catalog enrich-minimal
"${compose[@]}" run --rm --no-deps --entrypoint python api -m hyperion.catalog embed --batch-size 64
```

`--check` is read-only (`minimal_owned` / `minimal_total`); `--limit N` bounds a run. Exit code 3 means Redis (the provider budget) was unavailable, so nothing was requested. Re-run `--check` afterwards: `minimal_owned` should fall to the apps neither provider knows.

The sync worker's metadata enrichment stage applies the same providers, order and miss semantics to each account's owned minimal apps during a job, and additionally records a miss everywhere on the row (`metadata_outcome = 'no_public_metadata'`, `metadata_checked_at`) so the job can finish and the app is re-asked only after 30 days. `enrich-minimal` ignores that stamp and re-checks every owned minimal row; see `runbooks/private-sync-worker.md`.

## Unlimited recommendation refreshes during private testing

Set `TESTING_UNLIMITED_REFRESHES=true` in the selected private instance's protected
runtime environment and restart its API/worker. This instance-wide testing switch
is off by default. It bypasses the daily recommendation allowance; it does not
change request-rate throttles, account checks, idempotency or stored history.
The interface displays "Unlimited refreshes while testing".

Successful refreshes are still recorded. Set the flag to `false` (or remove it)
and restart to restore the normal daily allowance; do not clear usage records.
The live quota envelope adds `unlimited` (default `false` for older consumers).
When true, its numeric allowance and reset fields describe the inactive base
policy; clients should show the unlimited status instead of a remaining count.

## Backup, restore and erasure recovery

```bash
just backup --project PRIVATE_PROJECT --container EXACT_POSTGRES --database EXACT_DB --user EXACT_ROLE --file hyperion-TIMESTAMP.sql.gz
just restore --project RESTORE_PROJECT --container EXACT_POSTGRES --database EXACT_DB --user EXACT_ROLE --file hyperion-TIMESTAMP.sql.gz
```

Both scripts verify project/service/running and connected SQL identity, print identity only for --dry-run, contain archive basenames in /backups, reject links/parent paths and propagate errors through inner and outer pipefail. Backup creates a uniquely owned partial archive, validates gzip before atomic no-replace publication and prints checksum/size. Concurrent invocations cannot delete one another's partials. Existing archives/partials are never removed by a failed new dump. No automatic archive retention deletion runs here.

Restore verifies gzip before SQL, treats failed table counts as errors, and uses one SQL transaction. A nonempty target requires `--confirm-nonempty PROJECT/CONTAINER/DATABASE` matching every resolved component exactly. FORCE=1 is rejected. Never use a restore drill on an existing user database. Verify independently copied archive checksums before restoration.

`just restore-drill --image sha256:EXACT` creates two different generated12-hex D0 identities and saves both env pointers; D0 alone verifies loopback credentials/sentinel/Compose labels/connected SQL. Separate labeled app processes and protected archive/journal roots are never attached as app/backup services or volumes to D0. The drill makes an actual compressed dump, copies/checksums/restores it, compares semantic users/preferences/runs/impressions/events, migration/run/report versions and FKs, then starts actual API/worker and retrieves persisted runs after restart. It also exercises wrong/corrupt/nonempty targets, failed flush, erasure, restored-generation quarantine, known latest journal-copy recovery with primary omitted, stale/missing history rejection, explicit reconciliation and same Steam/new incarnation. A local TLS fixture drives real worker interruption, the accepted120-second lease expiry/resume, and deliberate provider outage without external provider work.

Keep all API/worker writers stopped and traffic quarantined during recovery. Restore must not replace either journal. Verify the independently recoverable copy is latest using protected receipt/history provenance; missing/unproven/latest-divergent history fails closed. Only verified complete-prefix repair may append a shorter mirror; never truncate, invent an intent or initialize missing history as empty. Run `python -m hyperion.privacy reconcile --quarantined` against the explicit restored target before admission. Old sessions/jobs/generations remain rejected, including when the same Steam identity later creates a new incarnation.

Cleanup order is strict: stop and verify every exact task app/helper first, then unchanged guarded D0 down, then verified marker-owned archive/journal scratch cleanup. Never prune, remove unrelated orphans, change host TCP settings, force-delete the live database, power-cut/shutdown the host or unmount a disk. Save both IDs/env pointers and app IDs before any cleanup; failures preserve evidence and cannot turn into skips.

The X/I mirrored journal qualification covers private ACLs, Linux modes/ownership, file/directory fsync, cross-container locking, process failure and surviving-copy recovery on separate physical disks. It does not establish sudden physical-power durability, Docker-VM/whole-host destruction or offsite recovery. A local backup volume is not host-loss recovery. Before relying on a remote private host for irreplaceable data, keep an encrypted operator-owned off-host archive and latest journal copy, and rehearse recovery from those copied bytes before public release. Retain erasure histories as long as any retained backup could contain an erased generation.

## Diagnosis, retry and rollback

`docker compose --env-file "$PRIVATE_ENV_FILE" -p "$PROJECT" -f infra/docker-compose.yml -f infra/docker-compose.private.yml logs --tail 100 api worker` emits local rotated JSON. No headers, notes, settings, recommendation payloads or exception text should appear. Recursive masking covers credential headers/query/callbacks, feedback notes and legacy raw owner fields. New events carry operation/job/run IDs, a keyed pseudonymous owner reference, relevant immutable version, measured duration, terminal status and bounded error category.

- sync.queue: global queued/running/failed/stalled counts, oldest queued age, last library-success age and retry count. Stalled means its actual D1 renewable lease has expired; do not infer a fake percentage. Inspect /sync/status stage/next_retry/freshness under a captured account assertion. Stop duplicate manual scheduling; coalesced work/retry IDs retain the same operation. An interrupted running job resumes only after the120-second lease.
- sync.slice and sync.status: bounded provider category/attempt count, job status, last-good profile version and observed freshness. Correct missing credentials/privacy/provider outage, then retry through the ordinary authenticated sync action; no fixture CLI impersonation in the deployed app.
- run.complete: cache-hit versus generated duration, DB-success quota_spent and failure_without_spend; run.request_replay and event.complete track duplicate request/event replay. Reuse the original operation ID for the same action; a failure does not authorize a new forced spend.
- /healthz is process liveness. /readyz also checks DB/Redis and mirrored journal flushability; package preflight additionally verifies migration head and pinned encoder bytes. Neither proves operator latest-history provenance or real Steam authentication.
- Rollback: retain previous source revision/image IDs and explicit Compose/config inputs. Stop worker/API, back up before migration, and use compatible previous images only after schema compatibility proof. Otherwise roll forward or restore to a separate quarantined target and deliberately repoint. No automatic migration downgrade or production overwrite.

R6b owns one definitive900-run storage/HTTP p95 gate in its declared secure Windows environment; do not relabel it as Linux image latency or duplicate the fill. Q1 owns final full/backend/browser acceptance. Q3 owns actual private Steam login and release-claim reconciliation. Runtime test success alone is not M2 or public-release approval.
