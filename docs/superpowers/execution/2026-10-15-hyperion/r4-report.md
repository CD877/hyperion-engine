# R4 report — typed evidence and truthful deterministic explanations

Ready for independent review; canonical implementation remains unactivated.
Full D3/R3 activation, M1/M2 and private release acceptance are not claimed.

- Checkout: `X:/Projects/Hyperion-worktrees/evidence-decisions`.
- Branch: `codex/hyperion-evidence-decisions`.
- Exact accepted base: `3df33a3fd11d6b458c4b2c95bf7d7971e8560fa3`.
- Exact implementation head: `31972cc072261c353cf8f91315b6d2b399cb1db9`.
- This report is a subsequent documentation commit; its exact final hash is
  supplied in the coordinator handoff because a commit cannot embed its own hash.
- Original `X:/Projects/Hyperion` HEAD remains
  `94e5559f1c0a45e275d0f92435c24511aa4da71a`. No original checkout file, environment,
  user untracked file, provider, live database or private frozen payload was changed.

## Implementation and contracts

The owning producer is `decision/evidence_rules.py`: frozen DecisionEvidence uses
Ownership (`owned`, `unowned`, `unknown`), typed user testimony, existing EvidenceRef
and nullable coverage. Frozen DecisionAssessment carries the unchanged Verdict
wire enum, Strength, Literal reason codes and actionable flag. Full signatures and
new explanation keys are recorded in contracts-index.md; no competing public DTO,
fixture, schema, migration, ranker or feature-hash definition was introduced.

Classification ignores score/rank, arbitrary reasons/adjustments, review ratio,
HLTB and behavioral traits. Explicit relevant positive preference independently
qualifies as supported. Observed supported wording requires two distinct actual
cited positive titles sharing one actual candidate tag/facet. Two unrelated
vector contributors, sample_size, duplicate IDs and an asserted source strength
cannot upgrade support. One cited title or an aggregate vector claim is limited;
missing affinity facts are unknown. Unknown ownership always keeps the compatible
WAIT_FOR_SALE verdict with Worth exploring copy, rather than becoming unowned or
a purchase recommendation. Owned sparse output says Explore your backlog.
Known absence means absent from the imported library, not proof of no license.
The external action is Check on Steam; no price/availability/device certainty.

The reason resolver consumes actual R3 compact references and captured immutable
profile source contributions, checking candidate ID/hash, profile snapshot link,
source hash, positive weight and current rejection state. It uses positive actual
selected overlap components and the exact cited source examples, never aggregate
contributor count as proof of a shared facet. Actual candidate values are passed
by the canonical generator through an optional keyword-only candidates seam on
build_generated_run. No second feature query or affinity projector is added.
Missing candidates fail closed. Aggregate reasons preserve aggregate semantics;
Mood recent-zero cannot borrow unused lifetime support. Full tags/vectors remain
retained once upstream. Played-title citations identify stable Steam app IDs and
link immutable public features; display-name resolution remains possible through
those references rather than copying names into each trace.

Sample_size, source_count and observed_title_count are separate. A relevant
declaration is one source and zero observed titles; distinct cited played titles
count independently of aggregate samples. Coverage numerator/denominator/value
remain null when unavailable, never defaulting to 100%. Risk and best_time_to_play
are null. Resume wording cites direct user_report status/revision. Explicit
played_elsewhere, completed, excluded/not_for_me produce history-only assessments;
stale eligible traces carrying those states are suppressed from actionable output.
Dropped alone neither means dislike nor creates bounce.

GeneratedItem uses its existing verdict/section/explanation fields; public schemas
and historical fixture shapes already support these. Issued runs are not rewritten.
The existing actual SQL test confirms saved-run readback remains identical after
mutable catalog changes. Existing canonical surface projections share those saved
items and do not independently classify/rerank.

