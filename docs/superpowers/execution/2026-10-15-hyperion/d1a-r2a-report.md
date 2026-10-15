# D1a/R2a producer report — 15 October 2026

Status: **DONE_WITH_CONCERNS — implementation ready for independent review**.
The sole remaining test failure observed on final affected coverage is a confirmed
pre-existing anonymous-IP fixture expectation owned by Q1. No product blocker was
left knowingly open in this producer prefix; parent review/integration is pending.

## Exact checkout and commits

- Worktree: `X:\Projects\Hyperion-worktrees\contracts-schema`
- Branch: `codex/hyperion-contracts-schema`
- Original selected integration base: `3c0a0609d8b35bb5a65ec270d3f60a6c2c138433`
- Adopted reviewed D0 originals: `d2cf3b494a4090236cb322aceb331282c743ef2c`,
  `b092486a45aab1139ed0b3c0903e497e2116f696`,
  `06bdffbfbcf98ac50daaafbe8cf14198febc464f`.
- Their local equivalents are `80742e1`, `85ee8b9`, `101ddd8`.
- **Review base:** `101ddd8903e892fef85d93bdd9a4e750118885ca`.
- Main producer code: `792e41efc281892eb7aef77dd02bb1f914aa75b5`.
- Recent-weight completion/final product head:
  **`f8de51d3dd5ad97926b79080ee6721fcd94578a5`**.
- This report is a subsequent documentation-only commit. Integrate the two producer
  commits and report, not the already-integrated D0 equivalents.

Only this isolated worktree and task-owned disposable databases were mutated.
No live/source migration, sync, catalog refresh, provider request or model load was
performed. Parent cleared the R6a baseline barrier before producer handoff.
No subagents were spawned.

## Delivered scope

1. Linear additive migrations `0009 -> 0010 -> 0011 -> 0012`; head `0012`.
   All old/new ORM models register via models/__init__.py and migrations/env.py.
   Migration SQL/constants are frozen without importing changing application policy.
2. Fresh `User.auth_generation` UUID at insertion/recreation, unique journal identity,
   composite owner/generation FK target, captured session payload and CurrentUser,
   real SQL comparison on refresh, generationless/mismatched session rejection,
   string-safe GET /me with account_incarnation and IdentityOut response model.
3. All planned sync/version/profile/preferences/state/run/impression/event/observation
   tables, plus catalog provenance, immutable public feature storage/reference tables,
   current imported-membership provenance, and fenced/expiring generation claims.
4. Frozen pure profile/preferences/recommender/evidence contracts, three-valued
   ownership and library-default scope, bounded generated-run references, normalized
   generation key including incarnation/scope/forced-request identity.
5. Shared deterministic backend-generated fixture
   `docs/contracts/fixtures/private-api-v1.json`. Pending routes explicitly marked
   pending; only /me is implemented here. Quota/freshness remain live envelopes,
   not saved RunOut fields. All client/server event kinds are represented.
6. Final pure public feature/hash/build seam and per-app recent source weight,
   following `coordinator-seam-decisions.md`.

No worker, profile service, catalog DB refresh algorithm, ranker, retrieval,
generation service, frontend, privacy service or D5 deletion was added.

## Frozen producers and consumer handoff

The authoritative detailed file/symbol/table/type index is
[contracts-index.md](contracts-index.md), including exact table fields and SQL types.

- `hyperion/evidence.py`: EvidenceRef, Strength, Ownership; recommender reexports the
  same definitions, avoiding circular profile/recommender ownership.
- `hyperion/preferences/contracts.py`: PreferencesOut/UserGameState plus status,
  enjoyment and available-minute aliases. Neutral sparse defaults retained.
- `hyperion/profile/contracts.py`: ProfileSnapshot, ProfileSourceContribution and
  ProfileBuildResult. Each source retains app ID, lifetime base_weight, separate
  recent_weight (default0), tag/facet contributions and feature_hash. Both weights
  are finite/nonnegative in the pure contract and SQL check.
- `hyperion/recommender/contracts.py`: RunContext, RunRequest, RankingInputs,
  Candidate, CandidateTrace, GeneratedItem/GeneratedRun, ContextAssessment,
  PilotFlags, GenerationKey/GenerationClaim and aliases. Current owned IDs are
  frozenset[int]|None, never collapsed into a bool. Unknown items have their own
  group/label. Traces reference public features instead of persisting copied vectors.
