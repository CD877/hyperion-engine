# D4 combined specification and quality review — 16 October 2026

**Current result: PASS — both P2 findings closed by the scoped correction review below.** The initial review and its evidence remain preserved as historical context. This is a read-only product review, not an implementation or full private-release acceptance.

## Scoped closure — final47199825

Reviewed only `8a4898b39de033b824bd60644af7467a1db95801..47199825dc5189d818d6d3f68e2f1381ea967270` against the two findings. Selected checkout remains `X:/Projects/Hyperion-worktrees/recommendation-events`, branch `codex/hyperion-recommendation-events`. Correction code is `61369d11ecd0ee8b2fee9c559a6b30d040170f5b`; final `47199825dc5189d818d6d3f68e2f1381ea967270` adds only the report. Independent identity/status checks at start and end confirm that exact clean HEAD. The delta has only ingestion/store.py, sync/worker.py, test_observation_links.py and d4-report.md. No product edits, helpers, provider calls, provisioning or suite reruns were performed by this reviewer.

**Finding1 closed:** `reconcile_library` now keeps `snapshot_max` separate from merged emission `highwater`, and anchors the prior counter against the durable snapshot maximum. An expiring observation still raises the emission threshold but no longer suppresses the durable anchor. The focused real-SQL regression imports100→110→90 without a weekly110 sample, removes the expired unlinked observation, exercises actual worker retention at day400, and requires only110→120 for later105/110/120 inputs. It also requires the sole >365-day anchor to retain110 at the recorded day1 timestamp. This directly covers the reported durability failure without changing raw provider values or observation retention.

**Finding2 closed:** the worker computes due coverage per current app before reconciliation. A different app's partial anchor no longer moves that app's sampling clock. Due rows retain nominal job.snapshot_at. Optional `write_ingestion.snapshot_app_ids` filters only snapshot insertion; None preserves all-app behavior, an empty set safely inserts no snapshots, and raw OwnedGame upserts remain unfiltered. The seven-job real-worker regression requires the original app's exact day0/7/14/21 samples despite actual new-app capture anchors at days6/13/20, checks day6 does not prematurely sample the original app, and requires all seven jobs to succeed. A separate SQL regression covers filtered/empty/default snapshot sets and raw upserts. The existing exact2/242 crash/reclaim sample assertions remain unchanged.

**Verification distinction:** closure is an independent source/diff/test-inspection conclusion supported by the author's focused runtime evidence. The updated source report supplies behavioral assertion-failing RED for both sequences, paired GREEN2passed, and **61passed,0failed,0skipped in111.81seconds** for:

```text
python -m pytest tests/data/test_events.py tests/data/test_event_routes.py tests/data/test_observation_links.py tests/data/test_sync_worker.py tests/data/test_catalog_membership.py tests/ingestion/test_integration.py::test_happy_path_db_rows tests/ingestion/test_integration.py::test_idempotent_rerun tests/ingestion/test_integration.py::test_same_snapshot_at_is_noop -q --tb=short
```

The author reports Ruff clean, format237files clean, mypy126source files clean, plus guarded teardown of only correction D0 project `hyperion-test-7a4e1c79fa5e` / database `hyperion_test_7a4e1c79fa5e` and private env `/tmp/hyperion-test-7a4e1c79fa5e.aKypyb.env`. These runtime and cleanup results were reused, not rerun or independently reprovisioned. Reviewer independently ran `git diff --check 8a4898b39de033b824bd60644af7467a1db95801..HEAD` successfully, read `d4-review-staged.json` and `d4-review-final-head.json` (both `[]`) in the recorded scanner directory, and confirmed the scanner SHA256 still matches `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`.

**No remaining scoped findings.** D3 real-loader/HTTP/free-regeneration acceptance and D5 journal/writer guards, export, erasure and documented anchor-retention exception remain their existing ownership boundaries. This closure does not claim those follow-ons, browser acceptance, full M1/M2 or complete private release.

## Initial review — superseded result: two P2 findings

## Exact reviewed state

