# Final whole-branch integration review — conditional

Review date: 16 October 2026. This is the single fresh whole-branch architecture,
security and integration review, performed read-only without helpers. It follows
the coordinator's latest ruling allowing code review during the untimed P1 fill.
It does not turn pending execution evidence into acceptance.

## Scope and exact identity

- Selected product checkout: `X:/Projects/Hyperion-worktrees/private-release`.
- Frozen reviewed head: `e8c9229fd8b2b678cdcda2592ad710fb9d7bea05`.
- Original comparison baseline: `94e5559f1c0a45e275d0f92435c24511aa4da71a`.
- Direct native Git read confirmed the exact head and clean status; the complete
  baseline comparison contains 526 changed paths, 67,333 insertions and 10,630 deletions.
- Complete extended patch SHA256:
  `9dfcddbda052c0a62bb1e12a193feb1fc3f7f3b2b71a8954306b4eb66e69a05f`.
  Production-context patch SHA256:
  `7a7c32a9dca8e2e22fa7cd7f30365d88d5b13931f8fcbdb0e81df59c81cae515`.
  Both supplied hashes were independently matched.
- Requirements: approved trustworthy-Hyperion design, A1–A9 execution amendments,
  A10 account-context contract, latest coordinator seam decisions, contracts index,
  execution ledger, final-review handoff and retained task-review rulings/closures.
  The latest scheduling ruling overrides only the old serial review order.
- Reviewed cross-task seams using actual selected source and concrete regression
  source, alongside accepted producer reviews. This is not a claim to have rerun
  every isolated review or read every lockfile/test/document line in the branch.
  Truncated substantive reads were recovered through bounded selections.

The original baseline checkout, private captures and all product/index/Git state
were untouched. The only reviewer-authored deliverable is this C-side report.
No suite, benchmark, model/audit preparation, provider call, image build, SQL
target or recovery drill was repeated. No new code doubt remained that justified
a targeted executable reproduction beyond existing proof and direct source checks.

## Specification alignment and integration strengths

1. **Captured account intent reaches the authoritative write boundary.**
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/auth/deps.py:19`
   compares a supplied incarnation with the authenticated session before strict
   CSRF work; it never selects an identity. Session refresh also checks current
   SQL generation and durable erasure status. The run, event, preference and
   worker write seams retain captured generation and SQL account locks.
   `X:/Projects/Hyperion-worktrees/private-release/frontend/src/lib/api.ts:191`
   normalizes the assertion, scopes token work by incarnation/epoch and fences
   before send, after asynchronous token work, before its one typed-CSRF retry
   and before response consumption. Logout and deletion revoke server state
   without delayed fixed-name cookie deletion. The real two-page regression
   retains the original delayed response rather than replacing its headers.

2. **Free creation, explicit refresh and immutable history use one service.**
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/recommendation_runs/service.py:234`
   checks same-ID payload replay before preparation, captures the normalized key,
   and claims before expensive generation. Finalization at line 452 locks the
   original account, checks lease/current inputs, then applies successful forced
   quota and private persistence atomically. Canonical public-feature writes have
   their separate validated transaction; they cannot recreate an erased account.
   Current aliases update only through successful POST. Current/history reads
   validate ownership and saved content and return live quota/freshness separately
   from issued content. P1's helper at line 182 removes only the redundant third
   local parse; both full account/content/candidate validation boundaries remain.

3. **Frontend recovery preserves operation and view identity.**
   `X:/Projects/Hyperion-worktrees/private-release/frontend/src/app/decision-report/decision-report-client.tsx:202`
   keeps interrupted free work tied to its original operation and bounds its
   checking-related recovery attempts; paid uncertain work requires explicit
   exact-operation recovery. Sequence and account checks fence late responses.
   Historical pages are keyed by the requested run and do not silently regenerate.
   Correction-driven current refresh and known dismissal deadlines use free
   creation. The accepted passive-revalidation limitation is preserved.

