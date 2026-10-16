# Q1 workflow checkpoint - E1 browser PASS; E2 recovery gate RED

This remains an implementation checkpoint, not Q1/M1/M2 acceptance. The original28/1 export RED history below is retained. Accepted E1 source860a023 was adopted and its actual browser regression now PASSES. Latest full29 on Node22.23.3 ran27 passed/2failed4.8m; focused follow-up3passed/1failed1.0m isolates the real E2 free-operation recovery defect. The prior test reset500 remains unclassified. No complete-matrix GREEN is claimed. Final common-head aggregate and fresh combined review remain pending.

## Source and runtime identity

- Selected checkout: `X:/Projects/Hyperion-worktrees/browser-workflows`, branch `codex/hyperion-browser-workflows`.
- Exact original base: `2523bdaf27f0ba219a4ae7b6cdff2b6f1ac6bc4c`. Old auth/lifecycle worktrees and their histories were preserved.
- Own initial checkpoint: `efbebb758a0badad66ebb936955b7305cc84a9bf`, then the coordinator-authorized exact secure source `e8f37a66f7743911aa999aaf9a568647fd42ec09` was merged without reset as `0cb451d09bc1cfc39f7a0491f2f2e410dee0783b`.
- Final owned code checkpoint: `0854880e64769ce0d6142b5daaaad80333ab008c`. Its delta against accepted e8f contains only tests, tooling, CI and documentation; no production source, auth behavior, dependency declaration or lockfile delta.
- All three original auth spec bodies remain byte-identical: Git blob `0907927f8157ff0b09f7381f70c79c0f882abd16` matches the original selected base.
- Isolated interpreter: `X:/Projects/Hyperion-worktrees/dependency-security/backend/.venv/Scripts/python.exe`. Actual runner proof imported `hyperion` from this selected checkout's `backend/src/hyperion/__init__.py`, overriding the interpreter's editable installation explicitly with selected-source `PYTHONPATH`.
- Observed Windows tools: Python 3.12.13, Node 22.19.0, pnpm 9.15.9, uv 0.11.7; FastAPI 0.135.3, Starlette 1.3.1, SQLAlchemy 2.0.49, Next 15.5.27. These are distinct from coordinator/Q2's chosen CI pins: Python 3.12.15, Node 22.23.3, uv 0.11.7 and pnpm 9.15.9. No chosen Linux image or future security release is claimed to have run here.
- Accepted lock SHA256: backend `b43b4d8706ab6311e2257b738ef52d8d0344dcf131ce2d7663ad596b0bec84cf`; frontend `09358dedc4f6f3c80395fcc836d7d108cb1618722c4d28b3cef609931269c705`. Both match F1's isolated runtime locks. Preliminary pre-adoption source locks differed and those early results did not certify F1.
- A temporary task-owned ignored node_modules junction read F1's modules only. At a no-running-app boundary its exact target was checked and only the junction removed. The selected checkout's own `pnpm install --offline --frozen-lockfile` then reused 460 packages with zero downloads and no lock edits. Original/F1 environments were not installed into or changed.
- Reused existing matched Playwright 1.64.1 / Chromium 1248 cache at `C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/browser-runtime-preflight-20261016`; no repeated browser install. All Windows shell provisioning used explicit `C:/Program Files/Git/bin/bash.exe`.

## Implemented behavior and boundaries

The guarded factory remains outside installed `src`. It uses actual OpenID validation, Redis sessions, CSRF, account generations, first-login enqueue, real worker claim/stage transactions, profile publication, canonical run/event/state/preference routes and streaming privacy routes. Only outbound OpenID verification and ingestion provider observations are synthetic. The 121-app provider uses the real parsers and truthful absent achievement observations; no completed profile/run, score, ownership or provider response success is manufactured.

Per-run token-only controls reset only repeatedly verified disposable SQL/Redis, hold original responses without changing headers, pause/release achievement work, advance a test-process clock and inject bounded failures. Real `run_claimed_job` executes in an API-owned task. Provider request budgets, a separately deployed worker process and actual Steam are not certified by this fixture.

Browser coverage includes anonymous Connect Steam and auth3; first value before achievements; saved/reload/history behavior; real free preference/state updates and revision conflicts; not_for_me support removal; scopes and unknown ownership; forced charge/idempotent replay/CSRF byte-identical retry; two-tab live quota and same-request replay across UTC midnight; events versus reported outcomes; immutable run/impression IDs; this-run dismissal and server-zone expiry; concurrent correction surviving dismissed-card unmount; current404 versus503 and paid uncertainty through real AccountShell checking; late A response versus B; real expiry; owner-only profile/export/run/events; streamed export and confirmation/focus; deletion with surviving Redis session and same-Steam new generation; blocked/empty/no-catalog/source-age behavior; keyboard375/1280/reduced motion/no overflow; hostile Unicode title and safe native Steam links.

