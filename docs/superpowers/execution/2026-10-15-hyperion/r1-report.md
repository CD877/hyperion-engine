# R1 evidence profile implementation report

Status: implementation ready for independent review; no integration or private-release policy acceptance claimed.

- Selected checkout: `X:/Projects/Hyperion-worktrees/evidence-profile`, branch `codex/hyperion-evidence-profile`.
- Exact base: `236e6c3339b59a79de40a82456df12bf041b20bf` (reviewed D1a/R2a producer integration).
- Verified implementation HEAD: `aaf24f631698cd15fe4b74873e7df5af8b673119`. The child report-only commit is identified in the controller handoff.
- Semantic `BUILDER_VERSION = "evidence-v1.0.0"`; new observed profile schema `evidence-v1`.
- Product changes stay in the selected checkout. No provider/model calls, original source changes, live database changes, services/routes/catalog-writer changes, baseline rewrite, helpers, or policy activation occurred.

## Computation and immutable boundaries

Primary seam (unchanged from the coordinator ruling):

```python
async def build_evidence_profile(
    session: AsyncSession, steam_id: int, *, as_of: datetime,
    declared_inputs: PreferencesOut, expected_encoder_version: str | None,
    current_owned_app_ids: frozenset[int] | None,
) -> ProfileBuildResult
```

`ProfileBuildResult` returns `profile`, `source_contributions`, and `public_features`. The pure `build_profile_from_data` core consumes captured ORM rows without I/O; the async primary function only loads rows and the existing IDF map. `build_profile` remains a PlayerProfile-returning compatibility wrapper with neutral declarations, unknown membership/encoder and wall-clock `as_of`; durable/current callers must use the explicit primary seam.

`PlayerProfile` is frozen. Vectors, distributions, evidence and anchors are defensively copied to tuples; the fingerprint is copied with the reviewed `ImmutableMapping` boundary. `EvidenceRef.detail` uses the reviewed recursively immutable producer mapping. Full result and profile roundtrip tests prove the supported serializer and frozen nested evidence/anchors. Preserve one profile interface; old consumers receive fresh lists only at their legacy vector call boundaries. The `_cosine` annotation accepts Sequence; its math and policy are unchanged. Old test fixtures use the real constructor and dataclasses.replace instead of bypassing construction and assigning fields.

Hydrate and serialize with the existing Pydantic adapter, never `asdict`/`deepcopy`:

```python
adapter = TypeAdapter(PlayerProfile)
payload = adapter.dump_python(profile, mode="json", warnings="error")
restored = adapter.validate_python(payload)
# TypeAdapter(ProfileBuildResult) also roundtrips its entire captured value.
```

A legacy payload missing schema metadata defaults to `legacy-v0`; only the new builder explicitly publishes `evidence-v1`. D1b must rebuild old cache payloads, not silently certify old numeric traits as current evidence. Deprecated numeric slots remain readable/inert for compatibility; this task does not remove R3/R4-owned old scorer/narrator policy consumption.

Same-game three-hour grouping yields observed unlock bursts and exact first-to-last spans. No floor/tail, measured duration, velocity, difficulty preference or achievement-gap abandonment is inferred. Invalid/naive/epoch/future/duplicate timestamps are excluded and counted. Empty unlock history stays publicly unknown. Raw observed minutes and spans remain private evidence; public projection uses an explicit allowlist. Imported achievement ratios label their known imported-entry denominator, with global coverage unknown. Rarity reports matched global percentages, with recorded provider observation dates. Current membership alone supplies current library counts and the engagement denominator; missing member playtime leaves the ratio unknown. Retained play history independently supports interests.

All positive-playtime supported titles contribute, ordered by app ID. Lifetime and recent source weights are separately `log1p(minutes)`; the shared immutable public feature hash resolves each source. Raw minutes remain private evidence. The lifetime centroid, up to eight distinctive tag-group anchors, and one recent anchor use those bounded weights; IDF affects tag selection only. Vector support requires the shared `is_embedding_verified` check against the supplied encoder identity. Unknown/missing/stale provenance keeps tags available and vectors unavailable; no identity or hash logic is copied.

## Current affinity and public projection handoff

```python
project_affinity(source_contributions, public_features_by_hash, *,
                 game_states, preferences, expected_encoder_version,
                 tag_idf=None) -> AffinityProjection
profile_evidence_out(profile, profile_version, *, affinity=None) -> dict[str, object]
```

The immutable affinity result contains `supporting_app_ids`, lifetime/recent embeddings, fingerprint, anchors and source evidence. Only `not_for_me` removes positive support and citations. Excluded/completed/paused/played_elsewhere states do not infer dislike; removing a rejected member preserves mixed-source neighbors and independent explicit interests. Missing or mismatched feature references fail closed.

