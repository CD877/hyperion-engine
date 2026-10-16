# Q3 combined specification and code review

Review date: 16 October 2026. One fresh combined review, performed read-only with
no helpers. The coordinator's latest review-scheduling ruling permits this review
during P1's untimed history fill, with actual acceptance evidence pending.

## Exact scope and provenance

- Selected checkout: `X:/Projects/Hyperion-worktrees/release-evidence`.
- Frozen head: `9e4771a98c0b0e6334876fbd99956c3397be716c`, clean when inspected and
  still clean after review reads/probes.
- Accepted comparison base: `adbd17e32ee676b92b4218c04654ebee6e59c42f`, included
  in the candidate. Original Q3 base: `93c8bc2d29a98d53e585d2f65a60f637e0f50b64`.
- Reviewed all 15 net Q3 paths: evaluator, complete schema and test file, complete
  CLAUDE/README/SECURITY/PM/master-plan reconciliation, release checklist, study and
  operator preparation, build-input manifest, source task report and two EOF-only
  evidence cleanups. No application implementation or lockfile change is in this delta.
- Frozen extended patch: 384474 bytes, SHA256
  `bc694ef987ccc2c6758eb0a13469bbaeda721692282663c529cb4dd72be01868`.
- Authoritative frozen source `q3-report.md` SHA256:
  `811f14a71d361225fa9de30cdb31a1c1f474a6af8ccd09860d5da38f141bde8f`.
  The current C mirror SHA256 is
  `e681dce9d1f4de998c187356bf7dc373ae69656c8b08304a6fc179cee8e2f335`.
  Its only content addition is the 42-line post-commit C receipt naming the final
  head/scans/pending state. The coordinator confirmed this provenance; the earlier
  dispatch's source/mirror equality was erroneous. This is no implementation change.

Read requirements: Q3 brief, activation/prefix handoffs, execution amendments,
account-context contract and current coordinator seams, including the conditional
review scheduling and accepted maintenance/public-stage boundaries. Recovered
truncated reads with bounded follow-up reads.

## Specification alignment and strengths

- `scripts/release-report.py:149` evaluates supplied sanitized evidence without
  provider/application imports, mutation or inferred passes. M2 requires all named
  technical proofs, matching runtime/applicability, complete genuine Steam steps,
  current disclosed data, executed clean suites and no blocking failure. Missing
  proof stays unassessed; observed proof/test/blocking failures stay failed.
- `scripts/release-report.py:270` separates M3/M4 study assessments from technical
  readiness. Public additionally requires the later security proofs and three
  attributable unexpected semantic titles; a positive assessment grants no
  deployment, billing or invitation authority.
- `scripts/release-report.py:276` preserves basic distinct acted app IDs while
  requiring prospective chronology, earliest visible awareness and explicit
  consistent title groups for discovery. Earlier non-action awareness fences later
  exposures; future-known testimony cannot retroactively erase an earlier valid
  action. Missing chronology/grouping remains unknown. Intent, standalone
  enjoyment/return and ambiguous legacy events do not become acted outcomes.
- The complete 72-case test source exercises meaningful missing/failed/stale,
  attribution/chronology/grouping, bool/nonfinite, unsupported-schema and CLI
  no-overwrite/private-diagnostic behavior. The author's recorded 72 passes in
  1.18 seconds and Ruff checks are scoped pure tooling evidence, not application
  acceptance. No suite was repeated for this review.
- `scripts/release-report.py:407` recomputes derived assessments, validates output
  and exclusively creates reports. Historical failed evidence is preserved.
- The complete current architecture and product documents remove the obsolete
  scorer/session/nonpersisted-profile and nonexistent SafeText/OG/CSP claims.
  Targeted reads corroborated cited OpenID verification, account-context-before-CSRF,
  session defaults/logout, recursive logging and stable export/journal boundaries.
  Implemented source capability is distinguished from final executed proof.
- The blank study preserves prospective known status, gaming opportunities,
  influence, actual actions, enjoyment/return, comparison limitations and zero or
  inconclusive results. R6c owns execution/day-14 analysis. M4 remains later work;
  no invitation/reminder is authorized by a template.
- Operator preparation correctly treats an empty browser inventory as neither a
  transport failure nor proof that human authentication is required. Genuine UI
  authentication, privacy-safe receipts, current Steam data/top-20 and logout
  remain pending; no auth bypass or real-account deletion is proposed.
