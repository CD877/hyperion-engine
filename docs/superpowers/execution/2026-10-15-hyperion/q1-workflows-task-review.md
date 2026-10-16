# Q1 workflows task review

## Spec compliance

**Issues found — one required browser assertion is missing.** The owned implementation otherwise follows the Q1 continuation scope: tests, tooling, CI and documentation, with no production/dependency delta in the supplied accepted-base patch. This is a task implementation review, not Q1/M1/M2 release acceptance.

Reviewed base `abc6d8d1f7cbc5c6f4d4baaba840825160ca6c4d` → head `18de44032894bc4eb9d9b290b91bd6cfbd8b3750`, selected source `X:/Projects/Hyperion-worktrees/browser-workflows`. The supplied package is 144186 bytes; SHA256 independently matched `1b78ab6ae35c9eddcd5c6c53c73e01ca25e7b0ebedb97bf281164e51e349c1bc`. Package metadata lists eight commits including merges. The C-only final author receipt reports the actual five nonmerge commit scan, approximately 128323 bytes, zero findings; I did not conflate those counts.

Requirements read first from q1-brief.md, then coordinator-seam-decisions.md, execution-amendments.md and account-context-contract.md. The social-capability ruling is binding: actual browser assertions correctly require social/duration/energy `not_assessed`; no manufactured catalog_capability, saved run mutation or fake trusted producer is present (frontend/tests/e2e/onboarding-decision.spec.ts:105–127; backend/tests/e2e_workflows.py:114–121). Host processes/API-owned worker and no unused Compose app overlay are the explicitly retained implementation architecture (docs/testing.md:31–33, 52–55).

## Strengths

- **Real application seams:** deterministic upstream observations pass through actual ingestion parsers and actual `claim_job`/`run_claimed_job`, rather than installing finished profiles/runs (backend/tests/e2e_workflows.py:30–92, 244–272). The 121-app test proves a usable profile/run while achievements are held, then all 121 achievement calls complete (frontend/tests/e2e/onboarding-decision.spec.ts:15–35).
- **Isolation and lifecycle:** the only D0 shell change prints already-persisted run/state metadata before Docker provisioning; its real-shell/fake-Docker test asserts ordering, failed-provision teardown and no credential-shaped output (scripts/test-data-up.sh:25; backend/tests/test_d0_metadata.py:18–55). Runner changes keep checks/logs/browser output inside owned scratch, stop/wait application processes before D0 teardown, and remove scratch afterward (backend/tests/e2e_runner.py:326–364, 367, 432–456).
- **Useful race regressions:** actual profile activity locks and the actual advisory-lock scalar are observed without fabricating export results (backend/tests/e2e_workflows.py:177–190; frontend/tests/e2e/ownership-privacy.spec.ts:273–315). The permanent 30th test exercises a free response crossing midnight and real AccountShell checking, then explicit post-settle focus (frontend/tests/e2e/midnight-overlap-diagnostic.spec.ts:39–85).
- **Ownership and privacy:** B cannot read A's run/events; profile/export identity follows the session; erasure retains an old cookie only in memory and proves server rejection after same-Steam/new-incarnation login despite a surviving Redis record (frontend/tests/e2e/ownership-privacy.spec.ts:119–145, 147–224). Original auth tests remain outside this patch and their real delayed-logout/A10 cases remain intact in the inspected source (frontend/tests/e2e/account-auth.spec.ts:76–144, 146–215).
- **CI and artifacts:** full-history baseline-object proof, frozen installs, backend/frontend/browser jobs and explicit harness types/lint are included (.github/workflows/ci.yml:29–128). Failure uploads allow only synthetic PNGs and sanitized counters with three-day retention; reporter omits arbitrary errors/URLs/headers/cookies/attachments (frontend/tests/e2e/sanitized-reporter.ts:11–38). Browser routing blocks external destinations (frontend/tests/e2e/helpers.ts:166–174).

## Prioritized issues

### Important — Q1-R1 [P2]: prove preference corrections reach the actual ranked output

**frontend/tests/e2e/onboarding-decision.spec.ts:64–67 and :279–286.** Both preference-correction journeys pass if the write persists and regenerates a run with different version metadata while the canonical generator ignores the corrected preference. They assert run identity/version/count/quota and stored facet weights, but never compare the returned candidates' ranking, attributable adjustments or reasons. The separate not-for-me test reads the affinity projection directly (:137–159), so it does not close this preference-to-generated-output gap.

The brief explicitly requires a saved-run GET followed by exactly one free POST with **materially corrected output**, and the coordinator requires integrated correction/ranking effects. Extend one existing journey using deterministic synthetic tags and a correction with a predictable effect; assert a corresponding actual RunEnvelope ranking/adjustment/evidence change, while retaining one new run, zero charge, immutable historical output and no automatic extra regeneration. Do not fabricate profile/run facts or infer unsupported social capabilities. This is a missing acceptance assertion, not a claim that production ranking is broken.

### Minor — inherited validation notices remain open

**docs/superpowers/execution/2026-10-15-hyperion/q1-report.md:123.** Final validation still emits the disclosed caniuse-lite age and next-lint deprecation notices. These are inherited, do not invalidate the reported test pass, and are not permission for a dependency upgrade in this task. Retain them in the final common-source verification record and route their eventual cleanup to the appropriate tooling/dependency owner.

## Cannot verify / remaining gates