- `hyperion/catalog/feature_contracts.py`: CatalogFeatureData, EncoderInput,
  canonical_json, make_encoder_input, embedding_input_hash, is_embedding_verified.
  Canonical public payload includes every explicit public CatalogFeature field
  except generated key/time. Hash uses compact sorted UTF-8 JSON with nonfinite
  JSON values rejected. Tags/facets canonicalize independently of input order.
  Encoder text is stripped name plus Unicode-sorted unique exact tag names joined
  by spaces. Hash is SHA256 of those exact text bytes; model identity is separate.
  Missing/stale hashes, input, or encoder version cannot silently verify old vectors.
- `ProfileBuildResult(profile,source_contributions,public_features)` preserves private
  weights separately from public features and checks every app/hash reference.
  R1 owns BUILDER_VERSION and the later primary function:
  `build_evidence_profile(session,steam_id,*,as_of,declared_inputs:PreferencesOut,
  expected_encoder_version:str|None,current_owned_app_ids:frozenset[int]|None)`.
  Confirmed timezone comes from declared_inputs; legacy build_profile stays a
  PlayerProfile wrapper. D1b supplies membership/encoder and persists references.
- `private_api_contract.py`: strict pending transport DTOs and fixture generator;
  actual names SyncAccepted/SyncStatusOut are frozen. StageOut.completed_count means
  successful or successful-no-data coverage, not attempted count.

Required expected_auth_generation keyword signatures for later user-data services,
locking/final-write comparison, public ownership wording, request-scope provenance,
feature retention and generation-claim renewal/finalization rules are in the index.
No later service may reload a replacement generation and attach it to an old request.

## Verification — exact checks and results

Python runtime reused read-only installed dependencies from
`X:\Projects\Hyperion\backend\.venv\Scripts\python.exe`; pytest pythonpath and
Alembic local prepend path selected this task checkout. SQL checks sourced the
reviewed D0 generated env file without printing credentials. Initial run identity
was `2253ce8f0ed7`; final fresh run `87e2e4a520d1`, project
`hyperion-test-87e2e4a520d1`, database `hyperion_test_87e2e4a520d1`.

TDD evidence:

- Pure producer tests: six failures for absent contracts before implementation,
  then six pass. Schema metadata/provenance: two expected failures, then pass.
  Linear migration head test failed at0009 before0010–0012 existed, then passed.
- Identity: four expected failures (missing generation argument, generationless
  acceptance, naive timestamp exception) before session change; then five pass.
  Four malformed-generation values subsequently reproduced AttributeError and
  passed after type rejection.
- Shared fixture: three missing-producer failures before generator/DTOs, then pass.
- Self-review dismissal SQL test reproduced CHECK-null acceptance (DID NOT RAISE);
  corrected null/scope/expiry checks pass in real SQL.
- Feature/build seam: four expected missing-type failures, then four pass.
- Recent-weight test failed for missing keyword before completion; finite and
  preserved recent weight tests now pass. SQL rejects negative/NaN/Infinity weights.

Affected-suite command from backend, under disposable env:

```text
python -m pytest tests/data tests/auth tests/security tests/routes \
  tests/recommender/test_engine.py tests/decision/test_routes.py \
  tests/test_db_fixtures.py -q --tb=short
```

Result at main producer completion before final leaf/recent additions:
**153 passed, 3 failed, 0 errors** (34.13s). Two failures were D0 raw User inserts
omitting the new required auth_generation; those exact test inserts were updated.
The remaining failure is the confirmed baseline anonymous-IP expectation below.
All producer/SQL/auth-generation tests in that run passed. No socket errors recurred.

Narrow correction proof:

```text
python -m pytest tests/test_db_fixtures.py tests/data/test_migrations.py -q --tb=short
```

**12 passed** (10.65s), including genuine independent transaction/rollback tests.
`test_populated_0009_upgrade_preserves_legacy_rows_and_roundtrips` then reran after
expanding exact row comparison to all ten legacy tables: **1 passed** (7.13s).
It preserves users/catalog (including old serialized embedding values),
owned_games, exclusions, legacy feedback, player_summary/unlocks, playtime snapshots,
platform identities and achievement percentages through upgrade/downgrade/re-upgrade.

Final pure leaf + existing producer/fixture batch: **13 passed** (0.07s).
After recent-weight completion:

```text
python -m pytest tests/data/test_feature_contracts.py \
  tests/data/test_producer_contracts.py -q --tb=short
```

