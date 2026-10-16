# Final cb1 private runtime — accepted component evidence

The same final Astra reviewer accepted the actual cb1 runtime/source mapping and
readiness receipt. Report-only producer237bf908 was mechanically adopted as
b1e5aa8 onto clean8e55bf5. Both owned committed files match the producer exactly.
Application inputs remain cb1f78ac094ea2e5ed400e001ad1ee08095961b9.

Backend image8392f05338d738f1983f78f59709cf86af840c783511210df6c59b754bc5e0a1
and web image228b83bb17aa69824a37ccd2bda99d86897481cd58b83a5f5293a4afbe469f4d
were actually built from the new cb1 archive. Runtime161 and COPY210 manifests
match the approved Q3 application-input manifest. All41 historical operational
controls are byte-identical, allowing the old adbd operational archive and its
active PostgreSQL init bind to remain. The new standalone release validator is
not an operational dependency and runs from current source.

Packaged CLI/permission probes, actual model/startup checks, canonical config,
readiness, unauthenticated401/CORS, loopback/nonroot/read-only/capability controls,
Redis authentication and worker termination/restart passed. The same PostgreSQL,
Redis, physical mounts, schema0013, public catalog, secrets and two journals
were preserved. No migration, full restore, model audit or fixture refill was
repeated. The safe runtime receipt is
C:/Hyperion-Private-Config-e09811888780/runtime-receipt-cb1f78ac094e.json,
SHA256860e1fab223c14d3351f8b867d6f4e84196f2439c4cf9df80642c6bf37809dbb.

The committed integration report has SHA256
7d091c96a9eb3dc46a7ee76141cfdf80648401d53d5dbada0e39c331078d40b5.
The producer/C working report has SHA256
6371d685cd936c1db410f5164eae4f017384d6523b44205a4f71885018131eaa.
These raw-byte identities differ solely because Git normalized268 CRLF endings
to LF; the complete text is equal after that normalization and committed blobs
match exactly. The retained overstrict changed-layer-count controller assertion
is disclosed; actual file/model identities passed. No claim of identical full
images or new Linux HTTP timing is made. The final Q1 failures, browser run,
Steam operator flow and release artifacts remain separate acceptance gates.

## Historical integration checkpoint
# Q2 private operations integration

Reviewed source: `X:/Projects/Hyperion-worktrees/private-operations`, clean `70dbdec8c625e26d28f4dd3e9a132d2490806c66`. Initial combined Astra review at `976a2b2` found canonical-versus-resolved Compose selection and empty explicit latest-restore defects. The same reviewer approved scoped closure of `976a2b2..70dbdec8`, resolving both with no new important findings. See [review](q2-private-ops-task-review.md) and [producer evidence](q2-report.md).

Accepted integration base was `e8b0eb12b3f36f1d25f540efbe62706601adf9b1`. Eleven source nonmerge commits were mechanically cherry-picked in their original order, without conflict, ending at `85348307da33e8687d6c61db056520334d6a4525`. Every one of the 55 Q2-owned changed paths is byte-identical to reviewed source70dbdec8; accepted R6 evaluation modules and records remain present. No product fix was authored by the coordinator. `git diff --check` passed.

Source-to-integration mapping: `9446aab→43a6b8a`, `8043ed9→57b4abe`, `34a7c93→b522352`, `70868d5→0898f0e`, `c4a7f6c→4e8ecb0`, `1f213a2→353dafd`, `e31f901→eb04d05`, `6bb445d→79911db`, `43d8af7→c0ae7e1`, `976a2b2→1822237`, `70dbdec→8534830`.

The existing private runtime remains an explicit historical source/image tuple: app sourcec4a7f6c, backendfc53004c, webdc2203d6; PostgreSQL source43d8af7/imagecb0ec8e4 preserving pgvector0.8.2; Redis source1f213a2/image724cbc43. Protected configuration and two independent-disk journals remain outside source/build contexts. No image was relabeled, live data reset, provider operation performed or original configuration changed during integration. A final accepted common-source application build, explicit P1 migration, readiness and genuine Steam flow remain required.

The producer's full recovery, archive concurrency, logging/worker, model/runtime and security qualifications retain their exact source/runtime scope. Historical Windows SQL44PASS+1setupError and isolated1PASS remain separate results. R6 actual900 storage224.0546875MiB PASS is separate from failed GET/POST HTTP latency; those failures are not waived. P1, common-source Q1, full Q3 and whole-branch review remain pending. M2 is not yet achieved, M3/M4/public remain unassessed, and no private efficacy claim is made.

Coordinator focused integration checks at85348307 used the existing explicit F1 Windows Python interpreter and native Git Bash: canonical selection **4PASS/14.425s** (including synthetic conflicting entrypoints) and archive safety **7PASS/2.371s**. Native `bash -n` on common/up/migrate/catalog/restore passed. These checks never launched a real runtime or read real protected configuration. The full common-source backend/frontend/browser gate remains assigned to Q1 after P1 and Q3 code freeze.

Actual checksum-verified Gitleaks8.30.1 scan of literal committed range `e8b0eb12b3f36f1d25f540efbe62706601adf9b1..7188283cec6e6d9f660c9943aa7faca5d02901bc` inspected **12commits/268547bytes**, exit0 and zero findings. Redacted receipts are in C staging `.cache/q2-integration/e8b0-to-7188283.{log,json}`. No allowlist or scanner override was used. This subsequent result-only note lies outside that range and receives the staged hook check; it is not silently included in the committed scan.
