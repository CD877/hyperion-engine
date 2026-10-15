# R1 combined specification and quality review

Verdict: **Important finding — correction required before R1 acceptance.** No Critical findings. One Important finding; no additional Minor findings.

## Reviewed identity and scope

- Selected checkout: `X:/Projects/Hyperion-worktrees/evidence-profile`, branch `codex/hyperion-evidence-profile`.
- Exact base: `236e6c3339b59a79de40a82456df12bf041b20bf`.
- Final reviewed HEAD: `a381892a664ae87880d7725aa5d9a95b6c1d5d04`; implementation commit: `aaf24f631698cd15fe4b74873e7df5af8b673119`.
- Worktree was clean before and after review. No source, index, HEAD, database, provider, or private-data changes were made. This report is written only in the coordinator C checkout.
- Read the R1 brief, selected-checkout execution amendments and R1 report, current coordinator seam decisions, exact base-to-HEAD implementation/test/config diffs in bounded passes, and relevant actual consumers and accepted producer contracts. This is one fresh combined R1 review, not a review of the whole execution plan.

## Important finding

### I1 / P2 — Preserve JSON serialization in the existing profile CLI

**Changed location:** `backend/src/hyperion/profile/models.py:56`.

**Affected consumer:** `backend/src/hyperion/profile/__main__.py:38` and `:42`.

Freezing `genre_fingerprint` changes it from a normal dict to `MappingProxyType`. The existing `python -m hyperion.profile compute` command puts that object directly into its output mapping and calls standard-library `json.dumps`. Standard JSON encoding cannot serialize a mapping proxy, so every otherwise successful profile computation now fails while printing its output, including an empty fingerprint. The tuple conversions do not cause this failure; the read-only mapping does. This is an introduced compatibility regression within the explicitly permitted narrow mechanical caller adaptations.

**Read-only reproduction:** Using the selected task-local Python with explicitly selected R1 `PYTHONPATH`, construct `PlayerProfile(1, datetime(2026, 10, 15, tzinfo=UTC))`, then evaluate `json.dumps({"genre_fingerprint": profile.genre_fingerprint})`. Observed type: `mappingproxy`; observed failure: `TypeError: Object of type mappingproxy is not JSON serializable`. This uses synthetic data and no database, model, or provider. The CLI source has the identical direct encoding boundary.

**Required fix:** Adapt the CLI output to the documented supported transport boundary, for example obtain JSON-compatible values through `TypeAdapter(PlayerProfile).dump_python(..., mode="json", warnings="error")` and select its existing output fields, or explicitly copy the scalar fingerprint into a plain dict at this one boundary. Keep the captured profile deeply immutable. Add a focused synthetic CLI-output serialization regression; no SQL rerun is needed to establish this fix.

## Specification and quality assessment otherwise

- The primary builder takes explicit timezone-aware `as_of`, declared inputs, expected encoder identity and current membership, normalizes `as_of` to UTC, publishes `evidence-v1` with `BUILDER_VERSION="evidence-v1.0.0"`, and retains a legacy wrapper. Schema-less hydrated payloads remain `legacy-v0`.
- New builder observations use exact unlock spans, with invalid/naive/epoch/future/duplicate events rejected; no session floor/tail, enjoyment, difficulty, completion or confidence is manufactured from those spans. Missing burst history, denominators and measured duration remain unknown in the public evidence projection.
- Current membership controls current library counts and engagement denominator independently of retained positive play history. Missing current-member playtime keeps the ratio unknown. Achievement-only history is included when querying global percentages.
- Sources retain separate bounded lifetime/recent weights and immutable public feature references. The affinity projection removes only `not_for_me` positive support and citations, keeps supported neighbors, and represents independent positive declarations. Captured observations remain unchanged.
- All supported played titles supply tag evidence, including the eleventh-title regression. Vectors enter affinity only through the shared canonical-input/encoder verification predicate; missing/stale provenance falls back to tags. No duplicate hashing or private fields were added to the public feature contract.
- `PlayerProfile` sequence fields and fingerprints are defensively captured; anchors are frozen and their sequence fields are copied. The supported Pydantic profile/result JSON hydration path is covered. The public evidence projection explicitly allowlists fields, omits private spans/vectors/weights and is tested against the committed synthetic fixture.
- Existing scorer/decision/engine edits are sequence/list compatibility changes; test rewrites replace mutation-based fixture construction with real constructors while retaining legacy scorer assertions. No R3 policy activation was found.
- Independently compared lockfiles with TOML parsing: all **116** prior package versions remain unchanged; the sole new package is **tzdata 2026.5**. The recorded actual Windows/package-backed Europe/London DST test is meaningful and covers graceful unknown/unavailable timezone handling.

