# Offline engineering evaluation

Run from backend on the selected source and locked runtime:

```powershell
python -m hyperion.evaluation freeze --source evaluation/local/2026-10-15/manifest.json --out evaluation/local/2026-10-15/frozen-v1
python -m hyperion.evaluation run --dataset evaluation/local/2026-10-15/frozen-v1 --policies familiar-only,legacy,evidence-v1 --out evaluation/local/2026-10-15/comparison-v1
```

Both commands use files and the real pure R1 builder/canonical R3 generator only.
They open no database, provider or encoder runtime. A frozen CandidateRepository
matches production SQL storage predicates, ordering and paging; production channel,
affinity, policy, score, diversity and reason code is shared. Historical vectors
retain missing provenance and cannot become verified by being frozen.

The completed original schema0009 manifest, every listed hash/size/count, source
revision and full catalog identity are checked. Outputs must be new direct children
of the dated source directory, receive the existing private ACL policy and remain
under the repository's evaluation/local ignore rule. Original payloads are never
rewritten. A failed command may leave partial protected output; it never has a
completed manifest. Preserve failures; choose a distinct derived version to retry.

`dataset.json` is the supported Pydantic FrozenInputs representation; its manifest
binds source files, consent/scope, original profile reference, empty legacy snapshot
IDs, versions/split metadata, assumptions and dataset hash. The actual R1 snapshot
is derived from captured rows, not copied from the legacy profile. Original missing
catalog identities stay in owned-title and playtime coverage denominators. Imported
history membership is an explicit projection; successful-source freshness is unknown.

Title annotations use `title_groups=[{"group_id":"synthetic-edition-group",
"app_ids":[101,102]}]`; each positive app ID belongs to at most one named group.
`split_events` rejects duplicate events and a run/item appearing across chronological
splits. `StudyOutcome` requires visible exposure, prospective awareness and later
action ordering; actual acted-unexpected counts additionally require attribution,
unknown-before-action status and started_reported/bought_reported. Intention,
wishlist/store interaction and imported ownership/playtime remain separate evidence.

Recorded legacy/familiar comparator order is reused under its original scope.
Decision items are scope-projected by frozen ownership; the familiar comparator
does not supply a library arm. No cleaned legacy adapter is rerun as the baseline.

Five versioned input/context interventions progressively retain lifetime, recent,
positive declared interests, full soft preferences/state, and balanced exploration.
Every arm retains hard scope/exclusion/dislike/dismissal safety. Canonical missing
channel fallback redistributes quotas, so these are not isolated channel ablations.
Original unknown freshness and unverified vectors can make recent arms identical.
Per-arm inputs/outputs have hashes, counts, lineage/claim/preference/state audits and
matched-scope overlap; elapsed diagnostics are observations, never seed/score inputs.

No relevance/outcome labels means precision/NDCG/recall/minority-interest annotation
metrics and efficacy are explicitly unassessed. The metric API accepts real relevance
labels separately and reports their coverage; unlabelled titles are never negatives.
Wilson intervals describe eligible reported titles only, not causal superiority.
Offline timings do not certify SQL or HTTP performance. A7 physical900/HTTP gates
use one separately guarded disposable fixture and declared runtime; Q1/Q2/Q3 and
prospective human study acceptance remain separate.
