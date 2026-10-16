# Q1 lifecycle harness — independent combined spec and quality review

Reviewed 2026-10-16. **SCOPED PASS: no actionable findings. Ready to integrate this bounded tooling prefix.** This verdict does not accept full Q1, M1, M2 or the private release.

## Exact boundary and read evidence

- Selected checkout: `X:/Projects/Hyperion-worktrees/browser-lifecycle-harness`.
- Branch: `codex/hyperion-browser-lifecycle-harness`.
- Exact accepted base: `62f0205ce3f588a0115fd2c0215c0899c0adfae0`.
- Initial implementation: `bca18ea01a8187408c640d669ae26a126f5d6b2e`; hygiene follow-up: `8ef9efe6a1cbb590b06bc486c6a5991dca1c07e2`.
- Exact reviewed report-inclusive HEAD: `3a8d921881e23cd704732da02b176c5d0b94f565`. HEAD, branch and empty `git status --short` were independently confirmed before and after inspection/checks. Initial sandboxed Git status could not access the worktree metadata; the authorized escalated read-only check succeeded. No selected tracked files, index, HEAD or branch were changed.
- The exact base/head diff contains only `backend/alembic.ini`, `backend/tests/e2e_provider_app.py`, `backend/tests/e2e_runner.py`, `backend/tests/security/test_ratelimit.py`, `backend/tests/test_e2e_isolation.py` and the lifecycle report: 314 additions, six deletions. Read the entire implementation diff and surrounding factory/runner/fixture code.
- Read the full C lifecycle brief and lifecycle report, selected source report, accepted D5 lifecycle runbook/review, earlier Q1 auth-prefix report/review including its UI-entry correction, authoritative A10 contract and its focused source review, current coordinator seam decisions, and selected `CLAUDE.md`. Sentinel-only routing does not apply to Hyperion. Applied the requesting-code-review/code-reviewer template; no helpers were dispatched.
- Exact-base comparison confirms production `backend/src`, D0 scripts/guards/fixtures, shared test fixtures, schema/baseline source, frontend packages/lock, backend lock and all three existing browser auth bodies are unchanged. Source report SHA256: `b3ae5e09a078759b376e7272a54a2c5edcdb3c8b03b34d38de90389db070ad8c`.

## Strengths

- Journal initialization occurs after the unchanged strict D0 DSN/project/run/sentinel and connected SQL checks, actual head migration, Redis label/exclusive-loopback check and authenticated ping. The runner has launched no app children at that point. Its allowlisted environment discards inherited operator journal settings; generated journals and backup directory belong to the exact newly allocated run scratch root.
- Scratch qualification requires the exact system-temp child name and run/project/disposable marker, exact primary/copy layout, resolved containment, no symlink/junction paths and an empty backup directory. The real D5 CLI receives both explicit initialization assertions. A fresh real `Journal.check()` validates histories, flushability and Windows ACLs. The factory invokes the same validation before settings/app construction and retains connected SQL qualification before serving traffic. There is no missing-as-empty production path or admission bypass.
- The hygiene follow-up confines compatibility pytest retention to `<owned scratch>/checks` and prevents guard-only tests from invoking the shared autouse journal initializer. Exact API/frontend children stop and are waited for before unchanged guarded D0 teardown; validated scratch removal follows teardown. Failure statuses propagate rather than being skipped or advertised as success.
- The rate-limit correction exercises the actual dependency with explicit ASGI peer `192.0.2.23:123` and explicit absent-client fallback. Alembic's `path_separator = os` preserves the exact single `src` prepend, and the actual migration subprocess inherits warnings-as-errors. No dependency or production limiter change was used.
- The unchanged browser cases retain mandatory anonymous Connect Steam UI entry, explicit authenticated account switching, two pages sharing one cookie jar, actual callback/nonce/SQL/Redis/CSRF/account assertions, and original delayed A logout headers delivered after B login with `response.finished()` awaited. D5's real logout correction is exercised without changing headers or weakening assertions.
- The report retains the initial 8-pass/2-fail/1-required-setup-error evidence, earlier old-base regression and synthetic-storage limits. It distinguishes browser prefix evidence from final release acceptance.

## Issues

### Critical — must fix

None.

### Important — should fix

None.

### Minor — nice to have

None raised.

## Independent checks actually executed