- Author evidence records one unfiltered **30/30 browser PASS in 285430.869ms**, 27 focused guard/tooling checks PASS, actual build PASS, and final frontend **190 tests / 23 files PASS**, plus production/harness lint/types/format (q1-report.md:115–123 and the deliberate C-only final receipt). I reviewed those claims against the implementation; I did not rerun suites or certify their raw historical output.
- The prior test-reset500 did not recur and remains unclassified; this review does not call it fixed (q1-report.md:119). The retained export/E2 regressions and their reported final passes do not classify that earlier setup error.
- Final common R6/Q2-source full backend/frontend/browser aggregate, deployed worker/package/independent-journal restore qualification, and genuine Steam/Q3 remain pending separate gates (q1-report.md:135; docs/testing.md:65–67). The lack of a final common aggregate is disclosed and intentionally deferred, not a false task PASS or an additional implementation defect.
- Existing auth spec bodies, strict DB guard, malformed/replay OpenID tests, pinned Playwright/package script and original rate-limit repair predate this accepted-base patch. The patch preserves them; I did not recreate historical red/green evidence, recompute original Git blobs, perform a new secret scan, or claim a whole-branch/security/release certification.
- Screenshot contents, actual historical resource-cleanup audit, and remote Linux CI execution were not independently reproduced here. Their bounded author evidence is distinct from my source review.

## Focused unchanged-source checks

These were read-only checks for named concrete risks, not a code crawl; no Git rediscovery or suite execution occurred.

1. **Risk: backend-only mode or browser runner inherits private configuration, initializes journals before datastore verification, or cleans unrelated paths.** Inspected only unchanged surrounding runner sections needed to judge the modified main/cleanup hunks: backend/tests/e2e_runner.py:25–36, 92–325 and 370–409. Environment allowlisting, selected-source paths, guarded migration/Redis verification before scratch initialization, exact owner marker/path/link checks, and owned child startup are present.
2. **Risk: new workflow/control middleware can bypass the original auth factory guard, alter held response headers, or accept unmatched outbound provider traffic.** Inspected e2e_provider_app.py:1–175, omitted from the diff's factory hunks. Guard/Redis/journal checks precede application/settings setup; outbound transport rejects unmatched requests; the barrier delays the actual ASGI response start and forwards it unchanged.
3. **Risk: retaining original auth bodies leaves the required actual A10/delayed-Set-Cookie browser proof absent.** Listed only the six e2e spec filenames and inspected unchanged account-auth.spec.ts. An initial guessed auth-account-context.spec.ts path did not exist; the actual account-auth.spec.ts contains three tests, including two-page shared cookies, original logout-response completion and stale assertion/token/domain rejection. No source or Git identity was changed.

The full supplied patch was reviewed in one logical pass. Tool output truncated its middle, so only the omitted package sections were retrieved in bounded pages; new-file line references were mapped from the patch. No changed source file was re-read in full; focused surrounding-code checks are listed above.

## Quality verdict

**Needs fixes for Q1-R1.** The harness is carefully isolated and exercises meaningful real behavior across concurrency, privacy, quota and account lifetimes. Add the required semantic correction assertion before approving the Q1 task implementation; preserve the final aggregate and Q3 distinctions above.

## Q1-R1 scoped closure — fix round 1/5

**Q1-R1 ADDRESSED. Final task spec verdict: compliant within the reviewed Q1 implementation scope. Final task quality verdict: Approved.** This closure supersedes the earlier Q1-R1 needs-fixes verdict only; the inherited minor notices and all cannot-verify/final-gate qualifications above remain unchanged.

Reviewed exact fix base `18de44032894bc4eb9d9b290b91bd6cfbd8b3750` → dispatched clean fix head `8f40e65b04c47598ae11ca9271f7a1d762cb999b`. Read the complete narrow package once, the source report's final Q1-R1 section, the updated C report including its final committed receipt, and the previous finding. Independently verified package length 9958 bytes and SHA256 `0adc6eb321f72083aaeb5e1a9884bd8f15d48a79a0ba9208d5a012e0188f907a`. The diff changes only the existing preference journey and its owned report.

- **Semantic gap closed:** frontend/tests/e2e/onboarding-decision.spec.ts:54–61 retains an actual fighter candidate without explicit-interest evidence before the UI correction. Lines 79–95 require that same app's rank to improve, a fighter to become lead, an explicit-interest fact to identify the corrected facet and preference revision, and the shown reason to change. An ignored preference with metadata-only regeneration now fails the test. These are assertions over actual returned canonical runs using the existing deterministic catalog; the fix adds no fabricated profile/run/provider facts.
- **Original safety conditions preserved and strengthened:** frontend/tests/e2e/onboarding-decision.spec.ts:62–66 captures real run POSTs after the original saved run; :96–113 retains one new run, zero paid quota, stable reload/focus and historical navigation; :114–122 requires the complete historical run to remain equal to the original, live paid quota zero, exactly one captured POST and force_refresh=false. No production, fixture, dependency, auth, guard or test-count change appears in this fix.
- **New important fix breakage: none found.** The modulo assertions intentionally encode this synthetic fixture's existing three-way tag vocabulary. They verify a controlled semantic effect without prescribing ranking for unrelated product inputs.
- **Bounded evidence reviewed, not rerun:** the updated source/C report records the actual focused journey 1 PASS in 14446.566ms, 27 guard/tooling checks PASS, selected-source build PASS, and touched types/lint/format PASS. The C-only post-commit receipt records one actual fix commit/~5625 bytes scanned with zero findings. Exact 596ea1aeaed8 app → guarded D0 → scratch teardown is reported audited. These remain author execution/scan/cleanup evidence; this closure does not independently certify those historical runtime facts.

No suite, focused test, Git discovery or new unchanged-source inspection was needed for this assertion-only fix. No source/index/HEAD/branch state was mutated. Historical full30 and frontend190 evidence is not relabeled as a new full-suite run. Final common R6/Q2-source backend/frontend/browser aggregate, historical reset500 classification, package/restore and genuine Steam/Q3 remain separate, unwaived gates.