- Selected checkout: `X:/Projects/Hyperion-worktrees/recommendation-events`.
- Branch: `codex/hyperion-recommendation-events`.
- Base: `8231c99d0201b76719fad34dd50d22b532c6d5c1`.
- Implementation: `40875a32f845190936d58c98e1343f914276d6f7`.
- Final HEAD: `8a4898b39de033b824bd60644af7467a1db95801`; the final commit adds only `d4-report.md`.
- Independent beginning/end checks found the requested branch and HEAD with no tracked or untracked changes. `git diff --check 8231c99d0201b76719fad34dd50d22b532c6d5c1..HEAD` passed. The base-to-head diff contains the expected 17 owned paths, no migrations or unrelated product changes.

Read the C execution D4 brief/preparation, latest coordinator seam decisions, A1–A9 amendments, A10 contract, central data-feedback contracts and D4/D5 boundaries, selected-checkout CLAUDE.md, implementation report, changed source/tests/fixture and relevant inherited ownership/schema/auth helpers. Historical live-data advice does not enlarge this dispatch. No helpers, provider calls, private corpus access, product edits, test infrastructure provisioning or redundant broad suite runs.

## Findings

### P2 — Anchor against durable snapshot maxima, not expiring observation maxima

**Location:** `backend/src/hyperion/ingestion/store.py:239` (merged maximum is formed at lines221–233; anchor write is lines239–250).

The `highwater` dictionary first contains retained snapshot maxima and then incorporates `ActivityObservation.after_value`. The anchor condition compares the prior OwnedGame counter with this merged maximum. Therefore an observation can suppress the only durable snapshot write for a larger counter, even though observations have the approved 90-day retention.

Concrete sequence for an existing app: baseline100 creates a snapshot; an import before the next weekly sample reports110, producing an observation but no weekly snapshot; another import reports90. At that last import, prior OwnedGame is110 and merged H is110 from the observation, so `110 > 110` is false and no110 anchor is written. Later weekly samples may all remain90. Once the unlinked110 observation reaches its approved retention limit, only snapshot100 and OwnedGame90 remain. A provider recovery to105 is then emitted as100→105, although the already observed maximum was110. This recreates false activity and possible temporal recommendation association. Existing >365-day coverage only proves preservation of a maximum that was already a snapshot; it does not cover an unsampled higher observation.

**Required fix:** distinguish the durable snapshot maximum from the merged emission H. Ensure an unsampled larger prior counter is durably anchored before overwrite, using its existing recorded provenance, or persist the higher observation's genuine observed timestamp/value into the existing snapshot store. Do not solve this by extending observation retention or changing current provider values. Add the100→110→90 sequence with no intervening weekly110 sample, prune the expired unlinked observation as D5 will, then prove105/110 emit nothing and120 emits110→120. Preserve the retained maximum beyond365days. This is a D4 anchor-creation gap under the already approved D5 retention contract, not a demand to implement D5 now.

**Evidence class:** direct source/control-flow conclusion; no new SQL regression was run during review.

### P2 — Partial capture anchors must not reset the whole-library weekly sample clock

**Location:** `backend/src/hyperion/sync/worker.py:251–258`, interacting with new partial anchors in `backend/src/hyperion/ingestion/store.py:254–264`.

Weekly due calculation still uses the newest PlaytimeSnapshot timestamp across every app. D4 now also writes individual new-app/legacy anchors to that table. Moving the calculation before reconciliation prevents only the current job's anchors from suppressing its sample; a partial anchor from an earlier job is still treated as a whole-library sample.

Concrete sequence: the ordinary full-library sample is day0. A day6 import introduces one new app, creating its actual-capture anchor while the existing apps receive no weekly sample. At day7, `last_snapshot` is day6 and `write_snapshot` is false, so none of the original apps gets its due day7 sample. Further new-app imports less than seven days apart can postpone whole-library samples indefinitely. This changes the pre-existing weekly history contract and can leave missing ordinary samples despite repeated successful imports.

**Required fix:** derive ordinary sampling due status from existing provenance that identifies an ordinary full-library sample, or calculate due coverage per app so one app's partial anchor cannot postpone other apps. Preserve both actual anchor timestamps and stable job.snapshot_at provenance; no new schema is required by this finding. Add a multi-job regression with a day0 full sample, day6 new-app anchor and day7 import, asserting the older apps receive the nominal day7 samples. Include repeated new-app anchors to rule out indefinite suppression.

**Evidence class:** direct source/control-flow conclusion; no new SQL regression was run during review.

