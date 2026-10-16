# Q2 private operations — in-progress checkpoint

This is an incomplete implementation checkpoint, paused at the coordinator's explicit safe-boundary request so a separate privacy concurrency defect can be fixed. No Q2 completion, runtime acceptance, recovery acceptance or M2 claim.

Selected checkout: X:/Projects/Hyperion-worktrees/private-operations; branch codex/hyperion-private-operations. Exact accepted clean base e8f37a66f7743911aa999aaf9a568647fd42ec09. Original X:/Projects/Hyperion and its runtime/data/user files were not changed. Native worktree tooling was bound to non-Git C staging; explicit authorized exact-path git worktree add was used after checking accepted HEAD/status and absent target.

## Implemented and measured prefix

- Cold worker import defect: fresh direct sync.worker import and actual module command `python -m hyperion.sync worker --help` failed with the ingestion.runner → partially initialized worker cycle. Deferred the legacy adapter's worker import inside ingest_once. Public ingestion exports retained. Three fresh-process regressions pass. This is import/CLI proof only, not execution of a real queue job. Commits 9446aab and 8043ed9.
- Package-invariant test RED explicitly failed for absent validator. New validator plus actual synthetic baseline/private Compose resolution pass. Twelve deliberately bad configuration variants reject datastore ports, non-loopback API, absent/wrong worker, root/writable runtime, oversized build context, development mount, writable secret, absent revision/readiness and unready datastore conditions. Backend/frontend context allowlists exclude unlisted inputs.
- Dockerfiles/private overlay and launch/down/migrate/smoke scripts are implemented but NOT BUILT/LAUNCHED. Frozen uv/pnpm commands, named UID/GID10001, explicit migration separation, read-only runtime/secret mount, same backend image for API/worker/migrate, no published datastore ports, loopback app listeners, journal mounts and 150-second worker stop grace are included. Config checks require explicit protected inputs and immutable local image IDs. Actual package qualification and negative startup proofs remain outstanding.
- Logging RED: six new recursive-header/query/callback/feedback/std-library/pseudonym cases failed against accepted behavior. Recursive processor and shared Hyperion standard/structured JSON output now pass all six plus ten existing masking checks. Middleware logs bounded categories without exception messages or client IP. Narrow sync/run/event metadata and actual-lease queue summary are implemented; real SQL queue-summary regression is authored but NOT RUN.
- Archive scripts now use explicit project/container/database/role, contained basename-only archives, inner and outer pipefail, SQL error propagation, exact target-specific nonempty confirmation, dry-run identity only and no FORCE bypass. Five controlled-CLI behavioral tests pass. Real compressed dump/restore and corruption/pipe failure qualification remain outstanding.

Commands executed at this checkpoint:
```powershell
# Explicit Git Bash, never WSL/bare host bash.
$env:HYPERION_PYTHON='X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe'
& 'C:/Program Files/Git/bin/bash.exe' scripts/tests/private_package.sh
# PASS: 2 unittest methods (12 unsafe subcases), actual Compose config PASS, context allowlists PASS.
& $env:HYPERION_PYTHON scripts/tests/test_archives.py
# PASS: 5 tests, 1.349 seconds.
$env:PYTHONPATH='X:/Projects/Hyperion-worktrees/private-operations/backend/src'
& $env:HYPERION_PYTHON -m pytest backend/tests/observability/test_operation_fields.py backend/tests/observability/test_logging.py backend/tests/observability/test_worker_entrypoint.py -q
# PASS: 19 tests, 6.31 seconds.
```

The secure F1 Python executable is reused with explicit selected PYTHONPATH and subprocess source origins. No lock install, old runtime mutation, model download, broad F1 repeat or duplicate R6 fill.

## Runtime identities and security assessment in progress

Reusable accepted F1 Linux dependency/model image: sha256:0d20edcd270c5ab2ce82518da346160ec514e304f47b2c9407cb46c358c4aa77, 2,998,870,456 bytes, UID10001:10001; source adc70bbb. This image is NOT relabelled as final Q2 source. Lock hash b43b4d8706ab6311e2257b738ef52d8d0344dcf131ce2d7663ad596b0bec84cf. Existing public 11-file model/manifest/license preparation will be reused after final staged byte checks; not yet copied into a Q2 build.

Pinned Python3.12 official security patch is [3.12.15, September30](https://www.python.org/downloads/release/python-31215/); existing linux/amd64 input sha256:2ed6491b93cd49272ee6de2b5a38440c3448360322c089fc23e370722d74179d retained. uv0.11.7 amd64 sha256:733b4042187702f832f7fdecb3aff14a61b288c4ca37af188bb5715c1caebaf8 and pnpm9.15.9 retained.

Live Docker registry inspection resolved [Node22.23.3 LTS September23](https://nodejs.org/en/blog/release/v22.23.3), index sha256:c3de60bf2f9dd0ac6370e6117950ff62d6e339527e7472301c9c78a017978392, linux/amd64 sha256:efd0ab5780c2d9ab1f0f869571a00d5edb17793bff4cce4a2792e3eb0ffc7562, official docker-node source81f419144a1251854c6d9afb09eaa39928e724e8. [October21 security notice, updated October14](https://nodejs.org/en/blog/vulnerability/october-2026-security-releases) announces HIGH fixes for22/24/26, with no details or released patch at inspection. Reachability remains unassessed; latest published22.23.3 is qualified only for intended private loopback package work. Refresh/revalidate when patches publish, and recheck before final freeze if October21 has arrived. No vulnerability-free, Tailnet/remote-production or public-security claim. Base OS package inventory/advisory assessment and built image identities/sizes/durations remain outstanding.

R6b explicitly selected the accepted secure Windows runtime for its ONE definitive900-run/actual HTTP report. Q2 will consume that declared environment with its latency limits; no duplicate fill. Q1 owns final browser/aggregate gates.

## Safe resource boundary

No Q2 Docker build was launched. No Q2 containers, databases, networks, app processes, worker processes, journal roots, operator configuration, ACL changes, archive staging or source/target D0 IDs/env pointers exist yet. The task purpose-filter Docker query returned zero containers. No background Q2 tools remain running. D0 files and factories are unchanged.

Remaining: package/command tests, lowercase justfile recipes, complete runbook, model context/hash proof, image build/OS assessment, protected new operator configuration/journals on qualified separate disks, explicit migration/preflight/restart/outage proof, actual guarded source+target compressed recovery/semantic FK/version/API/worker retrieval, backup→erase→restore→latest-journal quarantine/reconcile→old-generation rejection/new incarnation, final delta secret scan, author self-review, scoped fresh review/integration. No real Steam value has been read or copied during this prefix. No public push/publication/external provisioning/messages.

Failures retained: expected cold import and logging/package RED failures; one initial new regex literal syntax error corrected before the19-test GREEN; focused lint found a long test literal (closed in8043ed9) and later new preflight import/line formatting (being closed in this checkpoint). No failing required SQL/runtime check was converted to a skip.