4. **Ranking, retrieval, provenance and displayed claims share their producers.**
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/recommendation_runs/inputs.py:17`
   and line 46 derive live identity and captured ranking inputs from the same
   profile/version/dismissal producers. The non-building profile lookup matches
   exact current identity rather than falling back to the latest stale snapshot.
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/recommender/run_adapter.py:261`
   and line 271 converge on the same retrieval-result/ranking/reason assembly for
   SQL and offline evaluation. Retrieval and ranking both enforce scope and hard
   exclusions. Current affinity removes not-for-me support while preserving
   immutable observations. Verified vectors require current input and encoder
   provenance; old missing provenance remains tag-only.
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/decision/evidence_rules.py:128`
   checks candidate/source hashes, revisions and actual selected support before
   rendering typed claims. Unknown ownership, session suitability, energy,
   catalog coverage and unavailable social capabilities do not become facts.
   Legacy route adapters consume saved canonical results; narration stays disabled.

5. **Space savings do not discard replay/export evidence.**
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/recommendation_runs/repository.py:196`
   checks relational owner/generation/run/app/position/feature identity and exact
   trace digest against the retained canonical run. Old full traces require exact
   equality; new reference schema rejects extra fields. Candidate count/size
   checks precede candidate hydration. Normal saved writes retain the 4 MiB bound.
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/privacy/service.py:155`
   expands one bounded run at a time; other sections use keyset traversal and
   bounded SQL chunks. Repeatable-read acquisition retries discard the failed
   snapshot before yielding; they do not replay a partial stream. Referenced
   public features retain restrictive FKs. Retention rechecks victims under the
   captured account lock and preserves referenced profiles and high-water anchors.
   Inspected actual SQL regressions cover corruption/pre-hydration, mixed trace
   formats, complete export, acquisition conflict and erasure/relogin during retry.

6. **Deletion remains authoritative across SQL, Redis and worker lifetimes.**
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/privacy/service.py:62`
   durably appends both journal copies under the account lock before SQL deletion
   and acknowledgement; cancellation cannot release that lock while append runs.
   Redis cleanup is generation scoped. Journal matching/flush failure quarantines
   use, and complete-prefix repair cannot discard a malformed or divergent intent.
   API startup and worker startup/ticks reconcile before admission; worker
   `locked_job` at
   `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/sync/service.py:135`
   rechecks account generation, journal and lease before private final writes.
   Login upsert and the remaining legacy feedback writer use the same durable
   generation boundary. Restore documentation requires stopped writers, verified
   latest independent history and reconciliation before exposure.

7. **Private package selection and migration are explicit.**
   `X:/Projects/Hyperion-worktrees/private-release/scripts/private-config-check.py:116`
   rejects conflicting inherited interpolation inputs, while line 130 compares
   actual resolved images, mounts, labels, build arguments, ports and credentials
   with the canonical protected selection. All relevant operator commands use
   that selection. Image revision/family checks accompany immutable IDs.
   `X:/Projects/Hyperion-worktrees/private-release/backend/private_preflight.py:16`
   checks encoder, journals and exact migration head; startup does not migrate,
   initialize journals, seed private history or fetch models. The 0013 shared
   public tag-key function/index matches the accepted bounded P1 exception.
   App Docker contexts are allowlisted and exclude captures/configuration.

8. **Release claims have separate evidence gates.**
   `X:/Projects/Hyperion-worktrees/private-release/scripts/release-report.py:152`
   requires applicable supplied technical proofs, genuine complete Steam steps,
   current data, clean executed suite counts and no blocking failure. It preserves
   failed/unassessed states, distinguishes M2 from M3/M4/public, and recomputes
   derived outcomes. The accepted Q3 review independently checked all 209 app
   inputs against adbd and Q3 source. That is component correspondence, not a
   later whole-tree test or image rebuild certificate.

## New actionable findings

**Critical: none established. Important: none newly established. Minor: none
newly raised.** No speculative feature, refactor, additional broad suite or
duplicate isolated-task review is requested.

One independently discovered common-source blocker was reported by Q1 during
this review and is already assigned by the coordinator, rather than duplicated
as a new final-review finding:

