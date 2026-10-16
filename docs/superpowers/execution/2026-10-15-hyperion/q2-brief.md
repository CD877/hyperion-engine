# Hyperion q2 implementation brief

Actual early storage gate at reviewed1569c2b now FAILS:600 distinct successful ordinary service runs (60simulateddays×10) used314,081,280bytes=299.53125MiB private physical table/index/TOAST increment, excluding sharedpublicblobs.500runs were262,045,696B=249.90625MiB, so600 was first sampled overbudget point. Pooled runner avoided10055 in fill; unrelated owned post-fill count(c.id) typo caused overallrunnerfailure AFTER count/physical evidence persisted, never an overallgreenclaim. Corrected read-only accounting at361runs verified10completevariants/1411traces duplicatecanonicaltraceJSON;3,692,141duplicatedbytes across10samples. Final report a7-pooled-measurement-report.md forthcoming. D3 activation owner is cleared for bounded checked-reference deduplication after reviewed D5 base, retaining fullcanonical GeneratedRun once, relational feature FK/owner/app/position and strict old full-trace compatibility. Final actual900run/activeHTTPp95 gate must rerun afterfix, not raisebudget or omitreplay/exportfacts. Earlier extrapolations below remainhistorical.

Prepared only: dispatch supplies selected reviewed base SHA/worktree. User has authorized full delegated private-release implementation without routine approval stops. Do not start before dependencies clear. Read approved design and binding execution-amendments.md; A1-A9 override older packet wording.

Own private packaging and operational verification after reviewed D1b/D3/D5 seams. A7 initial budgets and A8 erasure journal outside DB backups are binding; include real restore quarantine/reconciliation and independent journal-copy availability proof. Bind only loopback by default. Do not alter public DNS/firewall or expose services publicly. Never use live database for a restore drill or implicit migrations. Check all generated cleanup targets stay within exact isolated project/identity; D0 shared guard is sole target verifier. Any controlled model artifact setup uses the existing local encoder, pinned provenance and no paid provider. Performance budgets are acceptance targets, not claims until measured. Preserve actual image digests/size/duration/commands in task report.

R2b implementation preflight measured three own-disposable synthetic 2,000-row runs (8 sources, all21 explicit facets, recent vector, mixed membership): 60 retrieval SELECTs,416 inspected rows,143 unique candidates; cold1003.32ms, warm864.35/788.36ms including public-feature ensure. This is not a p95 or full-catalog pass. Retrieval has hard ceilings140 SELECTs/1200 inspected rows but may scan unindexed catalog predicates. Q2/R6b must measure representative full-catalog warm/cold generated p95 (including adversarial overlapping anchors and sparse feature channels). If it exceeds A7 budget, use measured query plans to guide bounded batching/index work with the owning agent; do not call row-transfer limits a database-work guarantee.

R2b final self-review at code8612a749 consolidated identical familiar vectors with unioned supporting citations. Representative2,000-row workload became39 SELECTs/301 inspected rows/162 candidates; three measured runs759.48/970.57/1031.66ms. This supersedes the preflight query counts for that fixture, without establishing p95 or full-catalog acceptance. Do not treat the candidate-count increase as a regression by itself: the bounded page budget now spends less on duplicate anchor predicates.

R3 preserved-input sizing found a real pre-activation4MiB blocker: repeated full source EvidenceRefs produced4,455,267bytes/102library candidates and7,210,669bytes/179discovery candidates. Compact candidate-relevant typed citations/hashes fixed the immediate limit without score/rank changes (final report/review must verify). One compact library example102candidates/12items: GeneratedRun290,918bytes; persisted content348,067 + relational trace270,225 + impression42,320 =660,612JSONbytes; sum(pg_column_size(JSON))306,154bytes, excluding row/index/event/claim overhead. Naive900× extrapolation is262.8MiB, already above250MiB; this is a warning, not the actual90-day measurement. D3 stores generated traces in run content and relational trace JSON, so measure duplication explicitly and assign the persistence owner a bounded deduplication change if the real gate fails. Do not raise the budget or call the4MiB correction a storage-budget pass.

No worker helpers/subagents. No unrelated refactors. Consume actual frozen producer files and shared fixture. Use appropriate meaningful checks, commit only owned changes and write exact base/head/commands/results/limitations to docs/superpowers/execution/2026-10-15-hyperion/q2-report.md. Parent supplies independent scoped review before integration.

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


## Exact approved task section

## Q2 — Repeatable private launch, restore and operational signals

