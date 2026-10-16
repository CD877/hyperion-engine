# Private release evidence checklist

Q3 deterministic implementation prefix,16 October 2026. This checklist supplies no
release certificate. M2 remains unassessed until accepted producer heads and fixed
runtime readiness are supplied and every required proof passes. Original source,
private captures and operator state remain untouched. No final-ready report is
created by the prefix. [Task report](../superpowers/execution/2026-10-15-hyperion/q3-report.md)
records actual implementation checks and outstanding work.

The [operator preparation](private-operator-proof.md) records actual exposed-session
inventory, genuine UI route and final source/runtime/bundle plan. It executes no
authentication and creates no final artifact.

## Evidence sequence and ownership

- [ ] Coordinator supplies final accepted R6/Q2 heads and fixed-runtime tuple.
  Consume source-scoped producer reports once; never repeat900-run fill, model/audit
  preparation, Q2 recovery drills or Q1 suites for Q3 documentation alone.
- [ ] Q1 final common backend/frontend/browser results at selected integrated
  revision, all required checks complete, totals/failures recorded. Retain actual
  command/artifact links; local evidence is not an executed remote CI run.
- [ ] R6 frozen baseline/replay before/after ranking metrics, diversity/coverage,
  prohibited regressions,900-run physical≤250 MiB budget and measured HTTP p95 gates
  (warm GET≤500 ms, generated POST≤5 s excluding sync), exact loaded process/model/data.
  Metrics-only source differs from measured process; never relabel it.
- [ ] Q2 exact app/datastore image/config/schema/model tuple, offline 384-dimensional encoder,
  tzdata/DST, worker/lease/restart/provider, package smoke and restore proof accepted.
  Latest erasure-journal independent recoverability/provenance remains explicit.
  Node/OS/advisory and public-catalog age qualifications are retained.
- [ ] Actual private binding/expected local or Tailnet reachability, no public
  API/datastores, Redis unauthenticated rejection and protected authenticated
  success, readyz, origin/cookie/CORS agreement and example-secret rotation proven.
  Read-only inspection only; no public DNS/firewall changes.
- [ ] Fresh useful Steam data and dated safely redacted real-library top-20 read.
  Old May capture cannot satisfy freshness; catalog cache and private membership
  have distinct ages. Qualitative top 20 is not calibration or efficacy.
- [ ] Genuine private origin→Connect Steam→real Steam login→callback/session/cookie
  →sync→profile evidence/correction→canonical decision→intent→logout invalidation.
  Inspect existing browser/Steam session first; reuse authorized protected config.
  Ask only for an actually required visible credentials/MFA/captcha interaction,
  never secret text. Complete autonomous checks first. No test provider/bypass,
  real DELETE or synthetic reset of genuine operator state.
- [ ] No known blocking failures; final source staged/committed scans recorded with
  actual Gitleaks version/checksum/commands/range/exit/finding counts, no allowlist.
- [ ] Versioned sanitized report validated; fresh combined Q3 review followed by
  final whole-branch review. Parent chooses integration/private artifact handoff.

## Version 1 input

Run `python scripts/release-report.py --input <sanitized-evidence.json> --output
 docs/releases/reports/<UTC-date>-<revision>.json` from the selected source. Create
the reports directory deliberately after accepted prerequisites. The CLI creates
output exclusively, refuses overwrite and exits2 for malformed evidence/output.
Exit0 means a valid report was written, **not** that gates passed; inspect statuses.
UTC date-time strings must use extended RFC3339 with T, seconds and trailing Z;
date-only/basic/space-separated parser alternatives are rejected before evaluation.
Input and evaluated output conform to [report-schema.json](report-schema.json).
No service, SQL, provider, model load or git discovery runs in this script.