- **Assigned pending correction:**
  `X:/Projects/Hyperion-worktrees/private-release/backend/src/hyperion/evaluation/runner.py:47`
  imports an ACL helper from the frozen legacy exporter. Q1 reports the unchanged
  full mypy configuration follows that dependency and produces 57 errors against
  intentionally retired legacy APIs. The same R6 owner is to provide a typed
  current ACL leaf, preserving actual ACL behavior and the frozen exporter blob
  without suppression. Its accepted delta, common type-check result and any
  affected application-input/image correspondence must be checked in this
  review's later bounded closure. The failed current check is not waived.

## Runtime evidence actually inspected

Read the supplied sanitized Q2 receipt only, not its referenced secrets, raw
Compose environment, private captures or protected logs. Independently matched
`C:/Hyperion-Private-Config-e09811888780/runtime-receipt-adbd17e32ee6.json` SHA256
`7ccd6d61a8d5a8ad9ba01f6d7e58cb06fb294ebbf9801f5e5d0817562de8ebb7`.
These are inspected producer receipts, not operations rerun by this reviewer.

- Actual application source label is `adbd17e32ee676b92b4218c04654ebee6e59c42f`.
  API/worker image is
  `sha256:8c4b5ca818df86db803bc50009b7e69118786145647d7ed5eebfcfe0fd329664`;
  web image is
  `sha256:a56d94b4662f52d5c3065e50240d6b70095dfc370c7c27ac925ae1089ed42c72`.
  No e8 image label or whole-tree runtime equivalence is claimed.
- Explicit migration changes 0012 to 0013; public catalog/vector row counts remain
  19,219 with matching recorded semantic digest, users/jobs zero at this receipt,
  pgvector 0.8.2, PostgreSQL server/client 16.15 and Redis 7.4.11.
- App containers run UID 10001, read-only, capability-free and no-new-privileges;
  HTTP/web bind loopback, datastores have no host ports. Health/readiness/web are
  200, named unauthenticated private routes are 401, untrusted CORS is denied and
  Redis rejects unauthenticated PING while authenticated PING returns PONG.
- Actual worker PID1 consumer and idle SIGTERM exit 0 in 0.6974223 seconds are
  recorded. This does not substitute for a current genuine provider job.
- The initially expected unchanged PostgreSQL container ID failed and remains
  recorded. The new container uses the same datastore image and same named data
  and backup volumes. Only the init.sql bind source moved to the retained exact
  archive; its bytes match and populated initialization was skipped. The receipt
  correctly keeps `same_physical_mounts=false` for the full set while separately
  proving named-volume equality. Retain that active archive input.
- The Q2 report separately records exact locked/model/160-runtime-file checking,
  CPU384 normalized offline execution and source-specific recovery/patch evidence.
  The old recovery drill and final idle refresh have distinct scopes. Original
  unrelated-container continuity is only the actually retained prefix/UTC-second
  baseline precision. No full historical identity is invented.

## Cannot yet verify — required closure items

1. **Final P1 latency:** actual 900-success retained-history fixture followed by
   the declared five warmups and 100 GET/100 POST measurements, unchanged limits,
   exact fixture binding/loaded source and idle measurement barrier. Historical
   1d1ff40 storage 224.0546875 MiB PASS and GET 546.6575 ms / POST 8237.2310 ms FAIL
   remain historical. The later 30-GET 389.1944 ms preliminary result is not final
   acceptance; neither is the active fill. Windows Python 3.12.13 measurements
   must not be relabeled Linux-image Python 3.12.15 latency.
2. **Final common Q1:** one accepted common-source full backend/frontend/browser
   matrix and required statics, exact totals and source/runtime attribution.
   Q1's latest reported frontend 190/static passes do not close the reported
   backend mypy failure or missing aggregate/browser receipts. Old task passes
   cannot certify the common candidate. Inspect the one assigned ACL correction
   and its owning review before closing this item.
3. **Genuine Steam/operator evidence:** ordinary Connect Steam login/callback,
   current sync/profile, actual correction/canonical decision/intent/logout and
   dated redacted current top-20 usefulness/claim inspection. Reaching Steam's
   site alone is not completion. A human credential/MFA requirement must be
   established from the actual flow rather than assumed; no bypass is authorized.
