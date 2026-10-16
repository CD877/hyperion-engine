# Q2 private package, operations and recovery evidence

Draft status: implementation and measured package qualification. The serialized final derived-image restore, one isolated SQL setup-case rerun, final scan and coordinator review remain pending. This is not M2 or public-release approval.

## Source, ownership and artifacts

Selected checkout X:/Projects/Hyperion-worktrees/private-operations; branch codex/hyperion-private-operations; exact accepted clean base e8f37a66f7743911aa999aaf9a568647fd42ec09. Original X:/Projects/Hyperion/main ec25e4cf, its runtime/data and user files were preserved. C staging is not the source repository. Authorized checked exact-path Git worktree fallback was used because native tooling selected non-Git C staging.

Own provenance: cold-worker correction9446aab, lint8043ed9, honest WIP34a7c930c3c7aa817da5a0a18de1413f57fd6d16, bounded frontend context70868d5. Explicit parent-accepted E1 integration860a023082ef6f9cea0c11eea10704da7b91221f merged as4896006177215de8b60097fc24e5bf0c40646401; accepted E2 abc6d8d1f7cbc5c6f4d4baaba840825160ca6c4d merged via851ba54. No unreviewed producer change was adopted.

App implementation freeze **c4a7f6cfa46b78f45a1783fc7a51bcb0395111f6**, clean when built. Private datastore OS-layer/config freeze **1f213a241f8d73e2c9f56069222be87ea452d241**, clean when built. Later infrastructure/docs/test metadata do not relabel the unchanged app bytes. Final review HEAD is the subsequent evidence commit; source/image correspondence is this explicit tuple:

| Image | Exact source label | Actual immutable image ID | Bytes | Build seconds |
|---|---|---|---:|---:|
| API/worker/migrate | c4a7f6cfa46b78f45a1783fc7a51bcb0395111f6 | sha256:fc53004c6cf4f0c5e5e90cffc48533d71d1af1ba539097e4443d6424d9725edb |2974563134|7.5902892|
| Web | c4a7f6cfa46b78f45a1783fc7a51bcb0395111f6 | sha256:dc2203d6b202c5361a1efd8f3b708806839929417171d0fd2ab7b088063b9a86 |250439322|64.7682041|
| Private PostgreSQL |1f213a241f8d73e2c9f56069222be87ea452d241|sha256:9765932390b8d960ddfef7c0d2ac89de8a2f9be9552d36c319937542a5853bcb|173668596|16.165353|
| Private Redis |1f213a241f8d73e2c9f56069222be87ea452d241|sha256:724cbc435324bbbc49959b6b9db727618e420776200f06d5b8701ff290c2e5e4|18776028|3.3870455|

All linux/amd64, local only; app named10001:10001. Exact image IDs equal Docker Desktop iidfiles. App Compose is read-only/cap-dropALL/no-new-privileges, bounded tmpfs, protected read-only .env and read-only packaged model, rotated logs, loopback127.0.0.1:8000/3000 only, no datastore published ports, independent actual sync worker, explicit migration. No implicit dev override/install/decrypt/migration/journal initialization. lowercase justfile explicitly selects C:/Program Files/Git/bin/bash.exe on Windows; never WSL/bare host bash.

Earlier measured builds are provenance, not final certificates: backend34a7 imagee8785913,2974873179B/268.8687223s; web70868d5 image8e900d5d,250426493B/65.837031s. Accepted E1 source48960061 backend sha256:3b699072fcb3f4c37726bf0cebab27add70f0cc7f55616dc637484167296d874 built6.8812262s; web sha256:130ab007e1340e389c639171312456e1a2ce3504fc61c0dc1564d07679411233 built74.727419s. Full journal/lease restore drill used source489/image3b699; final c4 adds trusted byte proof/cold readiness/offline model/PID1 graceful shutdown. It does not claim the earlier full drill executed later logging/signal/OS bytes.

Own production edits stay in existing ingestion runner, logging/middleware, sync worker/entrypoint/status, canonical run and event services. No new DTO/service/schema/dependency, D0 guard/factory edits, host tuning or provider provisioning. Parent-owned E1 privacy and E2 frontend fixes retain accepted provenance.

## Pins and trusted offline proof