The standard-library validator supports only the keywords/types/formats used by
our owned v1 schema, rejecting unsupported schema keywords/types/references/formats.
It is not a general JSON Schema engine. Unknown fields, bool-as-integer/nonfinite
counters, malformed dates, obvious Steam IDs/key patterns and unsafe evidence refs
are rejected. Schema errors contain paths, not supplied private values. This is a
bounded sanitizer check, not DLP or proof that arbitrary prose contains no secrets:
the operator must sanitize every input/attachment and run the real secret scan.
No raw account IDs, cookies, keys, storage state, library or feedback text enters
shareable reports. Completed study and raw proof artifacts stay protected outside Git.

| Field | Meaning |
| --- | --- |
| schema_version/revision/dirty/generated_at_utc | v1, exact40hex assessed source, cleanliness, explicit UTC Z as-of time |
| environment | Sanitized target name/origin, actual runtime revision and scoped runtime proof |
| test_totals | backend/frontend/browser statuses and passed/failed/errors/skipped; zero executed or required skips cannot pass |
| known_failures | Blocking boolean and sanitized evidence reference, no private payload |
| browser_mock_provider | Explicit Q1 provider disclosure; never substitutes for genuine Steam proof |
| steam_operator_proof | Steam provider, exact origin/time, all required journey steps and scoped evidence |
| versions | Profile/catalog/scorer/config/schema identities; null means unknown and blocks M2 |
| evaluation_artifact | fixed_corpus/prohibited_regressions/coverage_diversity/storage_budget/latency_budget/qualitative_top20 proofs |
| data_as_of | Actual observed UTC, selected valid-until UTC, current/stale/unknown, nonempty truthful disclosure/evidence |
| backup_restore | Accepted source-scoped package/restore evidence |
| private_network_checks | binding/datastore_isolation/redis_auth/readyz/origin_cookie/secret_rotation proofs |
| security_claims | auth_account_context_csrf/export_erasure/secret_scan/dependency_scan/package_smoke proofs |
| product_outcomes | Intended actions, genuine self-report or legacy ambiguous records; no free-text feedback |
| studies | R6c personal_efficacy and later friend_transfer actual versioned analysis proofs |
| public_checks | Every named SECURITY.md §7 gate; all remain unassessed until actually verified |
| limitations | Sanitized qualifications/missing evidence, never an implicit waiver |

Every proof has status passed/failed/not_assessed, actual source_revision,
applies_to_revision and evidence references. Missing/unknown fields never become
passes. Use null source/target and empty evidence with not_assessed for unavailable
proofs; do not invent future hashes or placeholder passes. source_revision is what
the producer actually loaded. applies_to_revision is an explicit coordinator/reviewer
applicability statement, supported by the cited report; it must match assessed
revision. Exact source adoption or scoped no-change rationale must justify it;
copying the current hash is not evidence. environment.runtime_revision is the
actual loaded app source and must equal the assessed product revision. Image,
report-document, metrics-only and source revisions remain distinct in attachments.
A report commit does not retroactively become runtime source. The tool validates
these assertions and refs, not the authenticity/content of external evidence.

Refs accept sanitized docs/artifacts/private-evidence relative paths or exact
GitHub Actions run/artifact URLs. They are labels, not permission to expose private
artifacts. No URL query secrets, absolute private paths or raw output. Store private
locations in the protected task/operator handoff instead. Date freshness is assessed
as of generated_at_utc, never inferred from file mtime. valid_until is explicitly
chosen/disclosed by the accepted freshness policy; a stale report is historical,
not evidence of current readiness. Nonblocking qualifications remain in limitations;
missing requirements cannot be relabeled nonblocking to make M2 green.

## Deterministic gate semantics

M2 requires all named technical proofs applicable/passed with nonempty refs/source,
clean source, matching runtime/origin, versions, nonfailed/nonskipped executed suites,
no blocker, complete genuine Steam proof, and current disclosed unexpired observed
data. Missing evidence yields not_assessed; observed failed proof/test/blocker yields
failed. private_release_ready is exactly M2 passed. It requires no actual outcomes.