`narrator/evidence.py` adds an allowlisted canonical evidence projection that drops
caller prose, scores, arbitrary trait/risk fields and unsupported fact kinds.
Its narrate_saved_item entry point always raises NarratorUnavailableError pending
trusted saved-item lookup; no provider call occurs. The legacy narrator/caller and
HTTP route are intentionally unchanged under the coordinator's ownership ruling.
D3 must disable/replace the legacy caller-supplied narration route and bind the
saved run/item to the authenticated account before enabling narration. This new
boundary alone does not secure or activate that old endpoint.

## Verification

Used isolated-worktree, test-first and verification skills; no helpers/subagents.
The authorized Git fallback created the previously absent isolated branch/path
from the exact base; no reset or cleanup of another checkout occurred.

Shared locked Python supplied dependencies only:
`X:/Projects/Hyperion/backend/.venv/Scripts/python.exe`.
Every runtime command used selected backend cwd and explicit selected-source
PYTHONPATH. SQL runs additionally used the existing pinned task-local tzdata path
in durable-sync/.cache/d1b-runtime and empty PYTHONTZPATH. Import proof printed
`X:/Projects/Hyperion-worktrees/evidence-decisions/backend/src/hyperion/__init__.py`.

RED evidence: initial new-suite import failed on the absent owning module. Later
behavioral RED checks reproduced stale completed-item issuance, absent direct
resume-status citation and an explicit declaration incorrectly counted as zero
sources. One test initially lacked a dataclasses import; correcting that test
produced the actual stale-item assertion failure before its production fix.
Initial wrong-cwd test/static commands were corrected; they are not passing evidence.

Final focused command, from backend (using that explicit interpreter/environment):

```text
python -m pytest tests/decision tests/recommender/test_explanation.py
  tests/recommender/test_pipeline_parity.py tests/data/test_private_api_fixture.py
  -q --tb=short
223 passed /17.10s; no skips or failures.

python -m ruff check                         All checks passed.
python -m ruff format --check                246 files already formatted.
python -m mypy                              no issues in131 source files.
git diff --check / staged diff check         clean (CRLF notices informational).
```

The focused command includes real R2 retrieval/generator -> D3 public-feature
commit, immutable private readback, rollback/no-charge and account-generation
fencing, as well as existing decision/legacy explanation compatibility and public
producer fixture checks. Synthetic cases cover explicit/unknown ownership,
shared versus disjoint facets, duplicate title/sample inflation, aggregate vector
limits, current rejected sources, recent-zero/lifetime behavior, arbitrary
prose/adjustments, review ratio/HLTB, null unsupported fields, canonical narrator
poisoning/disabled entry, state citations and separate source counters.

A broader `python -m pytest -q --tb=short` run earlier in this lane completed:
**894 passed,1 failed,1 warning /278.38s**, no skips. It is not a green suite.
Failure: `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous` expects
`ip:unknown`; the ASGI transport supplies127.0.0.1. This is the documented baseline
compatibility failure; Q1 owns its correction. The existing Alembic config emits
a path_separator deprecation warning. This run collected895 tests before the
last three focused regression additions and final narrow state/counter changes;
the223-test final focused run and final statics verify those changes. No repeated
broad suite was used to conceal the failure. No Windows10055 error occurred.

All SQL ran through existing D0 provisioning/db_guard/db_fixtures on owned
randomized loopback disposable projects. The final focused+audit target was
`hyperion-test-cdade3390445`. Earlier owned targets571facb5f804,a70bd3e59b02,
25eb5f04a310 and852ec00d07c4 were also verified and removed through exact helper
teardown, including failed audit attempts. No required SQL test was silently skipped.

One scoped self-review inspected every owned production diff for source checks,
unknown ownership, immutable presentation, bounds, stale states and narration
scope. It found the direct state-citation and source-counter ambiguities above;
both now have RED/GREEN regression coverage. Independent review remains required.

## Preserved-input factual audit and bounds