Python3.12.15 amd64 base sha256:2ed6491b93cd49272ee6de2b5a38440c3448360322c089fc23e370722d74179d; uv0.11.7 sha256:733b4042187702f832f7fdecb3aff14a61b288c4ca37af188bb5715c1caebaf8; Node22.23.3 amd64 sha256:efd0ab5780c2d9ab1f0f869571a00d5edb17793bff4cce4a2792e3eb0ffc7562; pnpm9.15.9. uv.lock SHA256b43b4d8706ab6311e2257b738ef52d8d0344dcf131ce2d7663ad596b0bec84cf; accepted final pyproject SHA25671726c8d2a1bfcd11c152a88c154daefe453486f9a251eb52588b6fec4714557 includes Ruff config. Accepted F1 production audits remain backend104 installed Linux pins/frontend actual production audit0; no repeat broad audit/model download or unrelated lock edits.

Public-only model context C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q2-package/model-context contains only verified model/licenses copied from accepted F1 context. Eleven files91578367B; upstreamc9745ed1d9f207416be6d2e6f8de32d1f16199bf; manifest338a97afe513c8ca18351d5c4fdf6e2931f5ad5858fb982d09b5d9a4c4ab9c3d. Apache2 license/attribution included outside fixed model directory. No private cache/capture/config shipped.

Independent HOST-selected manifest SHA256ec00767a1fb5e85882ae9198b3f2243fd8a760835f6d99b7b76f03f21c79bbd2 records153 runtime files with Git blob IDs and selected worktree byte hashes (including actual line endings). Probe embeds expected manifest/source before reading mounted file, not runtime self-asserted hashes. Final image matches all153. Actual --network none/read-only/cap-free/UID10001 runtime yielded CPU384 finite normalized values, norm1.000000020694947; missing/mutated artifacts rejected. tzdata2026.5/PYTHONTZPATH empty, London winterUTC+0/summerUTC+1. Evidence C .cache/q2-package/offline-final-probe.log. Old F1 probe correctly failed stale pyproject expected hash; first new probe assumed wrong private_preflight destination; both task-probe errors corrected using selected source/layout, then unchanged image passed.

## Primary patch and OS evidence, 2026-10-16