## Verification evidence and limits

Reused the supplied final bounded verification evidence: **299 passed plus one unchanged-route setup error (WinError 10055)**, then **1 passed** for the isolated affected test. Earlier 299-test runs passed twice. Recorded mypy (101 source files), focused Ruff/format checks, lock checks and secret scans passed. These are the author's/controller's execution records, not independently rerun suite results in this review. The independent CLI serialization probe above fails and exposes a consumer omitted by that suite.

No broad or speculative SQL run was performed. The reviewed code and existing guarded SQL tests did not reveal a concrete unresolved database risk requiring a fresh D0 target. The isolated recovery test does not turn the final aggregate run green. Host resource reliability remains an **open Q1 gate**, with no root-cause attribution made here.

## Declined-to-judge boundaries

- **R3/R4 scoring, retrieval policy and narration acceptance:** not R1 ownership. Legacy numeric fields remain for old snapshots, and older consumers can still read them; this review does not certify global removal of fabricated scoring/copy until those lanes integrate.
- **D1b snapshot/cache/service/worker/HTTP integration:** excluded from this task. The existing profile HTTP route still publishes its legacy shape, and the frozen private API fixture marks the profile seam pending R1/D1b. Snapshot invalidation, builder-call counts across preference/state changes, retained-feature persistence and runtime encoder identity must be verified by D1b integration; pure facet-invariance coverage is not that end-to-end proof.
- **Frozen leaf/producer schema correctness:** accepted contracts were read only to verify R1 use; unrelated producer designs were not re-reviewed. Raw unverified catalog vectors can be retained as provenance-bearing public feature values, but were not accepted into R1 affinity without shared verification.
- **Public model/artifact preparation, license packaging, offline runtime loading and operational timezone-data policy:** Q2/runtime owners; R1 adds no model download or network load. This review accepts the narrow approved tzdata exception and does not claim deployment reproducibility beyond the supplied evidence.
- **Recommendation quality, enjoyment, efficacy, market outcomes and performance/storage budgets:** cannot be established by this pure profile diff or its code suite.
- **Host-wide socket/resource exhaustion and full-release readiness:** Q1 and later integration gates remain open. No live fallback, services, migrations or provider work was attempted.

The CLI finding needs a narrow R1 compatibility correction and focused confirmation. Everything above is scoped to the reviewed immutable final HEAD; it is not a release approval.

## Scoped I1 closure — 15 October 2026

**Closure verdict: PASS.** I1/P2 is addressed; no remaining finding from this review. The original verdict above records the pre-correction state and is superseded by this closure for the corrected code only.

- Reviewed exact bounded delta from `a381892a664ae87880d7725aa5d9a95b6c1d5d04` through corrected code `dacdc131fe93d28c8d8948ed9e72063966fa78d2` to report-only HEAD `9c22c08fff9c6719028f2a6f212b2440a52513d3` in the same selected worktree.
- The sole product edit changes the CLI output value to `dict(profile.genre_fingerprint)`. This copies the scalar mapping at the JSON boundary, preserves existing CLI fields/values and leaves the immutable captured profile unchanged. It directly removes the reproduced mapping-proxy encoding failure without introducing an issue in this bounded delta.
- The new regression calls the actual async CLI compute/print function with mocked database/builder/disposal boundaries and both empty and populated synthetic fingerprints. It checks the complete decoded output, builder/disposal calls and continued mutation rejection by the original fingerprint.
- Independent focused confirmation, task-local Python with selected source `PYTHONPATH`, bytecode disabled and pytest cache disabled: `python -B -m pytest tests/profile/test_cli.py -q -p no:cacheprovider` -> **2 passed in 0.03s**. No SQL instance or provider/model operation was used. The author additionally records RED for both cases, **92 passed** for pure profile tests and passing affected Ruff/format/secret scans; these broader correction checks were reused rather than repeated.
- Worktree remained clean at `9c22c08fff9c6719028f2a6f212b2440a52513d3`; no source, index or HEAD change was made by the reviewer. Only this coordinator report was appended.

This closes the sole Important finding and does not reopen the prior full review. All previously recorded declined-to-judge boundaries remain: D1b real service/cache adoption, R3/R4 policy integration and Q1 host reliability are not certified here. The earlier final aggregate setup failure remains recorded and has not been relabeled green. D1b may identify the accepted R1 implementation as code commit `dacdc131fe93d28c8d8948ed9e72063966fa78d2`, with report HEAD `9c22c08fff9c6719028f2a6f212b2440a52513d3`.