1. Selected-source import checks for `hyperion`, runner, factory and privacy journal all resolved beneath the selected backend. The shared existing interpreter was used only as the dependency runtime: `X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`, with explicit selected `PYTHONPATH`, `-B` and `PYTHONDONTWRITEBYTECODE=1`. No install/sync/environment mutation was performed.
2. Narrow guard pytest invocation: `-q -p pytest_asyncio.plugin -p no:cacheprovider --basetemp <C-owned temporary directory>/checks -c backend/pyproject.toml backend/tests/test_e2e_isolation.py`, plugin autoload disabled. **11 passed in 0.28s.** An audit hook rejected `socket.connect` and `subprocess.Popen`; `Journal.initialize` was replaced with an assertion failure to prove these guard tests do not initialize journals. The C-owned basetemp and the test's context-managed uninitialized synthetic root were removed.
3. A fresh standalone process directly called the changed anonymous-IP test twice with separate real `fakeredis.aioredis.FakeRedis` instances and the production Redis getter patched only to those instances. Both actual FastAPI/ASGI dependency cases passed their 200/429 and exact bucket assertions: `ip:192.0.2.23`, then `ip:unknown`. The same audit denial prevented external connects/subprocesses. No journal initialization or SQL setup was required by this focused in-memory probe.
4. The same fresh process called the actual factory with a syntactically valid synthetic D0 identity and matching loopback Redis settings, replacing only Docker label-verification functions with call recorders. Missing scratch raised the expected refusal; an exact marker/layout with absent histories raised real `JournalUnavailable`. Application construction was replaced with an assertion failure and was never reached. Both SQL-label then Redis-label call sequences were observed. This proves refusal ordering, not actual Docker/SQL qualification. No database, Redis service, API or browser was launched; the synthetic root was removed by its context manager.
5. Exact-base/head `git diff --check` passed. Explicit protected-path comparison produced no diff. Final selected HEAD remained exact and status empty; no reviewer temporary basetemp remained.

The first combined reviewer command completed the 11 passing guard tests, then its subsequent direct rate-limit call encountered a reviewer-probe logging/capture artifact: structlog retained pytest's closed output stream. That command exited 1. The rate-limit and factory probes were therefore executed in the fresh standalone process described above, which exited 0. This was not a product/test failure, service failure, skipped check or a claim that the first entire command passed.

Author evidence inspected and reused, rather than rerun or claimed as independent: final run `ae6465b62cee` exited 0 with actual head migration under `error::DeprecationWarning`, journal qualification, **21 guard/compatibility tests passed in 14.53s**, frontend production build passed, and **all three unchanged auth browser cases passed in 3.6s**. The prior complete run also passed 21 plus three cases. Reports record exact app/D0/env/ports/scratch cleanup for both runs, original database health, task-local tzdata provenance, scoped static checks and hash-verified Gitleaks **three commits / 19,657 bytes / zero findings**. No new broad browser/build/service run was necessary for this review.

## Recommendations

Integrate the exact reviewed prefix through the coordinator's existing process, then retain the complete activated-head Q1 and release gates. The local synthetic journal pair is suitable for this isolated auth harness; it is not evidence of independent recovery storage.

## Declined to judge

- Full U2/D3/U4 decision, feedback, quota, export, erase and restore browser journeys — expressly deferred to final activated-head Q1; this change introduces no substitute endpoint.
- Actual Steam authentication, provider/worker ingestion, real credentials or private-account data — excluded from this synthetic local-provider prefix and not exercised.
- Physical backup restoration, independently recoverable latest-journal provenance, Linux/host ACL and crash/power-loss qualification — owned by Q2/D5 follow-on gates; two local paths cannot establish those properties.
- Broad backend/frontend/CI acceptance and complete tzdata/DST qualification — unchanged systems outside this five-file compatibility/tooling continuation; author scoped checks do not replace those gates.
- New process-tree/signal interruption and filesystem fault-injection matrices — not added by this prefix; inspected the existing exact-child stop/wait and guarded teardown sequence without claiming a fresh interruption test.
- Deliberate same-runtime-user filesystem replacement/hardlink surgery or concurrent tampering after qualification — outside the isolated runner's supported fresh-directory construction and existing D5 threat boundary; no adversarial same-user filesystem-security certification is inferred from the path checks.
- Re-reviewing unrelated unactivated D3 storage/profile/live-reader changes described by the seam ledger — no such production code is changed in this prefix.

## Assessment

**Ready to integrate this scoped prefix: Yes.** The implementation meets the bounded brief and preserves the accepted production/D0/browser boundaries. Independent targeted checks support the new refusal and compatibility behavior; author actual service/browser evidence covers the complete intended three-case recheck. No Critical, Important or Minor finding remains in this review, and no full-Q1 or release acceptance is implied.