[Python3.12.15](https://www.python.org/downloads/release/python-31215/) and [Node22.23.3](https://nodejs.org/en/blog/release/v22.23.3) are verified released patches. [Node October21 notice updated October14](https://nodejs.org/en/blog/vulnerability/october-2026-security-releases) announces HIGH fixes for22/24/26 with no released details/patch. Reachability unassessed. Explicit parent ruling qualifies latest22.23.3 for private-loopback package only; refresh/revalidate when published and recheck before freeze on/after October21. No vulnerability-free/remote/Tailnet/public security certificate.

Baseline/D0 pins remain unchanged: pgvector pg16@6f2fedef8e4311682b3a5989a21bf527d3310ab5421258ad6e41e52955c16294 measured16.13; redis7-alpine@84b07a33a16c4584d2933128ffb28b66ee4d3284ac9dc327a5170782d5cf5b27 measured7.4.8. Official [PostgreSQL16.15 security notes](https://www.postgresql.org/docs/16/release-16-15.html) and [Redis7.4 security notes](https://redis.io/docs/latest/operate/oss_and_stack/stack-with-enterprise/release-notes/redisce/redisce-7.4-release-notes/) required same-major PRIVATE patch selection. Exact upstream bases a97d77306ff47cc1d8add4d000cec2207da2e110746318df3137ce53c337ca30 and ca0acbb137c1dc3339c8b147a58fd6f42775d4599327b50e7b116c23de501af2. Actual server/pg_dump/psql16.15 Debian16.15-1.pgdg12+2, pgvector0.8.2, Redis7.4.11.

Private derived OS layers update PostgreSQL pcre2 10.42-1+deb12u1->u2, Perl5.36.0-7+deb12u3->u4, tzdata2026b->2026c. Redis libcrypto/libssl3.3.7-r1->r2, zlib1.3.2-r0->r1, tzdata2026d->2026e. App timezone package2026.5 is separate.

[Debian tracker JSON](https://security-tracker.debian.org/tracker/data/json)83006222B/SHA256a19270dc2c21181ddaec320d7961056537b34699d100226fa5a779b3f08c4ecb; final actual installed **ii** dpkg inventory/native version comparisons:

|Final image|Installed source/version pairs|Fixed-version comparisons|Missing published fixes|Unresolved records|
|---|---:|---:|---:|---|
|Backend|75|664|0|133:82 not assigned/50 unimportant/1 low|
|Web|65|457|0|111:68 not assigned/42 unimportant/1 low|
|PostgreSQL derived|94|792|0|155:95 not assigned/59 unimportant/1 low|

These are tracker records, not reachability or a complete vulnerability count. PGDG server/clients assessed upstream separately. Initial unfiltered dpkg -W included removed rc residues and falsely suggested installed Python3.11 gaps; actual installed/candidate checks disproved that. No applicable advisory was suppressed.

Redis OSAlpine3.21.8: actual APK **source origin** map includes OpenSSL subpackages,14 source/version pairs;71 native apk comparisons against [v3.21 main](https://secdb.alpinelinux.org/v3.21/main.json)/[community](https://secdb.alpinelinux.org/v3.21/community.json),0 missing published fixes. Dataset hashes65626ec1e9598c72e70fcce180f1da53ce1cce82d363e26bf1e2b1c0c419a188/018a2dbbd641a4a83db720cf52b39a7386da40f8a1ee44ae3cb18015c17f826e. Initial Windows text stdin added CR to versions; rejected and corrected to binaryLF/exact triple assertions. Unknown/unfixed issues/reachability remain unassessed. No ignore/floating tag/private upload/external scanner service.

## Protected operator configuration and actual package

Permanent task/project **e09811888780 / hyperion-private-e09811888780**. Explicit protected **C:/Hyperion-Private-Config-e09811888780/compose.env**, runtime.env/setup/history receipts outside OneDrive. Existing marker-owned journals **X:/Hyperion-Private-Erasure-e09811888780** and **I:/Hyperion-Private-Erasure-e09811888780**, actual independent disks2/0 partition2. Fresh distinct strong app/PG/Redis secrets; no original env/DB attachment.

Actual current-user+SYSTEM-only owner/ACL checked for roots/config files, aliases refused. Marker visibility before controlled NEW-root UID0 CAP_CHOWN-only hardening; ordinary named10001 cap-free runtime. Permanent roots separately passed file+directory fsync and cross-container nonblocking flock, new synthetic probe files only, helper/probes removed without history edits; evidence permanent-storage-proof-{pointer,result}.json/taskb7bfbcd1c27c. This qualifies bind/storage mechanism, not physical power/host-loss/offsite durability.

Actual fresh unmigrated private-up refused with migration_required after correcting MSYS container-path rewrite. Explicit private-migrate upgraded0001->0012 with apps stopped. Complete initial startup27.0332205s; final c4a7 startup27.1359134s; real preflight/health/ready and separate actual worker smoke passed. Final post-derived-image startup/inspected runtime receipt: PENDING timed-window completion.

Real idle CLI worker previously LinuxPID1 ignored default SIGTERM through150s grace, exit137. Narrow existing entrypoint now stops newclaims after maintenance, wakes idle wait, finishes current slice, disposes clients/engine. Deterministic idle/active/preclaim RED->GREEN3. Actual final PID1 SIGTERM exit0 in0.907s (<15 deadline). Existing crash/lease/generation fencing retained; no Windows Proactor Unix-signal claim.

Only after synthetic qualification and apps stopped, existing authorized STEAM_API_KEY reused privately in new runtime.env, no value output/build-context copy/original size/mtime change. Running-app copy negative refused without mutation. Optional narrator/IGDB disabled. Provider validity/interactive Steam/current owned profile/useful decision remain Q3.

## Explicit public catalog bootstrap

Approved protected inputs ONLY baseline-export/backend/evaluation/local/2026-10-15/{manifest.json,catalog.jsonl}. Manifest SHA1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f; catalog112291575B/19219rows/SHA395e7cfc4692ed736d97893f55523a8e328e1b1f3dc7b294e2fbe5c765707633. Capture schema0009/source94e5559f1c0a45e275d0f92435c24511aa4da71a/as_of2026-10-15T20:43:15.659898+00:00. ACL/hash/count/bytes/provenance checked; no account bundle/dump/liveoriginalDB/recrawl.

Stopped-app/current-schema/exact empty-target importer streams allowlisted public columns250-row batches in one transaction, receipt after commit. Actual19219 rows/vectors,0 verified embedding provenance/users0/schema0012. Historical updated_at range2026-04-21T16:58:15.229696Z->16:58:18.234276Z preserved. Empty schema-valid name initially rejected atomically; RED regression fixed preserve-empty/minimal classification. Input3 tests pass; guarded SQL prove nonempty refusal and501-row late-invalid-column whole rollback. Malformed/hash/path/count/unsupported-column negatives reject. No freshness stamp/full embed. Optional existing embed CLI explicit later; actual current owned membership/profile Q3 gate.

## Actual isolated full restore/journal/worker drill

Successful **9d19ba4debdd**, image3b699/source48960061. Source D0 **b9c421c476d7** / hyperion_test_b9c421c476d7 / protected env C:/Hyperion-Private-Config-9d19ba4debdd/source-identity/hyperion-test-b9c421c476d7.FLjIhX.env; target **d055bc865eec**, matching DB, target-identity/hyperion-test-d055bc865eec.3OY9xk.env. Unchanged D0 writes generated identity/secret env before Docker; wrapper protected identity directories and sanitized JSON/app pointers precede app/archive/destructive use. Separate lifecycle apps/archives/journals never become D0 app/backup services or volumes. Unchanged strict guard repeated host/helper: generated12hex/loopback/nondefaultports/sentinel/Compose labels/connectedSQL. Source != target.

Actual compressed synthetic backup12854B/SHA **867af7134d3bf1a4ec68716eaf2b3f554109540dd81f87a72904fd6bf01f3c60**, dump/copy/checksum2.172s. Restored users/preferences/runs/impressions/events1 each, event->impression->runFK valid, migration0012, saved-run-v1/reportpolicy/revision/profile/builder/policy versions retained. Actual authenticated API saved-run retrieval passed across restart.

Actual backup -> fsync failure(no deleteack,SQL account retained,divergent journal quarantine) -> known synthetic complete-prefix repair -> erase -> restore olderarchive -> missing/stale histories refused -> independent latest mirrored-copy recovery with primary mount omitted -> explicitreconcile -> sameSteam/newgeneration. Latest104B history SHAc4c2b9a9b1c253f95de6b8e0358a215e5c06d371e463b69afffaa05d40dad599; existing Journal machinery, no hand-written intents. Oldsession401/assertion409/run404; newgeneration syncstatus available.

Real CLI worker contacted owned local TLS fixture, stopped during owned-games request; real120s lease elapsed without clock/SQL rewrite, samejob attempt2/library/profile/terminal succeeded. Only ownedprovider stopped; nextjob queued/provider_unavailable. No external Steam/paidprovider. Began04:00:56.930Z, completed04:06:06.078Z; appstop -> guarded target/sourceD0down -> exact scratchcleanup passed04:06:15.414Z. C .cache/q2-package/drills/9d19ba4debdd retains pointers/boundedlogs; secret scratch/envfiles removed. No drill D0/apps remain.

Failed cases retained, all actual guarded downs/exact scratch cleanups completed:2c93f27b4edf PS5ACLmodule/noD0;24959302dcd0 .NET4ACLpartial/noD0;bc66413af93e source9f7972b1dae5 MSYSstatepath;f9ef16f5344b source8623b34684c8/targetffd3899f21b1 AppData bind runtime.env appeared directory/marker absent;853051d9133d source1fbb9dd22452/target909d2e128a2c MSYSbackuppath;2a5f1413e81a source451fb918800e/targetc66a89d144c4 APIwait;68285b26ada4 sourcee86314dd3fd5/target96533bf332f8 stderr identified fixtureCA missing before setup. AppData observation is not an asserted host rootcause. Residual empty Docker-created dirs checked/removed only after teardown. New C-root markers/file mount succeeded. PS7 explicitly required; host paths normalized/MSYS container rewrite suppressed.

## Patched private archive qualification

Prepatch catalog backup39286116B/SHA1b9f271fd5b6fc4d53165e45ef8fc99301d311b48cae679eb8fd2ce973f0b4dc retained privately. Same-major patched upstream images preserved19219vectors/provenance0/users0/schema0012 and real vector distance query.

Patched pg_dump/psql16.15 actual compressed backup39286119B/SHAb608fdbf490f8766e06389259ce26156ebaa916241cd1fffb38c3cd09d0511d0, backup18.907s/confirmedrestore4.594s, counts/timestamps unchanged. Real denied-role pg_dump plus successfulgzip propagatednonzero/no finalpartial; real SQLerror rolledback preceding CREATE TABLE. Actual existingpartial collision exposed set-e AND-list defect; single [[ ]] guards fixed it, rerun preserved exact sentinelhash. No FORCE bypass/default-nonempty/error-as-empty accepted. Final **derived OS-layer** focused restore/vector check PENDING R6HTTPwindow; no repeat fulljournal/lease/900.

## Checks, evidence commands and boundaries

Host secure Python X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe reused with explicit PYTHONPATH=X:/Projects/Hyperion-worktrees/private-operations/backend/src. No editable-source fallback/install/modeldownload.

- Explicit GitBash `-c 'just private-package-test'`: PASS final actual synthetic resolvedCompose,14 unsafevariants, actual backend/frontend Docker COPY nested-secret/log/cache/backup sentinels excluded, exact probe cleanup.
- `python scripts/tests/test_archives.py`:5PASS (1.826s latest). Real pipeline/transaction/collision proofs above supplement controlled CLI checks.
- `python scripts/tests/test_catalog_bootstrap.py`:3PASS (0.043s); guarded SQL2PASS atomic/nonempty/unknownprovenance.
- `python -m pytest backend/tests/observability/test_worker_shutdown.py backend/tests/observability/test_operation_fields.py backend/tests/observability/test_logging.py backend/tests/observability/test_worker_entrypoint.py -q`:24PASS/7.00s, meaningful RED->GREEN import/redaction/exception/idle/active/preclaim.
- `python -m mypy backend/src/hyperion --config-file backend/pyproject.toml`:135filesPASS after finalsignal change. Focused Ruff/diffcheck passed; finalaggregate rerun belongsQ1.
- Actual build commands: `docker build --platform linux/amd64 --build-context encoder=C:/.../model-context --build-arg REVISION=c4a7... --iidfile ... -f backend/Dockerfile backend`; equivalentweb with NEXT_PUBLIC_API_URL=http://127.0.0.1:8000; datastore builds `docker build --platform linux/amd64 --build-arg REVISION=1f213... --iidfile ... infra/private-{postgres,redis}`. Full command logs/result JSONs retainedC .cache/q2-package.
- Actualdrill: `just restore-drill --image sha256:3b699072... --evidence C:/.../.cache/q2-package/drills`; explicit recipe fullimage required, strict guard no skip/livefallback. Source/target pointers above.

Focused guarded SQL D0 **21cf0f111555**:44PASS+1SETUPERROR/35.65s (new lease-summary/catalog SQL and run/event semantics included). Onlyerror backend/tests/data/test_runs.py::test_each_claim_poll_refreshes_request_and_preserves_claimed_as_of[midnight], fixtureflush WindowsProactor _overlapped.BindLocal WinError10055. Not productassertion/skip/host-cause proof. Production default bounded/preping and intentional sharedtestNullPool/guard unchanged. ExactD0down passed. ONLY this sameguard case rerun PENDING R6HTTP completion, preserving original failure independent of rerun.

Parent reports R6ONE900 reached224.0546875MiB on frozen1d1ff404 secureWindows runtime; timedHTTPphase pending here. Q2 neither duplicates/extrapolates fill nor claims Linux image latency. Q1 owns final browser/backend/commonhead aggregate. Q3 owns actual Steam/privateflow and claim reconciliation. Runbook docs/private-operations.md covers explicit build/config/catalog/migrate/up/smoke/down/backup/restore/rollback, bounded queue/stall/freshness/retry/cache/generation/replay/quota logging and A10 legacycompatibility.

Actual verified Gitleaks8.30.1 executable SHA17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c; official archive/provenance in secret-scan-preflight.md. Stagedc4a7 121493B/0findings; staged1f213 4045B/0findings, same tool processPATH only. Finalexactcommitted delta scan PENDING subsequent evidencecommit; hook silence not proof.

Author self-review inspected owned production deltas, exact accepted source merges, trustedimage hashes, fail-closed shell/SQL/cleanup and actual negative findings above. Parent ONEfreshcombinedreview/scopedclosure/integration and laterwholebranchreview remain. Localvolumes/twodisks do not prove offsite/hostloss/powerdurability; encrypted operator-owned offhost archive/latestjournal/copied-byte rehearsal required before relying on remote host for irreplaceable data/publicrelease. Node announcedpatch unresolved; actual current Steam/profile/usefuldecision Q3. No public/Tailnet/DNS/firewall/payment/providerprovision/publicpush/publication/messages/globalprune/unrelatedkill/TCPtuning/hostshutdown/powercut/unmount/originalenvmutation/accountcapturepackaging occurred.