The two-argument evidence projection represents captured observed interests. Supply current `affinity=` at read/rank time to expose corrected current interests and explicit preference interests while leaving every captured observation unchanged. Facet weights/preferences revision are never baked into the observed builder output; only timezone, typical_available_minutes and declared_input_revision are consumed as declaration inputs. The synthetic producer fixture is `docs/contracts/fixtures/evidence-v1.json`; its test compares the real builder/projection output, keys and values against that exact file. D1b/U2 must reuse it for `private-api-v1.json.profile.evidence` and UI tests.

D1b retains ownership of snapshot/feature persistence, current membership loading, account fences, observation-version invalidation and builder-call-count service tests. It also owns version-aware IDF cache invalidation. R3/R4 must consume the current projection and remove old fabricated scoring/explanation paths before global acceptance; R1 alone claims no recommendation improvement.

## Runtime prerequisite

Windows locked Python lacked IANA timezone data. Per the coordinator ruling, added only first-party runtime data `tzdata==2026.5` to backend pyproject/uv.lock. A programmatic TOML comparison preserved all 116 existing package/source/version resolutions; only tzdata was added (117 total). The wheel hash in the lock is `b683bd1b6659ddcd810ff02ad09ba821d4bf1065072805063eb35c49617905ac`. `uv lock --check` passed.

Commands from this task backend:

```powershell
uv lock --python 'X:/Projects/Hyperion/backend/.venv/Scripts/python.exe'
uv venv .venv --python 'X:/Projects/Hyperion/backend/.venv/Scripts/python.exe'
uv pip install --python '.venv/Scripts/python.exe' --no-deps 'tzdata==2026.5'
```

The task-local environment installs tzdata only. Existing locked dependencies are read from the original environment without modifying it. Every test command explicitly sets:

```powershell
$env:PYTHONPATH='X:\Projects\Hyperion-worktrees\evidence-profile\backend\src;X:\Projects\Hyperion-worktrees\evidence-profile\backend;X:\Projects\Hyperion\backend\.venv\Lib\site-packages'
& '.venv/Scripts/python.exe' -c "import hyperion,tzdata; print(hyperion.__file__); print(tzdata.__version__)"
```

Observed module path was this task's `backend/src/hyperion/__init__.py`; tzdata version was 2026.5. The DST regression forces an empty system TZPATH and restores it afterward, proving real installed-package Europe/London conversion across the March 2026 clock change. Unknown timezone omits local claims; invalid/unavailable timezone data emits UTC counts plus an explicit unknown local-distribution observation. No synthetic-only timezone pass or invented fixed offset remains.

## Verification, including actual limitations

RED was observed before implementation: missing evidence module (collection error); old zero-denominator/inference helpers; missing member playtime being treated as zero; missing private spans; no-data burst count wrongly zero; current explicit-interest projection absent; discarded recorded observation dates; and schema-less old payloads silently becoming evidence-v1. Each reproduced regression passed after its bounded correction. An actual guarded SQL RED reproduced missing global percentages for achievement-only history outside OwnedGame IDs; the loader now includes achieved source IDs and the SQL test passes.

All commands below used this checkout's source and the task-local Python. Tests use no provider calls.

- Initial `-m pytest tests/profile/test_evidence.py -q`: expected missing-module RED; final focused evidence file: 20 tests in the final bounded suite.
- `-m pytest tests/profile tests/recommender tests/narrator tests/decision -q`: preceding 295-test and 299-test revisions passed; all dedicated generated Docker projects were removed. The latest bounded 300-test run on the final source produced **299 passed, 1 setup error in 12.10s**, not a green aggregate suite.
- The one final setup error was unchanged `tests/decision/test_routes.py::test_decision_report_response_shape_includes_required_fields`: `account_generations -> db.flush -> NullPool connection -> asyncpg -> Windows Proactor BindLocal`, which returned `OSError [WinError 10055]` (insufficient socket buffer/queue space) before executing the test. No assertion failed, and no SQL test was skipped.
- Focused unchanged affected-test recovery in a fresh guarded project: `-m pytest tests/decision/test_routes.py::test_decision_report_response_shape_includes_required_fields -q` -> **1 passed in 2.15s**. This establishes recovery, not a retrospectively green 300-test run. No further broad suite rerun was made.
- Bounded disposal inspection: `open_test_engine` uses NullPool and awaits engine.dispose() in finally; account/session/transaction/client fixtures use async context managers; FakeRedis closes explicitly. The failing account fixture precedes the HTTP client. R1 creates no engines or retained clients. Its pytest process exited and each generated SQL project was fully torn down. This does not establish the host-wide resource-exhaustion root cause or prove absence of all unrelated leaks.
- Coordinator host aggregate snapshot after failure: TCP dynamic range49152+16384; Listen50, Established239, CloseWait314, TimeWait1555, Bound548. Most CloseWait/Bound entries belonged to Codex; two Python processes had approximately227/181 handles. This is diagnostic context, not a cause attribution; Q1 retains the reproducible infrastructure limitation.
- Initial broad HTTP test execution without generated test sentinel failed closed in five setup guards; then actual guarded reruns executed those tests. Guard failures were never skipped or reported as product passes.
- `-m mypy src/hyperion --no-incremental` -> success,101 source files; final incremental `-m mypy src/hyperion` -> success,101 source files.
- Focused `-m ruff check` on profile and changed compatibility/test files -> all checks passed. `-m ruff format --check` on the same25 files -> already formatted. `git diff --check` -> clean (Git emitted only existing CRLF-normalization advisories).
- Checksum-verified Gitleaks8.30.1 executable SHA256 `17157e2ee8b76fc8b1d8bee607a250e34b8a8023c8bc81822d4b5ee4d78fcb7c`: `git -c core.bare=false diff --cached --binary | gitleaks stdin --redact=100 --no-banner --no-color` -> zero findings for the full staged implementation and final correction. The initial commit hook warned that gitleaks was absent from PATH, despite the successful explicit scan; the final amendment set process-only PATH and its hook scan also passed. No global tool installation or new allowlist was used.

