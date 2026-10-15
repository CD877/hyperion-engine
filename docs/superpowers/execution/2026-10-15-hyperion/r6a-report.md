# R6a baseline export report

Status: real schema 0009 baseline captured and locally verified; exporter code
committed and focused SQL proof passed. Independent review/integration is owned
by the parent. Only the parent updates the execution ledger/barrier.

## Checkout and provenance

- Task worktree: X:\Projects\Hyperion-worktrees\baseline-export
- Branch: codex/hyperion-baseline-export
- Task base: 0d10430934803a3e598af1ad914444228ad190dc
- Product baseline: 94e5559f1c0a45e275d0f92435c24511aa4da71a
- Reviewed D0 adoption: f01f391, 0169fbb, 7b4ee4f (exact source commits
  d2cf3b4, b092486, 06bdffb in order).
- Exporter code commit: dc866229e9698cc6f5acc8b5a5812dfc55d99d4e.
- Only owned exporter/test/readme/synthetic manifests/.gitignore paths committed.
- Original X:\Projects\Hyperion product files and validation-log.md untouched.

## Implementation and boundaries

Standalone schema 0009 exporter, fixed table/column projections, full app-ID
catalog pages of 1000 including null vectors, selected-subject-only library,
unlocks, snapshots, exclusions, feedback, safe platform timestamps and relevant
achievement percentages. Auth payloads/external account IDs/token expiry and
unnecessary free-text notes are omitted. All account keys/text IDs are aliased.

A single repeatable-read READ ONLY transaction supplies every baseline SELECT
and original AsyncSession. Exact schema revision is checked; table allowlist
blocks unrelated SELECTs and application writes. Original source drift is
refused. IDF is recomputed from this snapshot; observer wrappers copy actual
legacy scorer inputs/results and exact owned/abandoned pool state before
normalization. All three mode top 20/report outputs and a complete eligible
familiar-only centroid comparator are captured. Original clocks remain intact;
supported now arguments are pinned and actual profile timestamps/window recorded.

The private directory is Git-ignored and its protected Windows DACL is verified
before any history write (current account + SYSTEM only). Completed manifest is
written last after transaction success. Hashes, counts, source/exporter SHAs,
profile file, no-future snapshot IDs, policy configuration and 90-day/account
erasure deletion scope are recorded. Full owned-title/playtime coverage and
missing support are measured; missing support remains unknown.

## Verification

Initial test-first run: 5 failed because exporter was absent.
A synthetic real Windows ACL test reproduced module-autoload failure; replaced
PowerShell Get-Acl/Set-Acl dependency with native .NET ACL operations. Regression
then passed before any real capture.

Reviewed D0 schema 0009 disposable database provisioned with unique generated
identity/loopback non-live ports; no source DB used for SQL fixtures.
Focused command (backend cwd, shared guarded environment):
`python -m pytest tests/evaluation/test_export_baseline.py -q --tb=short`
Result: **10 passed in 5.75s**, zero skips/errors. Exact project teardown passed.

SQL evidence covers 1008 catalog rows crossing page boundary, outside-pool/null
embedding/minority-interest retention, selected-only rows and credential omission,
all modes/report, complete familiar comparator, exact manifest file hashes,
one physical connection for every baseline query, actual Postgres INSERT
rejection in read-only transaction, newer-schema refusal and interrupted capture
without completed manifest.

One whole backend run in a second fresh guarded disposable target:
`python -m pytest -q --tb=short`
Result: **492 passed, 2 failed in 25.78s**, zero skips/errors.
Both failures match existing baseline:
- tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]
- tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous

No unrelated fixes attempted. Exact generated test project teardown passed.
Owned Ruff check, Ruff format --check (2 files), and git diff --check pass.
Commit hook warned gitleaks unavailable; no scanner-pass claim.

## Completed live capture and artifact verification

Direct checks passed without exposing configuration: original authorized .env
present, asyncpg DSN, loopback 5432, expected source database, positive subject,
absent canonical dated output. Configuration loaded only into process environment;
CLI receives environment variable names, no secret literals.

Capture command exited zero and printed only completion/hash/aggregate counts.
Private manifest:
X:\Projects\Hyperion-worktrees\baseline-export\backend\evaluation\local\2026-10-15\manifest.json

- Manifest SHA-256:
  1d1f5cb68383e0fbbde62d1def9a2ca953abfe831eac84a7580125f810b5001f
- Snapshot as_of: 2026-10-15T20:43:15.659898+00:00.
- Schema: exactly 0009. Original product source SHA and actual exporter code SHA
  match the recorded commits above; actual exporter file hash independently
  matches the saved manifest.
- All 21 recorded file hashes, byte sizes and row counts independently verified.
  Manifest is the 22nd artifact, completed status is present, no manifest.partial.
- Saved directory and every artifact read-checked against protected parent DACL:
  current account and SYSTEM only, exactly two allow rules, no broad principal.
- Canonical dated path passes git check-ignore; git ls-files for private path
  returns empty. Only this aggregate report was untracked after capture.
- Actual account identifier and known configured provider/session/CSRF secrets
  were searched in every artifact without printing values; absent.
- Subject-bearing tables contain only subject-1. Platform projection contains
  only subject/platform/created_at/updated_at. No auth/session payload table was
  queried/exported.

Aggregate rows:
| Artifact | Rows |
| --- | ---: |
| Full catalog | 19,219 |
| Owned games | 121 |
| Player unlocks | 2,833 |
| Playtime snapshots | 242 |
| Relevant achievement percentages | 2,833 |
| Exclusions | 0 |
| Legacy feedback | 0 |
| Platform identities | 0 |

Catalog null vectors: 0. Owned catalog/embedding coverage: 111 of 121 titles
(91.7355%); playtime-weighted coverage 96.8767% for both. Missing owned catalog
identities/vectors: 10. Private coverage.json retains aggregate minutes and precise
fractions; these historical missing identities remain unknown. No provenance was
invented for existing vectors. Zero persisted feedback is preserved as zero and
does not satisfy a human outcome gate.

All similar/playstyle/mood recommendation files contain 20 picks. Decision report
item totals: similar 43, playstyle 45, mood 50 (section cap 20). Each mode has one
observed recommendation scoring call and two decision-pool scoring calls.
The familiar-only comparator includes all 19,108 eligible unowned candidates.

Live capture and verification did not migrate, seed, sync, write database state,
or call external providers. Original configuration was read only into process
environment. Original product code and untracked validation-log.md were never
edited. Both disposable SQL projects created for verification were torn down
with the reviewed exact-project helper.

No provider calls, migrations, sync, source data mutations or Git private captures.
Parent performs fresh code review/integration and barrier release only after the
completed manifest is independently verified. Later R6b replay and human study
are outside this deliverable; no quality/superiority claim.