Read-only source: private-release/backend/evaluation/local/2026-10-15, exact manifest
SHA256 `1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f`.
All21 payload hashes/byte lengths were validated before use; manifest verified
again after use. The source capture was never regenerated. The approved R3
private runner was copied/adapted only under ignored .cache/r4. Imports use the
exporter's explicit schema0009 PROJECTIONS allowlist, reject unexpected fields,
convert timestamps and remap the subject to a synthetic account. Historical
vectors stay unverified and unused. Missing freshness stays unknown. Frozen
explicit preferences are imported as editable revision1, not trained.

Final ignored output: backend/evaluation/local/r4-2026-10-16-audit-final, with the
existing exporter helper's private current-user/SYSTEM ACL verification. Audit
manifest SHA256 is `7b7ccc1ce563af6ccb98835de9eda4045f94764c7dc2376b0d588727b10ad6fd`.
Every recorded product-source hash matches the final implementation files.
Earlier private audit directories audit,audit-pass2,audit-verified are retained
ignored evidence of stopped/intermediate attempts. All these derived private
artifacts share baseline erasure/expiry treatment; none is mirrored to C, staged,
committed or given to a reviewer as raw library data.

The final audit checked120 top20 candidate explanations (20 x3 modes x library /
discovery), including every emitted item:12 each,72 emitted total. The additional
48 top20 explanations were projected privately through the same item function;
they were not inserted into the bounded saved run. All120 substantive affinity
claims were explicit-interest claims, each checked against the actual candidate
facet, current positive declaration and immutable candidate feature hash. All six
failure lists are `[]`. Unsupported risk/time/session/social claims remain absent
or explicitly not_assessed. This capture therefore proves declared-interest
truthfulness under its tag-only fallback; observed/vector wording is covered by
synthetic producer tests, not falsely certified by this capture. Pure canonical
surfaces project the same saved facts; activated HTTP/legacy endpoint corpus
verification remains mandatory and was not substituted with these private projections.

Across all six outputs, candidate order, eligibility/pool/exclusion, score,
adjustments, ranking components and seed match the preceding R3 private audit.
Only two evidence diagnostic counters differ because that prior audit predates
the accepted R3 citation correction: supporting_source_count differs on71 library
and145 discovery traces in each mode; cited_source_count differs on1 library trace
in each mode and3/2/3 discovery traces for Similar/Playstyle/Mood. The initial audit
correctly stopped on these differences. They are recorded explicitly rather than
hidden. Exact-base Git diff also confirms pipeline.py,policy.py,channels.py and
scorers.py are unchanged from3df33a3. No ranking/tuning change is present.

Final generated payloads range297194..486942 bytes across the six mode/scope
outputs, below4MiB. The representative actual generator -> D3 persistence result
has generated301518B, stored content367850B, traces276731B and impressions50510B
(total serialized695091B). Its PG column payload sizes are94004+200083+22236B;
these are representative payload measurements, not full table/index/storage
budgets or actual900-run measurement. The earlier A7 storage-budget warning
remains open: straight-line PG payload alone is about271.5MiB for900 runs, before
other overhead. Q2/R6b must measure actual900-run growth and p95; R4 does not raise
limits or claim that gate passed.

## Secret scans and remaining gates

Reverified official Gitleaks8.30.1 executable SHA256
`17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`.
Actual staged protect scan had0 findings, including normal pre-commit hook.
Actual committed detect scan at31972cc:156 commits/~4.02MB,0 findings. Config env
was cleared in the scan process, full redaction used, no added baseline/allowlist,
and private ignored data stayed outside committed-Git scope. Redacted results
remain ignored in .cache/r4. The documentation commit receives its own staged and
final committed scan; exact final SHA/results are supplied in the handoff.

Open: independent scoped review; D3 trusted lookup/legacy narration guard and
actual saved-run HTTP/input-loader activation; final activated R3/R4 corpus and
account/quota checks; actual900-run/storage/p95; full M1/M2 and private-release
acceptance. No provider provisioning, credentials, live SQL, scorer change,
HTTP/main activation, D3/D5 product-file change, public push or publication occurred.