Coordinator ruling: actual producers cannot supply verified catalog_capability(multiplayer_only) evidence. Browser assertions therefore prove actual social/duration/energy `not_assessed`, schema rejection and supported revision conflicts. Conditional social-conflict rendering is genuine typed unit-fixture coverage, **not** a passed real-route/browser capability. No capability metadata, saved run mutation, fake endpoint, skip or infrastructure waiver was added.

The accepted host runner architecture is retained: D0 owns only datastores, API/frontend are separate explicit loopback processes, and the worker is an API-owned task. An unused app Compose overlay was not introduced. Q2 owns deployed image/worker qualification.

## Guard, journals and CI

D0 guard/labels/sentinel/ports/SQL identity/stdout contracts are unchanged. The sole authorized D0 addition emits exact generated12hex run ID and persisted env path to stderr before Compose. A real-shell test with fake Docker observed RED then GREEN, proves persisted identity before provisioning and exact failed-provision cleanup, and verifies no credential values are printed.

The runner strips inherited provider/settings/journal paths, verifies D0 SQL and Redis before initializing its exact owned empty-history journals, and keeps pytest journals/checks and ephemeral logs/browser results inside run scratch. It stops/waits exact owned app processes before guarded D0 teardown, then validates and deletes only its own scratch. The new `--backend-only` mode applies that same seam to the complete backend suite; no second permissive guard or datastore definition exists.

CI now has full-history baseline-object proof for `94e5559f1c0a45e275d0f92435c24511aa4da71a`, frozen backend dependencies/static checks/guarded full backend job, frontend units/lint/harness lint/production and harness types/build, and an actual guarded browser job. It pins the coordinator-verified tool versions above, broadens infra/scripts/security/browser triggers, and uploads only sanitized synthetic PNGs/counter summary for three days on failure. Traces/video/storage state and auth headers/cookies are excluded. CI YAML parsed and required jobs/exact Node pins were checked locally; no remote push or CI execution occurred.

## Actual execution record

All browser invocations used the isolated interpreter with selected-source PYTHONPATH and the matched cache. Commands were `python -m tests.e2e_runner` plus the arguments below. State paths were reported before Compose and again before teardown.

| Run ID | Generated state `/tmp/…` | Arguments / result |
|---|---|---|
| afd06e6faf71 | hyperion-test-afd06e6faf71.adXRdL.env | `onboarding-decision.spec.ts --grep 121-app`:24 focused checks passed8.91s/build passed; browser1 failed profile0. Preliminary original source. |
| 866c223f2f4e | hyperion-test-866c223f2f4e.vasx4j.env | Same case:24 focused checks passed9.11s/build passed; diagnostic API startup failed on worker-first circular import. |
| 6884a3837e05 | hyperion-test-6884a3837e05.2P6Xg1.env | Secure adopted source:25 focused checks passed10.70s/build passed; actual121-app case1 passed10.2s. |
| c6e79b0b086d | hyperion-test-c6e79b0b086d.ogRliq.env | `onboarding-decision.spec.ts --grep-invert 121-app --max-failures=3`:25 focused checks10.12s/build passed; five browser cases passed1.1m. |
| f3db027524dc | hyperion-test-f3db027524dc.PKsddN.env | Privacy/recovery/DNA with max failures4:26 focused checks11.18s/build passed;10 passed,4 failed,4 not run; pending download wait also produced1 outside-test error. Explicitly not GREEN. |
| 7694a93ce54a | hyperion-test-7694a93ce54a.kbmSrl.env | Full `--max-failures=4`:26 focused checks10.54s/build passed; **28 passed /1 failed5.3m**, all29 ran. Only actual export40001 remained, but waiting for a missing response event masked the browser assertion with timeout. |
| 36bcf54e99ee | hyperion-test-36bcf54e99ee.BdGN6V.env | `ownership-privacy.spec.ts --grep 'export overlapping'`:26 focused checks9.06s/build passed; **1 direct RED12.5571s**, actual export-error UI versus expected download-start UI; actual40001 retained. No timeout/skip/xfail. |

The full29 ran on accepted e8f plus own WIP later committed in0854880. The subsequent observation-only export test refinement was verified by the final focused RED, strict types/lint/format; a full29 rerun on0854880 is deliberately deferred until the accepted E1/final common source. The previous three setup failures were corrected: token-only Redis count polling avoids renewing a1s session; current503/B isolation waits actual final worker completion; happy privacy waits the actual refreshed profile response. Separate first-value and concurrency regressions remain intact.

