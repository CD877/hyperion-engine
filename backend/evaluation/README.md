# Frozen schema0009 baseline

`export_baseline.py` captures the original product engine at
`94e5559f1c0a45e275d0f92435c24511aa4da71a`. It refuses product-source drift
and any Alembic revision other than exactly `0009`. Documentation/test-only
commits may differ: original source SHA, selected checkout HEAD, exporter
commit and exporter file hash are recorded separately.

Run the exporter from the selected baseline task worktree backend with the
original checkout’s existing authorized configuration loaded into process environment. Pass
environment **names**, never DSNs or account IDs, on the command line:

```powershell
python evaluation/export_baseline.py --read-dsn-env HYPERION_BASELINE_READ_DSN --subject-env HYPERION_BASELINE_SUBJECT --out evaluation/local/2026-10-15
```

Use the existing project Python environment. The script never migrates, seeds,
syncs, constructs an application sessionmaker, or calls a provider. All baseline
queries and original engine reads share a single connection and repeatable-read
READ ONLY transaction. The CLI verifies the dated directory is Git-ignored, sets
and checks private access (current account + SYSTEM protected DACL on Windows,
0700 on Unix), and requires an empty destination. An available SELECT-only role
is additional protection; an existing authorized DSN is sufficient.

The allowlisted projection exports every catalog row in app-ID pages of 1000,
including null embeddings, and only the selected subject's library, unlocks,
snapshots, exclusions, legacy feedback and safe platform timestamps. Relevant
public achievement percentages are scoped to owned/unlocked Steam games.
Credential/account binding fields and unneeded exclusion/feedback free text are
omitted. Account keys become `subject-1`; IDs embedded in text are aliased.

The original profile, freshly computed snapshot IDF map, hardcoded preference
declaration and origin, exact observed scorer inputs and pre-normalization
scores, top 20 recommendations for all three modes and decision report sections
are frozen. Scorer wrappers only copy observations and restore all original
functions/cache afterward. Supported `now` arguments use the snapshot timestamp;
original profile/retrieval clocks remain unchanged and their observed time
window/profile timestamps are recorded. No claim of bit-identical clock replay
is made. The familiar-only comparator ranks the complete eligible snapshot
universe by lifetime-centroid cosine, with app-ID tie breaks and no MMR,
behavioral or preference adjustment.

`coverage.json` measures owned-title and playtime-weighted catalog/vector
coverage, missing-owned counts, and null fractions for empty denominators.
Missing support is explicitly unknown. These historical vectors have no newly
invented provenance stamp. The manifest contains row counts, column projections,
exact byte hashes, policy versions and privacy/deletion scope. It is written
**last** after the read-only transaction succeeds; interrupted directories have
no completed manifest and cannot release the migration/ranking barrier.

Do not overwrite an existing capture or reuse a partial directory. Investigate
a failure and preserve its evidence privately; remove/archive a partial capture
only deliberately. Raw artifacts stay under the ignored dated directory. Delete
the complete directory and derived exports after 90 days or on account erasure.
Commit only code, synthetic fixtures/schema/examples and aggregate reports.
Human efficacy gates and later R6b replay remain separate work.

SQL tests require the shared D0 disposable PostgreSQL boundary and schema0009:

```powershell
python -m pytest tests/evaluation/test_export_baseline.py -q
```

Use the D0 runbook to provision its unique Compose project, non-live port, named
test database and sentinel environment. Missing or broken infrastructure fails
setup; tests do not skip or fall back to the live database.