Guarded SQL commands were executed through `C:/Program Files/Git/bin/bash.exe`, using the owning D0 helpers:

```bash
set -euo pipefail
root=/x/Projects/Hyperion-worktrees/evidence-profile
test_env="$(bash "$root/scripts/test-data-up.sh")"
trap 'bash "$root/scripts/test-data-down.sh" "$test_env"' EXIT
source "$test_env"
export HYPERION_TEST_MIGRATION_TARGET=head
export PYTHONPATH='X:\Projects\Hyperion-worktrees\evidence-profile\backend\src;X:\Projects\Hyperion-worktrees\evidence-profile\backend;X:\Projects\Hyperion\backend\.venv\Lib\site-packages'
cd "$root/backend"
.venv/Scripts/python.exe -m pytest tests/profile tests/recommender tests/narrator tests/decision -q
```

Final bounded project `hyperion-test-9252fb25d91a`, focused recovery `hyperion-test-5b99ceaedb44`, and earlier projects1d513efcc14f/83bd51cacec1/98b41a3baacd/ef9b18debf19 were removed by their exact generated identity. The migration target was current head0012; no live instance or sibling task environment was reused. Environment files/credentials and raw private evaluation data were not committed or printed.

Final review: scoped author self-review, with the above reproduced fixes; controller independent review remains required. No deferred product minor was introduced. Known external acceptance remains D1b service/cache integration, R3/R4 policy integration and Q1 infrastructure investigation; there is no claim that the final aggregate suite was entirely green or that product recommendation quality improved.

## Independent review correction — I1/P2 profile CLI JSON compatibility

- Exact correction base: `a381892a664ae87880d7725aa5d9a95b6c1d5d04` in the same selected worktree. Exact corrected code HEAD: `dacdc131fe93d28c8d8948ed9e72063966fa78d2`; this appended report is a documentation-only child, identified in the controller handoff.
- Reviewed finding: `profile/__main__.py` inserted the immutable fingerprint mapping directly into standard-library JSON output. A mapping proxy is not JSON serializable. No other actionable review finding was supplied, and no other product behavior was changed.
- Bounded correction: copy `dict(profile.genre_fingerprint)` only at the existing CLI output boundary. Captured `PlayerProfile` stays deeply immutable; existing CLI fields and values stay unchanged.
- Meaningful synthetic regression in `tests/profile/test_cli.py` calls the actual async CLI compute/print function using an injected synthetic profile and mocked session/builder/disposal boundaries. Both empty and populated fingerprints must print parseable JSON with the existing complete output mapping, and the original fingerprint must still reject mutation. No actual database, model or provider is used.
- RED command from task backend, with the source-isolation PYTHONPATH recorded above: `.venv/Scripts/python.exe -m pytest tests/profile/test_cli.py -q` -> **2 failed** with `TypeError: Object of type mappingproxy is not JSON serializable` at the real CLI `json.dumps` boundary.
- GREEN command: `.venv/Scripts/python.exe -m pytest tests/profile --ignore=tests/profile/test_builder_sql.py -q` -> **92 passed in0.22s**. SQL files were explicitly outside this pure correction check; no SQL instance was started or SQL rerun performed.
- Static commands: `.venv/Scripts/python.exe -m ruff check src/hyperion/profile/__main__.py tests/profile/test_cli.py` -> all checks passed; corresponding `ruff format --check` ->2 files already formatted; `git diff --check` -> clean. Explicit `hyperion.__file__` preflight again resolved this selected worktree's `backend/src/hyperion/__init__.py`.
- Rechecked the existing Gitleaks executable SHA256 against the recorded approved checksum. `git -c core.bare=false diff --cached --binary | gitleaks stdin --redact=100 --no-banner --no-color` scanned the correction patch with **zero findings**; the commit hook also ran the process-PATH scanner successfully. No global install/allowlist was added.
- This closes the reproduced author-side regression only; the same independent reviewer owns scoped confirmation. The previously recorded final300-test run's Windows setup failure and Q1 reliability gate remain unchanged and are not relabeled green.