Fresh-process importing public `hyperion.ingestion` before the worker passes. Direct worker-first import exposed the existing production cycle ingestion.__init__→ingestion.runner→partially initialized sync.worker; coordinator assigned that separate product defect to Q2. Factory canonical ordering does not fix the product entrypoint. A worker completion callback now surfaces unexpected task/import exceptions as class-only evidence; pure provider/metadata/diagnostic tests5 passed2.35s.

Other actual checks: full backend Ruff check passed, Ruff format260 files passed, mypy135 source files passed; frontend production lint, explicit harness ESLint, production typecheck, strict `tsconfig.e2e.json` and touched Prettier all passed. Harness callback was renamed after React19 ESLint mistook Playwright's `use` callback for a React hook. Inherited caniuse-lite age and next-lint deprecation notices were retained. Full backend/frontend-unit aggregate is pending the coordinator's final common source; no stale full-suite counts are substituted.

## Remaining blocking export regression

Real Save corrections→concurrent `/profile` activity→immediate Download failed with asyncpg SerializationError/SQLSTATE40001 at privacy/service.py312, `SELECT users.auth_generation … FOR SHARE`, inside the existing REPEATABLE READ export transaction. The earlier owner-only export in the same run succeeded. The UI reported it could not download the complete export.

The retained test makes that ordering deterministic without changing actual SQL/results: hold the real profile activity call's existing user-row lock; observe the actual advisory-lock scalar return establishing export snapshot; release profile commit; assert the real browser reports download started. On current product it instead reports the real export error. The original broad matrix reproduced profile commit03:25:00.475 and export DBAPI error03:25:00.476 UTC. The focused final rerun preserves the same40001 and a direct assertion failure. E1 owns production investigation/fix; Q1 does not edit it. No overall browser/Q1 acceptance is claimed until that fix is accepted and rerun.

## Cleanup and synthetic artifacts

Each exact app→D0/state→scratch teardown completed, including failures. A final explicit audit found zero containers/networks/volumes for all seven exact project IDs, every generated state absent, all exact scratch roots absent and no listeners13000/18000. Original `hyperion-postgres`2f716a7d059f and `hyperion-redis`2d8d1f0c902c remain running/healthy. No global prune, host TCP changes or operator paths were used.

Scratch root was `C:/Users/owner/AppData/Local/Temp/hyperion-e2e-` plus respectively `afd06e6faf71-_h__nc_g`, `866c223f2f4e-b7erz7ti`, `6884a3837e05-scnnm1m_`, `c6e79b0b086d-u1mrej2g`, `f3db027524dc-hvmr66wx`, `7694a93ce54a-eolo63w6`, `36bcf54e99ee-tttc2bda`. Ephemeral raw logs/error contexts were removed inside owned scratch. Synthetic exports were consumed in memory; no saveAs, attachment or committed export was created.

Ignored screenshots under `X:/Projects/Hyperion-worktrees/browser-workflows/frontend/artifacts/e2e/` contain synthetic data only. Actual profile readiness is asserted before capture; narrow/wide no-overflow/keyboard/reduced-motion checks passed. SHA256:

| File | SHA256 |
|---|---|
| lead-1280-synthetic.png | b30d4573648146a09b0f9f915df683e30635f71284197590cd1b7e2390607c1c |
| lead-375-synthetic.png | cb57f82aef25241d72d37084d4d0a9c8a2b915b2bcc7701aa601c82baab16361 |
| profile-1280-synthetic.png | 6c7b0764a782abf0ed61cc32078e01249e48408f9646ec111c670ab547334bc5 |
| profile-375-synthetic.png | 2fe95a17da62a84b2bbff3c2a0f4f5f08d6724e9506b23758b43537410973bf4 |
| privacy-synthetic.png | aa3fc837dfdb28ac552c70ede5b5d4fdd3f66132d28c403b6862463b4446513e |

The sanitized summary is intentionally the latest focused RED (1 failure,12557.1ms), not a fabricated full29 summary. Its reporter serializes no test titles/error text/URLs/headers/cookies/attachments.

## Scan, review and continuation

