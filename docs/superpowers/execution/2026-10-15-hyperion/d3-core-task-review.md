# D3 CORE independent task review — 15 October 2026

**Current verdict: PASS for D3 CORE at `758125c79cfbcdfb8c4ff86f94edaaa431d719d0`.** The one Important timing finding below is closed by the scoped correction review. No outstanding Critical, Important, or Minor findings in this reviewed prefix. This does not accept full D3, M1, M2, HTTP activation, or the private release. The original review and its reasoning are retained below as history; closure evidence follows them.

## Reviewed identity and scope

- Selected checkout: `X:\Projects\Hyperion-worktrees\saved-runs`, branch `codex/hyperion-saved-runs`.
- Base: `77adc0e8a9112c4e8f424704ec1023bc464f7f9b`.
- Implementation: `0795633391a5b9a84c01173b21786025a36cb91a`.
- Report HEAD: `dbf53eef95ab5ca991c7c81a55b0ccd40825de43`.
- Independently checked HEAD, branch, clean status, changed-file scope, and `git diff --check base..HEAD` (passed). Read-only access to the selected source/index/HEAD; no product changes, migrations, provider calls, additional SQL target, or subagents.
- Read the full D3 brief, current coordinator seam decisions, central data-feedback contracts preceding and including saved runs, A1–A9, A10 account-context contract/review, implementation report, changed core files/tests, and relevant existing frozen contracts/model constraints. Existing producer/schema implementation was consulted as a dependency, not reopened for review.

## Finding

### Closed Important — Refresh time after the prepare lock before ordinary cache reuse

**Location:** `backend/src/hyperion/recommendation_runs/service.py:201–210`; related request lifetime at `454–468` and completed-claim shortcut at `219–223`.

`_prepare` awaits the User lock, then passes the original `internal` request to the loader and derives its cache key from that request's original `as_of`. Both `internal` and `now` were sampled before awaiting the lock. A cache hit returns `_success` directly and never reaches `_finalize`, whose post-lock clock refresh correctly protects newly generated runs.

Concrete sequence: an ordinary run exists for day D; a new ordinary request starts immediately before UTC midnight and waits on User; the lock becomes available on D+1. The loader/key still receive day D, `find_cached` returns the old run, and the new request alias/current pointer are committed to it. A live envelope evaluated at D+1 correctly reports `as_of_day_changed`, so the successful free refresh has failed to obtain a matching current run. The same issue occurs when a time-dependent dismissal digest expires during the wait. During claim polling, `internal` also stays unchanged across the whole loop, so an ordinary waiter can take an old-day/old-digest cache hit after the transition without entering finalization. This is distinct from intentional same-request-ID historical replay, which must remain immutable.

**Effect:** a newly requested ordinary run can be selected using already-expired eligibility/time inputs and returned immediately stale, moving current to that result and requiring another new request to refresh it. The existing midnight regression only exercises the later finalization lock and does not cover this early return.

**Fix:** pass a clock into `_prepare`, sample it after acquiring User, and build the request used for input capture/cache/claim lookup from that fresh instant. Ensure the exact request used to acquire a claim is also returned/used by generation and finalization, keeping key/seed/as_of aligned. Refresh the request on every polling pass. Keep same-ID replay behavior unchanged. Add a focused independent-session regression with an existing cached run and a *new* ordinary ID blocked across midnight, plus a dismissal-expiry case or equivalent controlled clock assertion; require the new result to match current inputs, stay free, and not merely return the old cached run. No new schema/service is needed.

This finding is established from the awaited-lock and unconditional early-return control flow; it is not represented as a fresh SQL reproduction.

## Positive review conclusions within CORE

- Claims are durable before the generator starts, scoped by account generation and normalized input identity, with forced IDs separated. User locking serializes acquisition; token/expiry predicates fence renewal, takeover, finalization and failure cleanup. Cancellation cancels the generator and releases only its token; expiry remains recovery if cleanup cannot reach SQL. Generation does not retain the User lock.
- Finalization locks the captured account incarnation, refreshes time after that lock, rechecks claim/input identity, permits one correction retry, and counts successful forced rows under the same lock before persistence. Missing/recreated accounts cannot attach old work to a new generation. The old account never gets recreated by the run service.
- Payload hashing includes explicit scope/context/mode/force defaults and omits request ID. Replays preserve run/impression identity; changed payload conflicts; new ordinary aliases reuse without charge; distinct forced IDs bypass ordinary reuse. The core preserves the supplied exact seed and leaves actual R seed derivation as a follow-on gate.
- Run, candidate-reference, impression and request writes share the final transaction. Failure/empty output/rollback/cancellation do not deliberately create a successful charge. Current changes only through successful POST alias metadata, including replay/cache; getters do not touch it. Live quota and freshness are outside immutable saved content; unchanged source age remains a warning rather than an input mismatch.
- Reads and impression lookup filter both owner and incarnation. Scope is in identity keys, and persistence rejects presented ownership incompatible with library/discovery. Explicit either supports unknown ownership. Actual ownership/policy eligibility remains R's responsibility.
- TypeAdapter round trips and finite canonical JSON cover frozen generated values without applying `asdict` to immutable proxy payloads. Existing producer bounds and repository checks cover 300 candidates, 24 unique items, 10 vector-free anchor summaries, 4 MiB total encoded private representations, and notes/reason lengths. Shown facts and display-reference identity are checked on hydration. Shared public vectors remain hash references with relational retention protection, as A7 requires.
- The approved public-feature commit happens only after generated output and prepared private content validate. ORM flushing rejects private/new non-feature rows and dirty/deleted rows; SQLAlchemy select statements remain available, and catalog-feature Insert statements are permitted. The before-commit guard rejects an early generator commit. Repository functions do not commit. Private prepared rows remain detached until the final fenced transaction. Generator failure rolls back; unreferenced public blobs after a later private failure are permitted shared cache data, not private account resurrection.
- The transaction guard is an internal trusted-callable invariant, not an arbitrary-Python/SQL security sandbox. It rejects unclassified raw text SQL as currently documented. Actual R2b SQL/ensure integration must be exercised when adopted; no claim is made that an unimplemented generator was tested here. The expected SQLAlchemy SELECT and immutable INSERT paths are compatible by inspection and the supplied insert/FK regression.
- Public schemas are re-exported from the sole producer. Legacy Redis quota functions remain available and existing HTTP/main/fixture files are untouched. No premature double-charge path or synthetic production scorer was introduced.