## Source review conclusions outside those findings

- Account locking/generation validation precedes owned-impression lookup and all writes. Existing lookup and composite constraints bind owner, generation, run, impression and app. Strict read and mutation dependencies enforce A10 before CSRF/domain handling; main registers the new router.
- Canonical normalized request hashing includes run/impression/kind/note/reason/scope. Same-ID concurrent requests serialize under the account lock with a final unique conditional insert; equal replay returns the original receipt, changed valid payload returns409, and different owners can use the same UUID. `EventResult` is internal and frozen; public receipt fields remain exactly event_id/recorded_at/expires_at.
- Only new user reports change feedback_revision; until_tomorrow changes state_revision once. Replays, conflicts and rollback do not add revisions/activity. The existing activity helper handles real new actions and successful HTTP readback; internal reads and background linking add no heartbeat. No intention changes actual playtime or persistent game state.
- This-run dismissal persists only as a view filter. Active until-tomorrow dismissal uses confirmed IANA timezone, UTC fallback, next local midnight, strict expiry and a canonical active-tuple digest that changes naturally. London DST cases and null/unavailable timezone cases are present.
- Existing flushed producer observations are linked inside the same successful library transaction. No second observation writer exists. Actual import clock is separate from nominal job.snapshot_at, first complete ledger import is a baseline even with legacy OwnedGame, and latest raw provider decreases remain stored. Hook failure rolls back import/observation/link/version/checkpoint work. Immediate same-job retry and ordinary high-water recovery are covered.
- Temporal association chooses the latest strictly earlier same-owner/generation/app impression within30days with deterministic UUID ordering. It adds no causal, purchase, enjoyment or session claim. Issued count and unique reported-visible count remain separate; legacy owner/app context retains original values with explicit unverified provenance and no invented run attribution.
- The shared saved_run fixture uses the accepted D3 persistence service and actual SQL rows. Canonical transport types are reused; the sole producer and sanitized fixture receive the new summary shape. The two existing crash/reclaim tests were tightened to exact nominal-plus-captured tuples (2 and242 samples), not weakened to loose counts.

## Supplied verification and independent checks

The author report supplies the exact selected-backend command:

```text
python -m pytest tests/data/test_events.py tests/data/test_event_routes.py tests/data/test_observation_links.py tests/data/test_sync_worker.py tests/data/test_runs.py tests/data/test_private_api_fixture.py tests/data/test_producer_contracts.py tests/data/test_catalog_membership.py tests/data/test_sync_observation_dates.py tests/data/test_sync_review_regressions.py tests/decision/test_routes.py -q --tb=short
```

Reported result: **142passed,0failed,0skipped in136.22seconds** with real isolated SQL and HTTP/worker/producer fixtures. Reported static checks: Ruff clean, format237files clean, mypy126source files clean. These are supplied implementation evidence, not reruns by this reviewer, and do not cover the two sequences above.

The report identifies only generated D0 target `hyperion-test-3b879e42c17e` / database `hyperion_test_3b879e42c17e`, private environment `/tmp/hyperion-test-3b879e42c17e.2JIfMG.env`, guarded head migrations and teardown of that exact project's two containers/network/environment file. Cleanup success is supplied author evidence; this reviewer did not reprovision or inspect live services. Runtime interpreter was the existing locked `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`, with explicit selected checkout source and the task-local pinned tzdata2026.5 path.

The author reports explicit staged `protect --staged --redact=100` and code-head `detect --log-opts=40875a32f845190936d58c98e1343f914276d6f7 --redact=100`, zero findings despite the hook PATH warning. Independently read `d4-staged.json`, `d4-code-head.json`, and `d4-final-head.json` in `C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015`; all contain `[]`. Independently rehashed tool/gitleaks.exe: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`, matching the report. Scanner commands and test runs were not repeated. Final HEAD and clean status were independently rechecked after inspection.

## Follow-on scope remains unchanged

D3's real input loader/HTTP integration must consume the active-dismissal helper and prove free regeneration/exclusion after acceptance. R3/R4 ranking integration, U browser flows, R6c/U4 study records, and D5 journal guards/export/erasure/retention remain their assigned follow-ons. They were not additional reasons for the initial review result. The two D4 counter/sampling defects and their required focused regressions are now closed by the scoped correction review above.
