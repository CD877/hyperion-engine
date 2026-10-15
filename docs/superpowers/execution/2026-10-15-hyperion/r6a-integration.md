# R6a private baseline integration verification

Date: 15 October 2026. Owner: review_integrate_setup. Status: COMPLETE — reviewed code, completed baseline and restricted transfer verified. [Independent review](r6a-review.md): spec PASS, task quality Approved, no important finding. [Capture report](r6a-report.md) retains original test and capture evidence. Parent independently verified the source manifest/payloads before this delegated transfer.

## Integrated identity

| Reviewed source commit | Integrated commit |
|---|---|
| dc866229e9698cc6f5acc8b5a5812dfc55d99d4e | 4aeb2e0aea2267da538b83a67aad75da39211281 |
| f8091a8f42ae5cb716c13dbd05c7ee22771718f5 | 6d676b114b85245d02266e58bb97d28a0f1bad0a |

Both cherry-picks applied without conflict; D0 commits were already integrated and were not duplicated. Fresh diff comparison confirms exporter code, evaluation schema/example and tests match the reviewed implementation exactly. Already passing tests were not rerun without a merge-risk discrepancy. Fresh whitespace comparison reports only reviewed trailing blank EOF lines in evaluation/README.md and r6a-report.md; these two Q3-owned documentation-formatting qualifications are retained rather than claiming a whitespace-clean R6a range.

## Private transfer evidence

- Source: X:\Projects\Hyperion-worktrees\baseline-export\backend\evaluation\local\2026-10-15. Destination: the exact same relative path under X:\Projects\Hyperion-worktrees\private-release. Source worktree and artifacts remain preserved; no archival or source database operation occurred.
- The destination was the empty P0-reserved ordinary directory. Verified its resolved exact path, zero entries and no link, then removed it nonrecursively. Confirmed absence, recreated it, disabled ACL inheritance and installed exactly two FullControl allow rules for the current account and SYSTEM before any private file write.
- Checked the source private directory and all 22 source artifacts against that same two-principal policy. Checked the protected destination directory before copy and all 22 copied artifacts immediately after each write and again after the transfer; no broader principal, denial rule or extra rule was present. Files inherit only the protected private-directory rules.
- Independently recomputed every one of the 21 source payload SHA-256 hashes and byte sizes against manifest records, then recomputed all 21 destination hashes and byte sizes after copying. All match; total payload bytes: 118116017. Exactly 22 ordinary artifacts are present including the completed manifest, with no partial manifest or extra artifact.
- Source and destination completed manifest SHA-256 both equal 1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f. Manifest status complete, schema0009, original product SHA 94e5559f1c0a45e275d0f92435c24511aa4da71a, exporter SHA dc866229e9698cc6f5acc8b5a5812dfc55d99d4e and verified private-access metadata were checked. The saved exporter file hash matches the actual reviewed source exporter file.
- Canonical destination manifest passes git check-ignore; git ls-files and untracked-inclusive status for the private directory return no entries. Private artifacts remain ignored and untracked. Only aggregate evidence appears in this report; no raw library, subject identity, credential or private payload was printed or committed.

## Accepted baseline and barrier

The preserved baseline contains 19,219 catalog games and 121 owned titles. Supported catalog/vector coverage is 111/121 (91.7355%); playtime-weighted coverage is 96.8767%. Ten missing owned identities/support remain unknown, validating amendment A6 admission work; no existing-vector provenance is fabricated. These aggregates preserve the recorded capture evidence and do not imply recommendation quality or human efficacy.

R6a is complete after independent code review and manifest/transfer verification. The baseline barrier is CLEARED for authorized isolated product development and migrations. Live migration or sync remains an explicit deliberate command under its owning task; no task may silently change the selected checkout/database target. M0 still awaits reviewed D1a/R2a producer contracts. Unavailable gitleaks remains Q3-owned; the two known baseline failures remain D1b/Q1-owned. R6b replay and human-use gates are later tasks.
