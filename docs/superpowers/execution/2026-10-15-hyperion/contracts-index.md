# Hyperion producer contracts index

Status: preflight ownership index, not a claim that future files or fixtures exist. Binding authority: [approved design](../../specs/2026-10-15-trustworthy-hyperion-design.md). Recovery/state: [ledger](ledger.md).

| Contract | Sole producer / file | Shared JSON fixture | Consuming checks/tasks |
|---|---|---|---|
| Identity, sync status/freshness, profile projection | D1a/D1b: auth/deps.py CurrentUser; profile/contracts.py ProfileSnapshot; D-owned HTTP DTOs | docs/contracts/fixtures/private-api-v1.json (.identity/.sync/.profile) | D producer serialization and fencing tests; U1 api-contract/auth/sync tests; U2 profile; Q1 two-user/erasure scenarios |
| Preferences/game states with optimistic revisions | D2: preferences/contracts.py PreferencesOut, UserGameState | private-api-v1.json (.preferences/.game_state) | D2 revision/state tests; R3 policy; U2/U4 correction tests; Q1 |
| Ranking generation request/inputs/output | R2a: recommender/contracts.py RunRequest, RunContext, RankingInputs, EvidenceRef, Candidate, CandidateTrace, GeneratedItem, GeneratedRun, ContextAssessment | Schema-generated examples into private-api-v1.json (D serializer owner, R supplies ranking projection) | R2a contract tests; D3 persistence/stub generator tests; U3 transport/render tests |
| Ranking adapter | R3: recommender/run_adapter.py generate_ranked_run(session, steam_id, request, inputs) -> GeneratedRun | Shared generated run example in private-api-v1.json | D3 final integration; R3 pipeline parity; Q1 |
| Evidence observation and interest schema | R1: profile/evidence.py, projection via D1-owned routes/profile.py | docs/contracts/fixtures/evidence-v1.json; identical profile.evidence schema in private-api-v1.json | backend/tests/profile/test_evidence.py; U2 evidence/profile tests |
| Run persistence, current/history, live entitlement/freshness | D3: recommendation_runs service/repositories + run HTTP DTOs/routes | private-api-v1.json (.run = RunEnvelope with run/quota/freshness) | D3 idempotency/quota/current tests; U3 run/history/cross-tab/reload tests; Q1 |
| Attributed events, scoped dismissal, outcome readback | D4: event service/routes and DTOs | D-owned private-api-v1.json event examples | D4 idempotency/auth tests; U4 action/outcome tests; Q1 |
| Privacy export/erasure | D5: privacy service/routes and DTOs | D-owned synthetic export/status examples | D5 erase/relogin/in-flight fencing; U2 privacy controls; Q1 |
| Shared disposable DB guard | D1a: one parsed DSN/Compose project/sentinel guard, replaces ingestion fixture; Q1 later orchestration | Synthetic guard acceptance/rejection cases | Reject unsafe URL before any connection/migration/app startup; R6a test harness; all required SQL/Q1 |

Frontend adapter: U1 owns frontend/src/test-fixtures/private-api.ts importing ../../../../docs/contracts/fixtures/private-api-v1.json as resolved from its actual file location (plan example relative import must be checked during implementation). It clones producer fixtures with typed explicit overrides. Backend producer contract tests must reject incompatible fixture keys/types; frontend tests consume the same fixture. Exact new backend test filenames are frozen by producer tasks, then appended here before consumers diverge; no independently invented schema.

Review closures to preserve: H1 incarnation fence; H2 shared safe DB guard; M1 schema0009 standalone baseline; M2 live quota outside immutable content; M3 current-input freshness and deduplicated regeneration; M4 nonstarving achievement continuation. Parent pressure-test amendments will be appended before product implementation.