- Independently checked `application-build-inputs.json` against both frozen Git
  trees and actual selected worktree bytes: 209 unique entries, exactly 163 backend
  and 46 frontend paths; no missing/extra selected paths or mode/blob/hash/size
  mismatch. Actual Docker COPY roots and ignore allowlists agree with the selection.
  Manifest SHA256 is `ac3b15b417f77d27115e48ed9883a3624ae893e5251381f89df3b7af42d06238`.
  This supports explicit component mapping, not image execution, whole-tree identity
  or relabeling an adbd image as the later Q3 source.

## Findings — one bounded correction batch

### P2 — Retain the existing specific public SSH requirements

**Closed by the scoped review of 795f4d03 below.** The following records the
original finding at 9e4771a; it is not an outstanding defect at the corrected head.

**File:** `X:/Projects/Hyperion-worktrees/release-evidence/docs/SECURITY.md:286`.

The replacement gate says only “key-only auth, chosen access controls and firewall”.
At the accepted comparison base, SECURITY.md:262 specifically required key-only
auth, a non-default port, fail2ban and UFW restricting inbound to Tailscale-assigned
interfaces; its public gate at :293 explicitly required that section's hardening.
The replacement no longer retains the specific controls anywhere in the security,
release-checklist or master-plan text. Thus an operator could satisfy the rewritten
public checkbox with a weaker configuration, despite Q3's requirement to preserve
every existing SECURITY §7 condition. The coordinator confirmed no ruling waived
these public-stage controls.

Restore the concrete future public-host requirements, or reference an equally
specific retained requirement. Mark their deployment/evidence unverified and
public-stage only; do not claim SSH/UFW/fail2ban is installed or applicable to the
current Windows loopback package. No infrastructure change is requested here.

### P3 — Large JSON integers escape the validator's error handling

**Closed by the scoped review of 795f4d03 below.** The following records the
original finding at 9e4771a; it is not an outstanding defect at the corrected head.

**File:** `X:/Projects/Hyperion-worktrees/release-evidence/scripts/release-report.py:142`
(and the CLI exception boundary at :431).

`math.isfinite(value)` converts arbitrary-size Python integers to float. A valid
JSON integer such as `10**400` in `test_totals.backend.passed` raises uncaught
`OverflowError: int too large to convert to float`, rather than returning validation
diagnostics or using the CLI's documented controlled rejection. The schema gives
integers a minimum but no maximum, and the CLI does not catch OverflowError.
No false green is produced, so this is a low-impact tooling robustness issue.

Reproduced once using only runpy, the existing complete synthetic fixture and the
existing F1 Python interpreter, with bytecode disabled; no application/SQL/provider
code or files were loaded/created. Handle integer finiteness without conversion,
or explicitly reject an intended supported bound with structured diagnostics. Add
a focused evaluator/CLI regression so schema-eligible numeric input cannot escape
the controlled result path. Merely catching at the CLI leaves evaluate_release's
direct-call behavior inconsistent.

No critical finding. No other important finding identified in the reviewed delta.

## Cannot yet verify — required evidence remains pending

These are explicit execution dependencies, not fabricated Q3 code defects or passes:
The list records the initial review boundary. The coordinator subsequently reports
Q2's final runtime receipt available; that actual receipt has not been examined in
the narrowly scoped code-fix closure below and awaits the same reviewer's evidence
closure. It is not rejected or inferred passed by this code review.

- Actual final P1 retained-history 100 GET + 100 POST HTTP acceptance. The original
  1d1ff40 measurement's storage pass and GET/POST failures remain historical; a
  corrected 30-GET preliminary pass does not close final latency acceptance.
- One final common-source Q1 backend/frontend/browser result, exact loaded source,
  totals/failures and real artifact/CI availability. No old suite certifies later code.
- Q2's final running app image/config/model/schema tuple and applicable migration,
  package/perimeter/worker/journal/recovery receipts. Manifest parity alone supplies
  none of those executions. Historical Q2 evidence retains its actual image scope.
- Genuine Steam login/callback/session/sync/profile correction/canonical decision/
  intent/logout proof; useful current private data and a dated redacted real top-20
  inspection. No human credential/MFA/captcha dependency has yet been established.
- The actual selected-ref private source bundle, included ancestry/scan/hash/ref
  manifest and new sanitized release report, followed by review of actual receipts.
- Actual M3/M4 studies and all later public conditions. Node's announced 21 October
  refresh boundary, unresolved OS advisory reachability, independent recovery/host
  limitations, absent social producer and unannotated edition corpus remain truthful.