## Verification evidence and explicit boundaries

Reused the supplied final evidence as instructed: **57 real-SQL checks passed with no skips**, mypy **109 source files**, scoped Ruff/format passes, and the final two-commit Gitleaks scan of **88.17 KB with zero findings**. The implementation report records the task-owned disposable D0 target and explicit selected-source `PYTHONPATH`; dispatch confirms that target was removed. These are implementer/coordinator evidence, not checks rerun by this reviewer. The source review does not invalidate those results; the finding is a missing cache-hit timing case. No broad backend rerun or redundant infrastructure provisioning was performed.

Declined to judge the following as complete, for the approved split and dependency reasons:

1. Real D1b input/profile/version loading, stage-success timestamps, confirmed timezone, and genuine-use `record_app_activity`: injected loader seam only in CORE; adoption is deferred.
2. Real R2b/R3/R4 retrieval, generator, policy eligibility, scorer/evidence quality, deterministic alternate sampling, and captured-candidate ranking/diversity replay: no actual generator activation in this head. Test fixtures establish persistence/order/seed retention only.
3. Real D4 dismissal storage/expiry wiring and event/feedback semantics: the core accepts the trusted digest and protects impressions; the producer integration is deferred.
4. New routes, strict A10 assertion/CSRF dependencies, exact HTTP status/envelope/error/header behavior, route ordering, main registration, legacy compatibility migration and global elimination of Redis precharge/double charging: deliberately absent from CORE.
5. Producer fixture updates, U consumers, browser behavior and full D3 integration suite: later serialized integration gate.
6. Existing accepted migrations/producer contracts, retention/export/erasure-journal lifecycle, performance budgets, ranking efficacy and private/public release readiness: outside this prefix. Current source fences and retained-reference use were reviewed, but those broader properties are not established by these tests.

The scoped closure below completes the requested re-review of this timing correction. The deferred integration work remains open; do not mark D3/M1/M2 complete.

## Scoped correction closure — 15 October 2026

**PASS.** Reviewed only `dbf53eef95ab5ca991c7c81a55b0ccd40825de43..758125c79cfbcdfb8c4ff86f94edaaa431d719d0`, comprising code correction `9024d594b37e5cee3539e050b56242ad546dc9a7` and its report commit. The selected checkout remains `X:\Projects\Hyperion-worktrees\saved-runs`; independently confirmed clean status and exact closure HEAD. `git diff --check` for this correction range passed. Only service.py, test_runs.py and d3-core-report.md changed.

The correction directly addresses the original control-flow defect:

- `_prepare` receives the clock and samples it immediately after the User lock resolves. It constructs the request for input capture, ordinary cache lookup and durable claim lookup from that refreshed instant on every call, including every polling pass.
- `_prepare` returns that exact `RunRequest` alongside its captured inputs and acquired claim. The caller passes it into generation and finalization, preserving agreement among the claim key, generator input and persisted `as_of`. The existing finalization clock/input fence remains intact.
- Same-ID replay stays ahead of fresh capture and returns the original immutable run. Post-lock time updates only successful request metadata. The fix does not regenerate or mutate historical replay content.
- Four new real-SQL regression cases cover a NEW ordinary ID waiting for the prepare lock across midnight/dismissal expiry and a claim waiter crossing each boundary. They verify exact post-boundary capture and generated/persisted time, a matching live envelope, zero quota use, shared-result recovery by the original worker, and unchanged same-ID historical replay. The controlled clock and separate locking session target the reported race without depending on a midnight wall-clock test.

Read the updated report and reused supplied final verification, without repeating SQL or broad suites: all four cases observed RED before the fix then GREEN; **61 bounded SQL tests passed with no skips**, mypy **109 files clean**, scoped Ruff/format and whitespace checks passed. Dispatch supplies the final two-commit Gitleaks result: **11.21 KB, zero findings**. The report records the new isolated D0 target `hyperion-test-9f6d02f9024b`, explicit selected-source import/PYTHONPATH proof and guarded cleanup; dispatch confirms its removal. These remain implementer/coordinator runtime results, distinct from this reviewer's independent source/diff checks.

No new concrete uncovered risk in this delta justified a further test target or suite. No product edits, helpers, provider/network work or SQL provisioning were performed during closure. All positive conclusions and all six declined-to-judge boundaries above remain unchanged. CORE acceptance clears this persistence prefix only; real D1b input/activity integration, R2b/R3/R4 generator adoption, D4 dismissal wiring, A10/CSRF HTTP and legacy adapters, producer fixture updates and full D3 integration remain required follow-on gates.