**Files**
- Create: `backend/Dockerfile`; `frontend/Dockerfile`; `backend/.dockerignore`; `frontend/.dockerignore`; `infra/docker-compose.private.yml`; `scripts/private-up.sh`; `scripts/private-down.sh`; `scripts/restore-drill.sh`; `scripts/private-smoke.sh`; `docs/private-operations.md`.
- Create: `scripts/tests/assert_private_config.py`.
- Modify: `scripts/backup.sh`; `scripts/restore.sh`; `Justfile`; `backend/src/hyperion/observability/logging.py`; `backend/src/hyperion/observability/middleware.py`.
- Test: `backend/tests/security/test_no_secret_leak.py`; `backend/tests/observability/test_operation_fields.py`; `scripts/tests/private_package.sh`.

**Interfaces**
- Consumes real `/healthz`, `/readyz`; D1 worker entrypoint and job status; D3/D4 immutable operation IDs; existing datastore baseline digests. Produces `just private-up`, `just private-down`, `just private-smoke`, `just restore-drill` and documented per-version env/build inputs. Use an explicit production baseline+private compose invocation, never the dev override implicitly.
- API/web default bind `127.0.0.1:8000` and `127.0.0.1:3000`; datastores have no host ports. Tailnet exposure uses an explicit operator-selected Tailscale serve configuration/origins. Steam `return_to`, frontend origin, cookie Secure/SameSite and CORS must match the actual private endpoint. No public 0.0.0.0 bind/DNS/firewall change.
- Separate `worker` container runs D1's actual queue consumer, with same code image and DB/Redis access; one explicit one-shot migration command precedes API/worker launch. App startup never runs migration automatically.

- [ ] Write red package test checks before launch scripts: compose config has no datastore published ports; API/web only loopback; no dev bind mounts; Docker build contexts cannot include `.env`, `.git`, backups or logs; app image uses non-root user, frozen lockfile install and a clear revision label. Test with synthetic env only and redact interpolated secrets from output.

```bash
# scripts/tests/private_package.sh uses synthetic, isolated env values.
docker compose --env-file infra/.env.test-private \
  -f infra/docker-compose.yml -f infra/docker-compose.private.yml config --format json \
  | python scripts/tests/assert_private_config.py
# assert_private_config.py is created by Q2 alongside this test and checks service bindings,
# read-only secret mounts, required worker/readiness conditions and absent datastore ports.
```

The config assertion script consumes synthetic resolved config and prints assertion names only, never the config body. File presence alone is insufficient: its checks must reject deliberate bad published-port/context/worker fixtures.

- [ ] Package backend with `uv sync --frozen --no-dev`; package web with `pnpm install --frozen-lockfile`, build and `pnpm start`, preserving build-time `NEXT_PUBLIC_API_URL`. Pin image revisions/digests consistently with repository policy; do not weaken existing digest pins. Include sentence-transformer model artifact preparation in build/controlled setup with a pinned model revision and checksum, or fail with an explicit missing-artifact message before serving decisions; do not depend on an undocumented first-request download. Build on target architecture and record image digests; set stop grace period so accepted worker jobs are resumable after restart.
- [ ] Implement explicit operations recipes with no auto-install/decrypt/production migration. `private-up` validates prerequisites and secrets presence without printing them, checks migration head and fails with the exact one-shot migration command if behind, starts DB/Redis/API/web/worker, waits readiness and prints private URLs. `private-down` stops only this project without removing volumes. `private-smoke` checks readiness and sanitized sync/run availability without creating a paid run or external write. Document Windows Git Bash and Linux commands against the selected checkout.
- [ ] Parameterize backup/restore target container/database/project explicitly; retain conservative defaults for existing callers but require a named target for drill. Add `pipefail` inside container shell dump/restore pipelines as well as outside; the current scripts can hide `pg_dump`/`gunzip` failures. Validate archive filename stays in `/backups` (no absolute user path or `..`), fail hard on database/table-check errors instead of treating them as an empty DB, forbid nonempty restore unless an exact target-specific confirmation is supplied, and avoid logging secrets. A dry-run displays resolved target identity only.
- [ ] Implement restore drill with separate generated 12-lowercase-hex IDs for source and target, databases `hyperion_test_<sourceid>` and `hyperion_test_<targetid>` in dedicated Compose projects tagged `purpose=restore-drill`, matching D1a run/project metadata. Refuse source=target or any nonmatching database name. Seed synthetic user/preferences/run/impression/events, write an actual compressed dump, checksum, restore into the clean target and check semantic row counts+FKs; compare run/report versions and confirm events still bind to restored impressions. Restart API/worker against this isolated restored target and verify authenticated retrieval. Never use `FORCE=1` against the existing Hyperion database. Destructive cleanup is limited to the verified generated project names.