Recorded author Gitleaks staged and literal committed-range scans were consumed
as source-scoped receipts, not rerun or represented as a new reviewer secret scan.
No private capture/config, Docker Env, raw cookies/identifiers, model audit, recovery
drill or 900-run fill was accessed/repeated by this reviewer.

## Declined to judge

- General JSON Schema support beyond the documented owned v1 subset: outside this
  stdlib validator's contract; unsupported owned-schema features must still fail closed.
- Authenticity of external proof references and comprehensive arbitrary-prose DLP:
  explicitly operator/reviewer responsibilities; the tool validates supplied structure
  and applicability assertions, not external evidence content.
- A new broad application/security review: Q3 changes no application implementation;
  cited source was checked for concrete documentation claims, while whole-branch
  integration review remains separately required.
- Real human efficacy/transfer conclusions: Q3 prepares the worksheet; R6c and later
  M4 own actual observations, and those assessments remain unassessed.
- Retired scorer import compatibility, optional legacy account-intent headers,
  ordinary admin-corrupted CORE pre-hydration, and physical whole-host/power-loss
  proof: retain the coordinator's existing retirement/maintenance/public-stage and
  recovery qualification boundaries; no new gate or waiver is inferred.

## Same-reviewer bounded closure — 795f4d03

Reviewed only `9e4771a98c0b0e6334876fbd99956c3397be716c` →
`795f4d03c5493a09119c22f091e33f696d953c24`, the four-path correction batch:
`scripts/release-report.py`, `backend/tests/test_release_report.py`,
`docs/SECURITY.md` and `q3-report.md`. This is the original review's scoped closure,
not another broad review. Actual selected HEAD matched and status was clean before
and after the focused checks.

Complete extended fix patch: 33132 bytes, SHA256
`f34f5d69cc10070e6ac2d0971e5fa2e8226e27d5ba668be42c3d2865e10c10ca`.
Independently matched immutable Git/source report SHA256
`3d86f03fd8d9266452c12be3744a50cc4774a38fa30cf0ecbc6d94a87e9075ee`
and separate post-commit C attestation SHA256
`35eece7778644bbce075f1a353a8e6a246d60bf99d110443e31b4850443a5541`.
Those source and post-commit receipt identities remain intentionally distinct.

- **P2 closed:** SECURITY §6 and the §7 checkbox now retain key-only/no-password
  SSH, a non-default SSH port, fail2ban and UFW limited to Tailscale-assigned
  interfaces. They explicitly remain unverified future public-host conditions.
  The fix makes no Windows installation/deployment claim or additional M2 gate.
- **P3 closed:** finiteness conversion is now float-only. Arbitrary-precision
  integers retain exact comparison against the existing minimum, without an
  invented maximum or CLI-only exception workaround. The four new tests exercise
  positive and negative `10**400` through the direct evaluator and real CLI,
  including exact valid round-trip and invalid controlled rejection/no output.
- **Independent focused verification:** existing F1 Python, bytecode disabled,
  `pytest --noconftest -p no:cacheprovider backend/tests/test_release_report.py -q
  --tb=short -k 'arbitrary_precision_json_integer or cli_handles_large_json_integer'`:
  **4 passed, 72 deselected in 0.41 seconds**. Only synthetic temporary test JSON
  was written, outside the checkout. No application/SQL/provider/runtime was loaded.
- Author's source report additionally records meaningful four-case RED followed
  by 76 pure passes/1.39 seconds, Ruff/format, 28 links, unchanged 209 build inputs,
  locks/manifest and diff checks. The supplied literal committed-range scan receipt
  is one commit/8903 bytes/zero findings. These remain author/producer receipts;
  no broad suite, audit or secret scan was repeated by this reviewer.

No new important issue was found in the bounded delta. Both original findings are
closed. The coordinator reports actual Q2 runtime proof available and the same Q3
owner beginning the operator phase after code freeze; this review neither executes
that phase nor assumes its result. Final P1 100+100, final common Q1, genuine Steam,
current useful data/top-20, source bundle, sanitized report and actual evidence
closure remain pending.

## Conditional implementation verdict

**Approved for implementation only at 795f4d03c5493a09119c22f091e33f696d953c24.**
No Q3 implementation finding remains. This same reviewer should close only the
actual remaining execution receipts or a subsequently authorized bounded fix;
do not commission a duplicate broad Q3 review.

Approval is conditional on the outstanding evidence above. It does not complete
Q3, establish M2/private readiness, pass M3/M4/public, or authorize distribution/
deployment. Source/app-image/report-document/test revisions retain their distinct
identities and explicit applicability mapping.