M3 personal efficacy and M4 transfer consume their actual versioned study analyses;
actions or green capability tests alone cannot set them passed. R6c interprets
opportunities/usefulness/influence/enjoyment/return and uncertainty under A3. Q3 does
not run the study by writing a template.

acted_on_count counts distinct public app IDs with actual user-reported started or
bought, run/impression/date/evidence and explicit useful/new_to_user values (unknown
may remain null). Intent/click/legacy/install/wishlist/counter delta/standalone
enjoyed or returned is not a discovery action. Three repeated actions on one app
remain one. Unexpected discovery additionally requires useful=true,new_to_user=true,
no earlier pre-action already-known rewrite, and complete consistent frozen title_group
annotations across eligible acted IDs. Unannotated/conflicting groups yield null
unexpected_acted_on_count with annotation coverage; they never claim exact semantic
zero or satisfy the public discovery gate. App-ID count is still reported separately.
Empty observed outcomes can truthfully remain zero while study is unassessed.

Prospective discovery additionally requires visible_exposure=true, shown_at_utc,
awareness_at_utc and action_at_utc with shown≤awareness<action≤report generation,
and action's UTC date equal to the separately supplied action date. These UTC
fields refer to retained run/impression evidence; missing chronology remains
unassessed, never fabricated from ordering or file time. Basic acted app-ID counts
remain unchanged when prospective evidence is incomplete, but the semantic discovery
count is null and cannot pass public readiness. Earliest visible user-reported
awareness is keyed by app and explicitly annotated title group before action
filtering. An earlier known testimony or introduction without action still fences
a later exposure. Future-known testimony cannot erase a valid earlier unexpected
action, independently of input order. A genuine follow-up may preserve its original
exposure/awareness. These semantics align with accepted R6 E2; they do not collect
human outcomes or validate the authenticity of supplied evidence.


Public requires M2/M3/M4, three attributable unexpected semantic titles, and every
public_checks proof. It remains separate from overall M3 utility. A valid positive
informational assessment never authorizes deploy/bill/invite. All unknown later
stages remain not_assessed. No finance/business approvals are invented.

## Proposed common source and application-image correspondence

[application-build-inputs.json](application-build-inputs.json) enumerates every
application COPY/build-control input from the inspected accepted Dockerfiles and
allowlists: 163 backend and 46 frontend paths, each with Git mode/blob, committed hash
and actual worktree byte hash. Q3 and accepted adbd17e have identical selected input
sets and bytes. Q3's only changed tracked backend/frontend paths are excluded
backend/evaluation/README.md and backend/tests/test_release_report.py; root scripts,
release schema and docs are outside those app build contexts. This proves component
input parity, not whole-tree equivalence or an actual image test. Fixed model/
licenses/base/build arguments and actual image IDs still require Q2's tuple.

The exact clean proposed candidate includes all accepted P1/Q2/R6 plus Q3's complete
validator/schema/tests/docs, and is supplied for the one later common-source Q1
run. Parent serializes that run after P1 timings. An adbd-labeled image stays
adbd-labeled; the final report's assessed product/runtime revision and the tested
candidate/report-document revisions remain explicitly distinct in evidence. Never
claim a later documentation commit was loaded or tested as a runtime change.

## Handoff and rollback

[private-study.md](private-study.md) is blank, handed serially to R6c for prospective
execution/day-14 analysis. M4 follows M2/M3 with 3–5 different-taste users, own sync,
preferences/privacy and support. No reminders/invitations/messages are scheduled.
U5 private PNG is optional post-core, separate from shipped JSON owner export;
public share/OG additionally needs consent/revocation/authz/hostile/privacy review.
Keep public closed. New failed results create a new report; never erase prior
failure evidence. Pause private handoff for blockers and use Q2 accepted rollback/
journal quarantine, without resetting or deleting genuine operator state.
