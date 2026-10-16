# E1 task review — spec and quality

Spec compliance: **PASS for the narrow E1 change.** Task quality: **Approved.** No actionable P0–P3 findings.

Reviewed base `e8f37a66f7743911aa999aaf9a568647fd42ec09` to report-inclusive head `47453e70aa4b18a0d61133140cc8b221ea914da2`; implementation commit `216b56f26d04604f10511a4b6c426745bfd258e6`. Scope: three Python paths and the report. Review package SHA256 independently matches `93c412014cf9a9860473c03d99576fbba7ca5a5f4823e4ef13ef01be584560ee`. Commit identity and clean state use the frozen package and handoff attestation; no Git commands were rerun.

## Spec and quality checks

- `backend/src/hyperion/privacy/service.py:305`: one total deadline surrounds all attempts and the eventual stream. Each attempt constructs a fresh session and REPEATABLE READ transaction; admission is reacquired, the account-lock wait is bounded at two seconds, and only the account-lock call's exact SQLSTATE `40001`/`55P03` can trigger another attempt (`:309`, `:319`, `:325`, `:331`). Three unsuccessful attempts produce retryable 503. Other SQL failures escape.
- `backend/src/hyperion/privacy/service.py:345`: the original expected generation is retained and compared after successful acquisition, followed by the durable journal check. The successful transaction resets lock timeout before streaming. `:349` marks the boundary before yielding; the retry handler cannot catch subsequent stream errors, and `:354` rolls back on retry, failure, cancellation, or normal exit. Session context exit also closes each attempt.
- `backend/src/hyperion/privacy/service.py:356`: only expiry of this acquisition deadline becomes pre-stream 503; unrelated TimeoutError and streaming deadline expiry propagate. No whole-export buffering, isolation relaxation, activity-writer change, or stream splicing appears in the diff.
- `backend/tests/data/test_privacy_concurrency.py:17`: barriers observe actual PostgreSQL queries and results. Tests exercise real activity commits, fresh and stable snapshots (`:40`, `:78`), exhausted contention (`:108`, `:222`), actual erase/relogin and revocation (`:148`, `:195`), reacquisition cancellation and deadline cleanup (`:269`, `:311`), post-byte real 40001 without replay (`:354`), and unrelated real SQLSTATE 22012 without retry (`:401`). Independent advisory/User lock probes support cleanup assertions (`:254`).
- `backend/tests/data/test_privacy_export_large.py:133`: the modified timeout test captures and expires the actual production timeout after the first byte, then awaits cancellation. It retains the TimeoutError assertion and subsequent export-admission check (`:148`, `:173`). This removes accidental acquisition expiry without weakening the streaming-deadline behavior under test.

## Named focused checks outside the diff

- Risk: acquisition failures might occur after HTTP headers or the route might rebind owner identity. Checked `backend/src/hyperion/routes/me.py:34`: `OwnerExportResponse` retains the captured user; `:49` enters export acquisition with that user's original generation before invoking StreamingResponse at `:55`. Acquisition HTTPExceptions therefore remain before response start.
- The large-export test hunk ends mid-function. Read only its containing test (`backend/tests/data/test_privacy_export_large.py:123`) to confirm the expected exception and subsequent admission assertions described above. Recovered truncated review-package output before completing review.

## Evidence limits and remaining gates

- The report records 38 passes and one acquisition-timing failure, followed by 13 passes after the targeted test correction; this supports coverage of all 39 selected cases across runs, not a fresh single-run 39-pass claim. No additional test was warranted by an unresolved code-level doubt, and none was run.
- The diff leaves the 27-section stream, checked trace expansion, SQL JSON preflight, 4MiB run bound, and 16KiB chunks unchanged. Broader D5/A10 guarantees, measured memory values, strict D0 cleanup, static checks, and Gitleaks executions rely on the supplied producer evidence; this review did not independently reproduce them. The C report's explicitly labeled post-commit attestation is additional mirror content, not a claim of byte identity with the committed report.
- Explicitly declined broader source audit, suite/model/security reruns, live/private/provider data, and source/index/HEAD mutations. Q1's retained actual-browser regression and the full 29-case matrix at the accepted common head remain pending; whole-branch review and M2/private-release acceptance remain separate gates.

Assessment: the acquisition-only retry boundary is small and correctly preserves original-account validation, transaction cleanup, snapshot isolation, and streaming behavior. No task-level fix is required before integration.