**11 passed** (0.08s).

```text
python -m pytest tests/data/test_migrations.py -q --tb=short
```

**9 passed** (8.29s), including preservation, cross-owner FK rejection, immutable
feature/run updates, referenced-feature retention, account cascade, active-job/
claim uniqueness, dismissal provenance and invalid recent weights.

Final `python -m mypy`: **success, 98 source files**.
Focused ruff check over all owned/adapted source/migrations/tests: **all checks pass**.
Focused ruff format --check: **68 files already formatted** before the small
recent-weight completion; its six modified Python files were then formatted and
linted successfully. `git diff --cached --check` passed for both code commits.

Actual Gitleaks8.30.1 staged commit-hook scans (verified supplied binary via
process-local PATH, no global PATH change): main producer ~166006 bytes, recent
completion ~4820 bytes, both **exit0/no leaks found**. This is staged-diff evidence,
not a claim of a new full-history scan.

## Baseline issues and limitations

- `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous` expects
  `ratelimit:integ2:ip:unknown`; current httpx ASGITransport supplies127.0.0.1.
  Reproduced independently on unchanged integration checkout: **1 failed** (0.62s).
  Rate limiting itself returns200 then429 correctly. Parent assigned Q1; unchanged.
- D0's `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`
  contradicts existing Settings zero-as-unset behavior. It is unrelated to session
  incarnation fencing; config and that test remain unchanged. No broad ingestion
  rerun was needed for this task.
- One earlier combined new-data run produced26 passes plus a WinError10055 socket
  resource teardown error. A fresh disposable final affected run did not reproduce
  it; no broad exception/skip or unsafe connection fallback was introduced.
- Existing Alembic configuration emits its path_separator deprecation warning.
- One initial unchanged-baseline check stalled under restricted checkout access;
  only that task-launched process was stopped, then the same check reproduced
  normally with correct access. No shared application process was stopped.
- Tests/data was covered by the old generic data/ ignore; a narrowly scoped
  .gitignore exception now keeps producer test source tracked.
- Overlength legacy exclusion text stays exact in the old table, while bounded
  prefixes enter new state. No old feedback is promoted to observation/state.
- Existing legacy routes are not magically D5-safe merely because sessions now
  carry generations. Later user-data services must implement the indexed final-write
  fences; privacy/erasure and recovery journaling remain D5 work.

## Security/documentation handoff and next steps

Q3 should document: pre-rollout generationless sessions intentionally expire401;
GET /me identity is string-safe; Redis sessions now require current SQL incarnation;
new private tables constrain owner+incarnation and cascade, shared public features
are not private account data, and referenced blobs are protected from retention.
No deletion/export/erasure-journal behavior is claimed implemented here.

Self-review covered auth diffs, schema/FK ownership, immutable references, fixture
pending-route labeling, migration constants and consumer seams. It found/fixed the
dismissal null constraint. Parent independent review remains required. After that,
R1 and D1b may consume the frozen leaf/build/source seam; D2/D3/D4 extend the owning
schemas/fixture without inventing alternate definitions.

Both task-owned disposable projects (2253ce8f0ed7 and87e2e4a520d1) were removed
successfully with the reviewed D0 teardown helper after verification. Generated
credential env files were removed by that helper; no test credentials are committed.


## Independent review fix round 1

Fix base: `76249eb52b453b3579b7e2468be84fa9ac03d650` (report-only child of reviewed
code `f8de51d3dd5ad97926b79080ee6721fcd94578a5`). Both Important findings were
reproduced with focused failing tests before their implementation fixes.

1. Corrected only the four split SQL literals in migration0012. New migrated-DB
   coverage enumerates all12 canonical EventKind/source pairs, all8 dismissal
   reasons, and16 invalid cases (all12 mismatched source pairs, invalid kind,
   invalid source, invalid reason, and a reason on a non-dismissal). Accepted
   records are read back and compared exactly. This is actual PostgreSQL migrated
   constraint coverage, not ORM metadata/create_all inference.
2. Added `hyperion.immutable` as the single small pure JSON-container boundary.
   `freeze_mapping()` privately copies mappings into read-only MappingProxyType;
   nested mappings and list/tuple values recursively become immutable copies.
   Unsupported object leaves fail closed. PreferencesOut.facet_weights,
   EvidenceRef.detail, CandidateTrace.adjustments/features,
   GeneratedItem.explanation, and GeneratedRun.exclusions_summary now use it.
   RankingInputs.game_states snapshots its dict; UserGameState values are already
   frozen scalar dataclasses. Direct writes and original caller/nested aliases
   are covered. `ImmutableMapping` uses the already-installed Pydantic
   PlainSerializer; no dependency/framework was added.