Verified Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c` was used for actual redacted scans. Initial staged checkpoint84884 bytes and hook73973 bytes:0 leaks. Final staged fix24756 bytes and hook11854 bytes:0. Actual owned code range `e8f37a66..0854880` scanned2 commits/~85827 bytes:0. The report is scanned before commit and the final actual committed range is scanned afterward; exact final report head/scan totals are mirrored in the C verification addendum.

Self-review checked actual guard preservation, production/dependency delta absence, original auth blob, fixture ownership, no manufactured profile/run/capability, callback failures, real export regression and artifact sanitation. Fresh independent review remains coordinator-owned. This checkpoint releases the test/tooling slot safely while E1 is fixed/reviewed. Resume this same task on the explicit accepted fix/common source for retained regression/full29 and final aggregate. Q2 real independent-journal restore/package and Q3 human Steam remain separate gates.


## Accepted E1 continuation and blocking E2 checkpoint

Preserved cleanad157c2 and merged EXACT accepted860a023082ef6f9cea0c11eea10704da7b91221f without reset as4e1d9d609eebd79109be49c631c39290336e1dac. E1 producer/review/integration reports were read. No Q1 production/dependency changes; original auth3 blob remains0907927f8157ff0b09f7381f70c79c0f882abd16. Official portable Node22.23.3 ZIP checksum2b0ff57b049cda1bbcea2240eec20467018713c1efe1f7360c2681859b90ed71 verified and extracted only into new C task cache; actual executable C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/.cache/q1-node-22.23.3-20261016/node-v22.23.3-win-x64/node.exe proven by both node and pnpm exec node. Process PATH only. Python remains explicitly3.12.13 Windows/F1 isolated venv; no claim matching Q2 Linux3.12.15. Own frozen node_modules and accepted lock hashes unchanged, no browser reinstall.

Run02fa47e7ff66 state/tmp/hyperion-test-02fa47e7ff66.v6v8XW.env scratch C:/Users/owner/AppData/Local/Temp/hyperion-e2e-02fa47e7ff66-tr_pxg0z:26 checks9.04s/build passed;27 browser passed/2 failed4.8m, all29 ran. Actual E1 export/profile concurrency regression PASSED. Expiry test advanced clock during a real dismissal-triggered free update and failed freshness; reset500 before blocked-sparse body also failed, exact exception omitted by old tail-only diagnostics. No failure hidden or waived.

Coordinator approved expiry synchronization: await actual initial and post-dismissal fresh run/idle controls before the synthetic day jump, then prove original candidate removal/restoration and quota0. Original overlapping boundary separately retained. Added secret-safe request.error summary (fixed route/type/driver class/WinError only, no arbitrary exception/header/body) and pure sanitation proof; no speculative reset fix/retry or guard weakening.

Focused run388742e30926 state/tmp/hyperion-test-388742e30926.jglHov.env scratch C:/Users/owner/AppData/Local/Temp/hyperion-e2e-388742e30926-fu3nj5jp:27 checks11.08s/build passed;3 browser PASS/1 FAIL1.0m. Corrected expiry PASS, late A/B PASS and next blocked-sparse setup/body PASS; prior reset500 still UNCLASSIFIED, not claimed fixed. Required post-settle overlap diagnostic FAIL: hold real free response, cross test day, real AccountShell checking, deliver original201 unchanged, wait finished, then explicit focus. CurrentGET200 remains fresh=false (profile_changed/as_of_day_changed/dismissal_changed)>10s with Retry visible; quota0/forced0, one observed POST201. Manual probes contribute repeatedGETs; no automatic stale-source loop is claimed. This is coordinator-accepted BLOCKING E2 UI behavior, not a fixture waiver. No production edit by Q1.

Promoted exact diagnostic frontend/tests/e2e/midnight-overlap-diagnostic.spec.ts SHA25671805df43dca434e8c34fb260fc00cbbf00a4dc7ad0350a76ff4b0238e625972 as additional permanent regression. Actual discovery30 tests/6 files; all original29 cases retained, approved expiry wait only. Self-contained sanitized authoring reproduction, source lines and full test copied to C execution/e2-current-run-recovery-reproduction.md. Source seam read()126/stale condition153, unresolved190-200, cancel236-240 in decision-report-client.tsx. Preserve paid uncertainty/exact original IDs/A10/history/selection; dedicated E2 producer owns fix. No further full matrix run before accepted fix/common source.

Latest static checks: backend Ruff/261-file format/mypy135source files PASS; Node22.23.3 frontend production lint, explicit30-case harness lint/strict types/touched format PASS. Final pure tooling/metadata6 passed2.27s; touched Python lint/format PASS. No broad backend suite or frontend-unit aggregate repeated. Inherited next-lint deprecation retained. Parent will resume same Q1 task on accepted UI fix for focused regression and final common-head matrix/aggregate. All new exact app/D0/state/scratch cleanup is recorded in final C verification addendum. No complete Q1/M1/M2 claim.