```bash
just restore-drill
# Must report: source=hyperion_test_<sourceid>, target=hyperion_test_<targetid>, archive checksum,
# users/preferences/runs/impressions/events counts, migration revision, retrieval PASS.
# Exit nonzero on corrupted archive, wrong target, missing rows or failed foreign keys.
```

- [ ] Extend log processors to mask Cookie, Set-Cookie, Authorization, CSRF and provider key/query fields, nonce/callback URLs and free-text feedback notes; current query-key masking alone is insufficient for new events. Emit operation ID, pseudonymous user reference, run/job ID, version key, duration, terminal status and bounded error category. Do not emit recommendation payloads or whole settings. Test fake secret sentinels across login failure, sync retry, event note and narrator failure.
- [ ] Expose private operational summaries through structured logs and existing status surfaces: queued/running/failed/stalled sync counts, oldest job age, last-success freshness, provider retry/error categories, cache-hit/generation duration, duplicate request/event replay count, successful quota spend and failure-without-spend. Define “stalled” as no heartbeat for more than D1's lease timeout, not an arbitrary user-visible progress percentage. Record counts with no user ID metric labels. A private runbook gives commands to inspect each and the action to retry/coalesce/rollback; no external monitoring service is required for Stage A.
- [ ] Execute package config test, isolated restore drill, cold start, process restart during sync, persisted-run retrieval after restart and deliberate provider outage. Fresh review checks the deployment has not inherited host dev ports or production-default credentials, and backup data is not shipped inside artifacts. Document local backup volume is not host-loss recovery; require an encrypted operator-owned off-host copy before relying on a private remote host for irreplaceable data, and rehearsal from that copied archive before public release.

**Acceptance:** One documented private command starts the whole fixed-revision stack; failures are diagnosable without secrets; migrations are deliberate; prior runs survive restart; an isolated restore is proven with retrieval and recorded duration/size. Local package success alone does not prove the deployed Tailnet origin/cookie/login setup.

**Rollback:** Retain previous image digests and explicit compose inputs. Stop worker/API, back up before migration, deploy compatible previous images only if schema compatibility is demonstrated; otherwise roll forward or restore the verified backup to a separate target and deliberately repoint. Never run automatic migration downgrades or overwrite production to “test rollback”. Preserve all raw data and backups.



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.

Runtime timezone prerequisite: R1 owns the sole narrow tzdata==2026.5 pyproject/uv.lock addition, preserving all other locked versions. Q2 must include it in the private API/worker images and can set PYTHONTZPATH empty to prefer the pinned package dataset consistently. Prove real DST conversion; do not rely on a Windows system IANA database or silently reinterpret saved profile evidence when timezone data changes. See coordinator-seam-decisions.md and Python3.12 ZoneInfo docs.


A10 is binding: read C execution/account-context-contract.md and account-context-review.md. D1b owns expected-incarnation/CSRF helpers, D2-D5 use strict new private dependencies, U1 transport captures originating-view scope, U2-U4 pass it, Q1 verifies two-page account switching, and Q2/Q3 document the limited legacy compatibility. New privacy endpoints never permit missing account context. Do not auto-rebind an old action after re-bootstrap.


D1b subsequent offline runtime proof: the exact11-file local model was verified and loaded with HF_HUB_OFFLINE=1, TRANSFORMERS_OFFLINE=1, local_files_only; synthetic canonical input yielded384 finite normalized values (norm1.0000000918). Source catalog/encoder.py owns sole identity and optional encoder_directory; absence gives explicit tag fallback. Reuse the eventual reviewed D1b report rather than rerunning exploratory discovery. Q2 still must package controlled files/license text and prove the actual image/runtime works offline.

Reproducible test-source prerequisite: original ec25e4c baseline was locally ahead of cached origin/main by2 at P0; do not assume a remote shallow checkout already contains the exact required baseline Git object. R6 compatibility tests require 94e5559f1c0a45e275d0f92435c24511aa4da71a/tree locally and never fetch. If delivering self-contained source for offline test reproduction, a private Git bundle including the reviewed integration ancestry is an appropriate option; ordinary app image/source archive need not contain Git history but must document the test prerequisite honestly. Do not publish or push merely to satisfy this prerequisite. Source Git/ignored private-capture data remain separate; exclude credentials/raw baseline artifacts from distribution. Choose packaging consistent with approved Q2 scope, no extra external service.
