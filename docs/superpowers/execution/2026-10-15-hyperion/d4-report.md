# D4 event and observation ledger report — 16 October 2026

## Selected checkout and commits

- Authorized base: `8231c99d0201b76719fad34dd50d22b532c6d5c1`.
- Checkout: `X:/Projects/Hyperion-worktrees/recommendation-events`.
- Branch: `codex/hyperion-recommendation-events`.
- Implementation/code head: `40875a32f845190936d58c98e1343f914276d6f7` (`feat: record distinct recommendation intentions and outcomes`).
- This report is a subsequent documentation-only commit; the handoff message gives its exact final HEAD and final-head scan result.
- The integration checkout had advanced cleanly to `91e2f8559b173dbc3a90b288aafa051926cd208d` during preflight. Coordinator explicitly reaffirmed the selected exact base; no moving-head adoption occurred. The target worktree/branch was newly created and never reset.

Read the C staging D4 brief/preparation, latest coordinator receipt/high-water rulings, A1–A9 amendments, A10 account context contract, central data-feedback run/event interfaces, and actual selected-checkout CLAUDE.md. Historical live-data/ranking advice does not expand this dispatch. No helper agents, private corpus, provider requests, production SQL, migrations, public pushes, original environment edits, or original main/untracked-file changes.

## Delivered behavior and contracts

New `recommendation_events/{__init__,schemas,service,read_model}.py` and strict `routes/recommendation_events.py`, narrowly registered in main. Canonical `EventCreate`, `EventReceipt`, and `ObservationOut` are re-exported, not duplicated. The sole producer `private_api_contract.py` adds `EventOut`, `LinkedObservationOut`, `LegacyFeedbackOut`, and `RunOutcomeSummary`; its generated sanitized fixture adds `event_summary` and marks events implemented. Receipt wire fields remain exactly event_id, recorded_at, expires_at.

- `record_event(session, steam_id, run_id, event_request, now, *, expected_auth_generation) -> EventResult`: frozen internal result with `receipt` and `created`. Account lock/generation check precedes owned-impression lookup and all writes. Canonical run/impression/kind/note/reason/scope payload hash plus conditional unique SQL insert provides new201, exact replay200, changed409. Same UUID for distinct users is permitted. Unknown/foreign run/impression is404; forged source/facts/rank/identity and observed/unknown kinds are422.
- `list_run_events(session, steam_id, run_id, *, expected_auth_generation) -> list[EventOut]` and `summarize_outcomes(...) -> RunOutcomeSummary` validate owned run and preserve typed chronological events. GET/POST `/recommend/runs/{run_id}/events` use strict A10 context and POST CSRF. Missing session401, missing/malformed context400, mismatch409 before domain/CSRF, bad CSRF403.
- New user reports increment feedback_revision once; until_tomorrow dismissal increments state_revision once. Visibility/Why/store and this_run dismissal do not change ranking revisions. This-run is returned as a view filter. New actions and successful HTTP readback use reviewed `record_app_activity` transactionally; replay, internal reads, background observation linking, and failures do not manufacture activity.
- Confirmed IANA timezone computes next local calendar midnight then UTC. Null/unavailable timezone falls back UTC. Exact expiry is inactive. No worker or revision tick is required for the digest to change.
- `get_active_dismissals(session, steam_id, now, *, expected_auth_generation) -> ActiveDismissals(app_ids: frozenset[int], digest: str)`. Digest is SHA256 of compact UTF-8 JSON sorted triples `(app_id, UTC expiry.isoformat(), event UUID string)`, with `sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=False`; empty digest is SHA256 of `[]`. D3 final input loader consumes this existing helper after integration; no competing loader was added.
- Summary separates issued_count, unique client-visible impression count, interactions, intentions, explicit reports, imported observations and owner/app legacy context. No single conversion/success metric. Imported evidence never becomes proof of playing a session, purchasing, enjoying or recommendation causality.
- Legacy feedback remains original owner/app history with every original non-identity value, `provenance=legacy_client_report`, `verified=false`, and no invented run/impression attribution. Legacy route change is documentation only; stored run reasons/content are unchanged.

## Observation producer and high-water boundary

`record_sync_observations(session, steam_id, job_id, *, expected_auth_generation) -> int` consumes existing flushed `ActivityObservation` rows from the sole reconcile_library producer. It writes only links, selecting the latest strictly earlier matching owner/generation/app run impression within30days, deterministic UUID tie order, with `temporal_association`. Existing linked observation/job processing is a no-op. Unlinked observations remain independent evidence.

The worker calls this after reconcile/write_ingestion and before successful library checkpoint in the same transaction. Actual `clock()` is sampled inside the successful transaction for observed_at. A hook failure rolls back observations, links, imports, ingestion revision and stage success. Stable `job.snapshot_at` remains the nominal weekly snapshot/retry provenance.

Reconcile's first complete new-ledger import is baseline even if legacy OwnedGame exists. Positive playtime observations require a prior complete baseline and current counter greater than H, where H is max(prior OwnedGame, retained PlaytimeSnapshot, prior same-generation playtime_increased.after_value excluding current job). before_value is H. Latest provider decreases remain truthful in OwnedGame. First-ledger/new-app values receive actual-capture anchors in existing PlaytimeSnapshot; retained unanchored prior counters are captured before overwrite using their recorded updated_at provenance, never called a play-session timestamp. No second store/schema/observation writer.