Transport recipe: `TypeAdapter(DeclaredProducerType).dump_python(value,
mode="json", warnings="error")` produces fresh ordinary objects/arrays.
`canonical_json()` may then canonicalize an ordered payload, as proved for
GeneratedRun; this does not invent a cache-key algorithm. GenerationKey's existing
normalized_key remains the claim key and CatalogFeatureData retains its existing
public feature hash. Exported `plain_containers()` thaws mapping/tuple subtrees
only. Do not use dataclasses.asdict/deepcopy on MappingProxyType-backed producer
values or feed dataclasses directly to canonical_json. The contracts index now
records this recipe and labels generic ORM display types accurately.

The legacy mutable PlayerProfile in ProfileSnapshot/ProfileBuildResult remains
explicitly R1-owned and unchanged; this fix does not claim complete immutable
profile semantics. No worker/ranker/provider behavior or existing API fixture
content changed. Inherited Alembic warning and anonymous-IP/SteamID0 baseline
issues remain with Q1/owning lanes as recorded above.

### Commands and observed results

All commands used the existing interpreter
`X:/Projects/Hyperion/backend/.venv/Scripts/python.exe` from this task's backend.
Only reviewed D0 helpers provisioned/removed disposable instances. No live/source
DB connection, migration, provider call, or baseline mutation occurred.

- `bash scripts/test-data-up.sh > /tmp/hyperion-contracts-fix-env-path`;
  source that generated environment for SQL tests. Initial project
  `hyperion-test-f04214ad9a0a` reproduced the original0012 constraints.
- `python -m pytest tests/data/test_migrations.py -k migrated_event -q --tb=short`:
  **32 passed, 4 failed, 9 deselected** (12.04s). Failures were exactly
  started_reported, wishlisted_reported, not_interested, already_played_elsewhere.
- After correcting literals, removed initial project with
  `bash scripts/test-data-down.sh "$(cat /tmp/hyperion-contracts-fix-env-path)"`
  and provisioned fresh `hyperion-test-313aacbc83dd`, ensuring corrected migration
  source actually ran. `python -m pytest tests/data/test_migrations.py -q
  --tb=short`: **45 passed** (16.67s). Final scoped rerun after SQL whitespace
  formatting, including downgrade/upgrade roundtrip: **45 passed** (17.28s).
- `python -m pytest tests/data/test_producer_contracts.py -k
  'mapping_boundaries or nested_boundary' -q --tb=short` before implementation:
  **10 failed, 7 deselected** (0.62s), showing all seven caller aliases and three
  nested aliases retained mutation. An earlier test-file write used a redundant
  backend path and failed before writing; corrected path then produced this RED.
- `python -m pytest tests/data/test_producer_contracts.py
  tests/data/test_feature_contracts.py tests/data/test_private_api_fixture.py
  -q --tb=short`: initial GREEN **25 passed** (0.09s); final expanded serialization
  and unsupported-mutable-leaf coverage **27 passed** (0.12s). Includes unchanged
  shared fixture equality, nested TypeAdapter JSON compatibility, detached output,
  canonical JSON roundtrip, and typed RankingInputs.game_states serialization.
- `python -m mypy src/hyperion`: **success, 99 source files**.
- `python -m ruff check` on immutable.py, evidence.py, preferences/contracts.py,
  recommender/contracts.py, migration0012, and the three changed tests:
  **all checks passed**. Matching `python -m ruff format --check`: **8 files
  already formatted**. Initial lint feedback was resolved by formatting plus
  safe SQL-token line breaks and the Python3.12 generic function spelling.
- Final D0 teardown removed project313aacbc83dd and its generated credential env;
  both review-round projects are removed. No socket/resource error occurred in
  these SQL runs; the earlier pre-review transient remains documented above.
- `git diff --cached --check`: passed. Verified official Gitleaks8.30.1
  `protect --staged --verbose`: exit0, ~20,140 bytes scanned, **no leaks found**.
  The binary is the parent-verified temporary tool; only process PATH is extended
  for the commit hook. This is a staged-diff scan, not a full-history claim.