4. **Final delivery artifacts:** actual selected-ref private bundle, ancestry/ref
   and hash manifest, fresh required final scans, sanitized evaluated release
   report and explicit applicability for changed source versus retained images.
   The planned report/schema and build-input manifest are not these receipts.
5. **Final source/component mapping:** after the assigned ACL fix and evidence
   commits, retain this e8 code-review identity and append a scoped correction/
   receipt closure. Inspect what changed in actual Docker inputs; do not reuse
   the 209-input equality claim unchanged if a new src leaf changes the set.
   The coordinator must explicitly justify retained performance/runtime evidence
   by affected component rather than relabeling all source as tested.

## Retained limitations and declined judgments

These are existing approved boundaries, not new waivers. Each remains visible in
the eventual report; concrete contradictions inside normal APIs would still be
actionable.

- Partial cached catalog coverage and legacy vectors without proven provenance:
  do not infer missing metadata or current provider freshness; actual operator
  usefulness/current data remains required.
- No verified social-capability producer; duration/energy unsupported: retain
  not_assessed and no fabricated route/browser social-conflict proof.
- Absent edition annotations and relevance labels: semantic title/duplicate
  metrics remain unknown where required; app-ID counts are not semantic proof.
  Frozen input interventions are not isolated causal-channel superiority.
- Passive expiry: known mounted deadlines invalidate for free; newly opened
  views may need current/focus/pageshow/visibility revalidation for unrelated
  prior-run expiry. No account-wide scheduler promise is added.
- A10 optional legacy headers: supplied assertions are checked, but headerless
  old callers do not gain originating-view intent safety. Mandatory retirement
  remains a separate public-stage obligation.
- Ordinary admin-corrupted CORE full-run pre-hydration: previously accepted
  maintenance boundary; normal immutable write bounds and newly hydrating
  candidate/export preflight were checked. No universal corrupt-database memory
  hardening certificate is inferred.
- Local two-disk/process/fsync recovery: no host-loss, power-cut or offsite
  durability certification. Quarantine/latest-history provenance remains an
  operator requirement, not something a matching pair alone can establish.
- Node 22.23.3 is qualified only with the disclosed announced 21 October HIGH
  security-fix boundary; recheck available fixes if final release reaches that
  date. Unresolved OS inventory/reachability records (133 backend, 111 web and
  retained datastore assessment) are not a vulnerability-free claim.
- Existing caniuse-lite age and next-lint deprecation notices remain nonblocking
  maintenance. The earlier reset-500 did not recur but remains unclassified.
  Previously corrected separator/EOF/evaluator-status/P1 wording findings stay
  closed; this review does not reopen them.
- Unsupported retired scorer imports remain intentionally retired; the frozen
  baseline artifact and its guarded exporter retain their separate compatibility
  contract. The newly assigned typing import issue must still be corrected.
- M3 personal efficacy, M4 transfer and all public-host controls remain unassessed
  until their actual studies/proofs. No clicks, intent, synthetic test or technical
  pass establishes unexpected action, enjoyment, return, business demand or
  publication authority.
- Arbitrary external proof authenticity and comprehensive free-prose DLP are
  operator/reviewer responsibilities; the owned report validator validates
  structure and applicability, not the contents of every referenced artifact.

## Conditional integration verdict

**The reviewed e8 integration design is conditionally approved, with no newly
established actionable cross-task code finding. Final private-release/M2 approval
is withheld.** The already assigned common-type-check correction and the actual
P1, common Q1, Steam and final-artifact evidence above remain required.

Use this same reviewer for only the accepted bounded correction and actual
receipt closure. Do not commission another whole-branch review or repeat the
900-run/storage/model/recovery work merely to obtain this report. If a concrete
later finding requires a fix, consolidate it through the coordinator and preserve
source/runtime/performance mappings. This review grants no distribution, push,
public/Tailnet exposure, original-data deletion or new policy exception.