Snapshot retention keeps ordinary365-day rows plus one maximal retained counter anchor per app (latest timestamp/id tie break). A genuine provider reset can therefore leave activity unknown until the old maximum is exceeded; that conservative limitation is intentional. D5 must export/erase these existing-table anchors and document the single-anchor retention exception.

The coordinator authorized a narrow compatibility update to two crash/reclaim assertions: when first import occurs later than enqueue, its nominal job sample and actual capture anchor can be two numeric samples with different timestamps. The subprocess test now requires exactly242 `(app_id,time,value)` tuples for121 apps and the two controlled times; the one-app test requires exactly the two expected tuples. Weekly decision is computed before anchor writes so anchors cannot suppress the required nominal job sample. No broad assertion weakening.

## Verification evidence

Only new D0 target `hyperion-test-3b879e42c17e` / `hyperion_test_3b879e42c17e` was provisioned. Private env file `/tmp/hyperion-test-3b879e42c17e.2JIfMG.env` was sourced without printing it. Fixture guard checked loopback/generated identity, Compose labels, resident database sentinel and explicit head migrations. No fallback/skips. Guarded teardown succeeded and removed only this exact project's two containers/network and env file.

Locked dependency interpreter: `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`. Selected cwd and module-location proof printed `X:/Projects/Hyperion-worktrees/recommendation-events/backend` and that checkout's `src/hyperion/__init__.py`. Explicit process PYTHONPATH was:

```text
X:/Projects/Hyperion-worktrees/recommendation-events/backend/src;X:/Projects/Hyperion-worktrees/durable-sync/.cache/d1b-runtime
```

The task-local pinned timezone package reported `2026.5`; original shared environment was read-only. Tests used real SQL persistence, independent concurrent sessions and D3-created persisted run/impression fixtures, not MagicMock rows or another test-module import. Provider fixtures are local synthetic adapters only.

RED evidence: initial14 failures reproduced missing D4 event services, both false100→90→100 variants, and a false legacy-first-ledger positive delta. The separate HTTP/link RED run produced missing-route/service failures with the same real high-water/baseline assertion failures. Initial GREEN:25passed. Expanded worker run:47passed with one invalid test payload (corrected to remain a valid non-dismissal payload) and the obsolete nominal-only subprocess timestamp assertion. Next run:130passed plus the analogous old one-app count assertion; both old assertions now prove the two distinct timestamp invariants exactly.

Final focused command (from selected backend with the exact guarded env and PYTHONPATH above):

```text
python -m pytest tests/data/test_events.py tests/data/test_event_routes.py tests/data/test_observation_links.py tests/data/test_sync_worker.py tests/data/test_runs.py tests/data/test_private_api_fixture.py tests/data/test_producer_contracts.py tests/data/test_catalog_membership.py tests/data/test_sync_observation_dates.py tests/data/test_sync_review_regressions.py tests/decision/test_routes.py -q --tb=short
```

Result: **142passed,0failed,0skipped in136.22seconds**. Coverage includes independent-session event replay concurrency, canonical conflicts, per-user UUID, ownership/incarnation, rollback, reports-only revisions, DST, natural expiry, immutable run/legacy readback, strict routes, unique visibility denominator, high-water recovery/reset/new-app/legacy sequences, prior-observation H, same-job duplicate, strict temporal ordering/window, owner isolation, worker hook rollback/retry/delayed clock, >365-day retention, exact subprocess retry samples, D3 persistence/freshness and existing producer/legacy routes.

Final static commands: `python -m ruff check` passed; `python -m ruff format --check` passed (237files); `python -m mypy` passed (126source files); `git diff --check` passed. One scoped self-review covered service ownership/replay/revisions, source mapping, strict routes, unchanged receipt, readback provenance, worker transaction, counter anchors and retention.

Gitleaks8.30.1 executable at `C:/Users/owner/AppData/Local/Temp/hyperion-q3-gitleaks-20261015/tool/gitleaks.exe` was rehashed before use: `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`. Explicit staged `protect --staged --redact=100` passed with zero findings. The repository precommit hook warned that gitleaks was not on PATH; the explicit verified staged scan had actually run and was not skipped. Committed `detect --log-opts=40875a32f845190936d58c98e1343f914276d6f7 --redact=100` scanned137commits/3.60MB, exit0, zero findings. Protected local JSON outputs are `d4-staged.json` and `d4-code-head.json` in that temporary scanner directory. Final report commit receives another staged and committed-head scan; no private untracked corpus scan.

## Remaining integration gates

D4 semantic SQL and strict new event routes are complete for review. D3 HTTP/real-ranker input-loader integration remains pending: new-free-run exclusion/regeneration through that real loader is not claimed here. No full D3/M1/M2, browser/UI outcome flow, causal efficacy, enjoyment superiority or private release completion claim. A3 study protocol/worksheet and UI action wording remain with R6c/U4. D5 anchor export/erasure/retention documentation remains its assigned follow-on.
