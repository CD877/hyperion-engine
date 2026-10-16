# Hyperion r6b implementation brief

Prepared only: dispatch supplies the actual reviewed base SHA, worktree and cleared dependencies. Do not choose another checkout or start dependent work prematurely. User authorized full delegated private-release development and routine reversible checks without approval stops. Read approved design and execution-amendments.md; A1-A9 override conflicting older section text.

R6b only: implement offline replay/dataset/metrics/runner and compare reviewed R1-R4/D3/D4 against preserved original R6a corpus. R6a exporter is already complete; do not rerun its source capture or substitute a post-change baseline. R6c human study is outside this code task; prepare evidence honestly, no actual outcomes. A1 scope-matched comparisons, A4 feature provenance, A5 mixed-source correction, A6 title/playtime coverage, A7 latency/storage budgets apply. Pure sanitized fixtures in Git; private corpus stays protected/ignored and raw content is not sent to reviewers. Record quality/difference metrics and limitations; aesthetically plausible output does not prove efficacy.

Consume actual sole-producer typed contracts and docs/contracts/fixtures/private-api-v1.json; no divergent DTOs. No helpers/subagents, unrelated refactors, raw-data commits, public publication, provider provisioning, or live-data tests. Use meaningful focused tests and one self-review; commit only owned changes. Write full report with commands/results/exact base/head/contract changes/limitations at docs/superpowers/execution/2026-10-15-hyperion/r6b-report.md. Parent supplies independent scoped review and integration.

## Binding global constraints

- Source checkout is `X:\Projects\Hyperion`, baseline `94e5559f1c0a45e275d0f92435c24511aa4da71a`. Reconcile a newer selected head before execution; never silently switch to another checkout.
- Preserve the existing untracked `validation-log.md` and any later user changes. No implicit resets, force pushes or production-data cleanup.
- Private Steam-first release; public ingress, payments, marketing email and B2B export remain separately gated.
- Keep the existing application/database stack and lockfiles. No additional broker, service split or frontend state framework.
- Identity comes from the server session. Mutations require CSRF. Steam IDs are strings over HTTP; `/me.account_incarnation` projects the internal `User.auth_generation` UUID. Fence sessions, jobs, in-flight runs and frontend caches by that account lifetime. Client score, rank, reason, user ID and observation source are never authoritative.
- Unknown values remain unknown. No invented session duration, inactivity-as-dislike, half-HLTB-as-completion, or score-as-confidence.
- All recommendation surfaces share candidate policy, preference/state inputs, ranking and evidence generation.
- First implementation work freezes contracts and baseline evidence. Production migrations have one owner and run only through an explicit command.
- Test databases are isolated and disposable. Required SQL tests must fail on infrastructure/setup/assertion errors; they must never silently skip.
- No private library, credential, raw personal export or model secret is committed to Git or sent to a reviewer unnecessarily.
- Product code and code fixes are delegated to subagents. Parent owns task readiness, contract decisions, integration and verification records.
- Four total agent slots: parent plus at most three children. Use focused briefs and bounded review; no worker spawns helpers or duplicate reviewers.


## Representative storage warning

Latest actual early gate now establishes failure at reviewed1569c2b:600successful ordinary distinct service runs/60simulateddays×10 consumed314,081,280B/299.53125MiB incremental private table/index/TOAST storage excluding shared, above250MiB.500were249.90625MiB. Ten complete variants/1411duplicate traces checked; D3 will own bounded versioned trace-reference dedup preserving canonical complete run once and relational feature FKs, strict oldfulltrace compatibility and D5 export/replay/retention. Read a7-pooled-measurement-report.md when finalized. Pooledfill no10055, separate ownedpost-fillcountquerytypo leavesoverallrunnerfailed, not fabricatedgreen. Final R6b/Q2 actual900run/fullactivatedhead measurements remainrequired afterfix. Historical extrapolation follows.

Read latest q2-brief.md and R3 report for actual compact representative sizing. Before compaction duplicated full source refs exceeded4MiB at102/179candidates. A compact102candidate/12item library result persisted660,612JSONbytes across run/trace/impression, with306,154bytes summed pg_column_size(JSON);900times is262.8MiB before row/index/event/claim overhead. This is not the actual90-day fixture result, but makes the250MiB A7 gate a concrete risk. Measure actual table/index growth on the specified fixture; inspect run-content versus relational-trace duplication and hand a failed gate back to the D3 persistence owner. Do not tune rankings, raise bounds, omit fields needed for replay/export, or count shared public feature blobs as per-user evidence.

## Exact approved task section

### R6: Freeze evaluation and run honest private/friend gates (2–3 days initially; observation time separate)

**Files:** R6 row. R6a consumes only the existing schema0009 read-only database and source SHA `94e5559f1c0a45e275d0f92435c24511aa4da71a`; it does not depend on a new D export endpoint, account model, migration, profile snapshot table or ranker contract. R6b later consumes versioned D run/event snapshots and the R3 generator. U owns browser/interaction acceptance and the user-facing validation workflow; R owns ranking/explanation metrics and leakage checks.

**R6a bootstrap dependency:** after P0 selects/verifies the source checkout, freeze inputs and legacy/familiar-only output **before D1 applies migrations or performs a fresh live sync and before R1/R2 modify profile/ranking behaviour**. Pure proposed-contract drafting can proceed concurrently. The untouched baseline exporter is standalone and schema0009-specific. R6b replay/technical checks follow R1–R4/D3/D4 at M2. **R6c real-use study begins after M2**, and human outcome gates cannot be completed during baseline capture or technical replay. Dataset generation is read-only; persistence tests use disposable fixtures only.

- [ ] R6a first adds the narrow `backend/evaluation/local/` ignore rule and verifies `git check-ignore evaluation/local/2026-10-15/manifest.json` from backend before exporting. All baseline private artifacts live under **`backend/evaluation/local/2026-10-15/`**; no alternative baseline path is used. Preserve existing untracked `validation-log.md` and record the baseline source SHA in the private manifest.
- [ ] Write `tests/evaluation/test_export_baseline.py` against a disposable schema0009 database: source catalog includes one title outside the legacy retrieval pool, one without an embedding and one minority-interest title. Export all three plus the target's library/unlock/snapshot rows; assert unrelated users' rows and auth/session secrets are absent. Inject an accidental `INSERT` after the exporter opens its transaction and assert Postgres rejects it as read-only; assert setup/migration failures fail the required test rather than skip. Run `uv run pytest tests/evaluation/test_export_baseline.py -q`; first expect missing exporter failure.
- [ ] Implement `backend/evaluation/export_baseline.py` without importing later D/R persistence contracts. The agent safely reads the existing authorized local configuration and supplies the DSN/target through named environment variables without printing secrets or requesting new credentials. CLI uses `--read-dsn-env` and an explicit read-only repeatable-read transaction for **every** baseline read, with a fixed SELECT allowlist and refusal tests proving attempted writes fail. An already available SELECT-only role is preferred additional protection, not a prerequisite; the existing authorized local DSN is acceptable under these enforced transaction constraints. No startup migration or table creation runs. Exporter checks Alembic version equals0009 before capture and refuses a newer schema, preserving the baseline barrier.

```python
# Standalone exporter transaction core; all SELECTs and old-engine reads use this connection.
engine = create_async_engine(os.environ[args.read_dsn_env], echo=False)
async with engine.connect() as connection:
    async with connection.begin():
        await connection.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))
        if revision != "0009":
            raise RuntimeError("Baseline requires untouched schema0009")
        assert await connection.scalar(text("SHOW transaction_read_only")) == "on"
        # Capture projected SELECTs as listed below, streaming app_id-ordered pages.
await engine.dispose()
```

- [ ] Export the broad frozen candidate universe, **not merely the existing top300 winners**: every `catalog_games` row with its name, tags, review counts, available HLTB values, embedding/null, ownership-independent catalog attributes, IGDB mapping/null and update timestamps. Stream pages of1000 under the same transaction into `catalog.jsonl`; preserve all missing-metadata rows so later retrieval/coverage policies can be evaluated. For the selected user export `owned_games`, `player_unlocks`, `playtime_snapshots`, `excluded_games`, relevant `game_achievement_pcts`, and legacy `recommendation_feedback`; replace account keys with one private subject alias. `platform_identities` export is restricted to platform and created/updated timestamps: omit `external_id`, `auth_payload_encrypted` and token-expiry fields; canonical game mapping needed for replay already exists on catalog/unlock rows. Capture old hardcoded preference declaration as versioned input with its origin. Never export auth/session/nonce/API secrets. Table/column projections are a fixed exporter allowlist, not caller SQL.
- [ ] Using the untouched source at the recorded SHA and the same transaction/as_of, save old profile, every legacy candidate with component inputs, and top20 outputs/explanations for similar/playstyle/mood plus decision report; also save familiar-only comparator results from the exported universe. Bind the old `AsyncSession` to the established read-only connection; do not call `get_sessionmaker()` to open an unguarded second connection. Initialize old IDF cache from this snapshot and record its serialized map. Pass a fixed `now` to supported functions; record the raw actual clock used by old profile code without altering its algorithm. Logging redacts user ID/DSN; private fixtures retain only the stable alias needed by replay. Write `manifest.json` last with schema/source versions, row counts, source column list, as_of UTC, code SHA, algorithm config, file hashes and completion status; partial export lacks a completed manifest and cannot unlock D1/R1. Shareable reports contain aggregate counts/hashes and synthetic examples, no Steam IDs, source DSN, auth values or raw private history.
- [ ] Execute R6a from `X:\Projects\Hyperion\backend` after the agent safely loads the existing authorized DSN/target into environment, never command-line literals or printed output. Use an existing SELECT-only role when available; do not wait for a new role or an operator provisioning step:

```powershell
uv run python evaluation/export_baseline.py --read-dsn-env HYPERION_BASELINE_READ_DSN --subject-env HYPERION_BASELINE_SUBJECT --out evaluation/local/2026-10-15
uv run pytest tests/evaluation/test_export_baseline.py -q
```

Expected: schema0009 confirmed, all catalog row counts/hash files recorded, all modes captured, no write-capable transaction, and no secret/user ID output. Missing a separate SELECT-only role is not a blocker. Ask for user input only if actual authorized database access is unavailable; if the schema already migrated, report that concrete baseline-integrity problem. Never create a fake baseline from later data or wait for D5 export. Review the completed private manifest, then release the D1/R1 barrier in the execution ledger.

- [ ] Create dataset manifest schema with `dataset_version`, `created_at`, `schema_revision`, `source_sha`, `baseline_profile_file`, `profile_snapshot_ids`, `catalog_version`, `policy_versions`, `train_before`, `validation_before`, `test_after`, `title_groups`, `excluded_feedback_ids`, source file hashes and evaluation consent/scope. Schema0009 baseline sets `profile_snapshot_ids=[]` and references exported profile file/hash; it never requires future snapshot tables. Later study exports may populate immutable snapshot UUIDs. `split_events(events,train_before,validation_before)` returns chronological splits, rejecting the same event/run item in multiple splits. Keep semantically identical editions in one title group for annotation tasks. Do not commit raw private library or user IDs; commit only schema/example and synthetic fixtures.
- [ ] Write failing leakage/metric tests:

```python
def test_repeat_reaction_does_not_count_three_acted_picks():
    rows = [Outcome("run1", 10, "started_reported", True),
            Outcome("run1", 10, "bought_reported", True),
            Outcome("run2", 10, "started_reported", True)]
    assert distinct_acted_unexpected(rows) == 1

def test_interest_click_is_not_an_acted_pick():
    rows = [Outcome("run1", 10, "intended_play", True),
            Outcome("run1", 11, "wishlisted_reported", True),
            Outcome("run1", 12, "store_opened", True)]
    assert distinct_acted_unexpected(rows) == 0
```

`Outcome(run_id:str,app_id:int,action:str,unexpected:bool)` is a frozen dataclass in `metrics.py`. `distinct_acted_unexpected` counts unique app_ids whose unexpected flag was recorded before action and action is started_reported/bought_reported; full study evaluation additionally requires attributed influence and a saved visible exposure, and deduplicates editions via frozen title_groups. Intent, install, wishlist, store-open or general good_pick feedback does not satisfy played/bought. Record self-report separately from source-observed playtime_increased/ownership_first_seen, neither of which alone proves purchase, enjoyment or attribution. Record already-known games separately, not as unexpected wins.
- [ ] Run `uv run pytest tests/evaluation -q`; require failure before implementing dataset validation and metrics. Reject an outcome whose timestamp precedes the shown item; prevent feedback created after `as_of` from entering ranking inputs. Add tests that a saved run's reasons/score refs stay byte-equivalent after profile/preference/catalog changes (D persistence tests own database roundtrip; R owns serialized generator fixture).
- [ ] R6b implements offline CLI with no network and no live DB writes. From backend: `uv run python -m hyperion.evaluation freeze --source evaluation/local/2026-10-15/manifest.json --out evaluation/local/2026-10-15/frozen-v1` validates R6a hashes/schema and constructs immutable input adapters; `uv run python -m hyperion.evaluation run --dataset evaluation/local/2026-10-15/frozen-v1 --policies familiar-only,legacy,evidence-v1 --out evaluation/local/2026-10-15/comparison-v1` evaluates the full exported candidate universe. All baseline/private comparison files remain under the same ignored dated directory. Preserve original raw baseline hashes while writing derived artifacts. Legacy policy consumes the same frozen data via the recorded SHA or preserved baseline executable; never repeatedly reimplement it to flatter the new policy. Later D export is useful for new held-out study versions, not a prerequisite for R6a.
- [ ] Report candidate recall@300 for labeled positives with catalog coverage denominator, precision/NDCG@10 only where relevance labels exist, explicit preference violations@20, duplicate/edition rate, minority-interest coverage@20, list overlap, explained-claim violation count, unknown-evidence rate, run latency/query counts and coverage by source. Unobserved outcomes are unknown, never negatives. Small-sample reports include counts and intervals, not a percentage alone.
- [ ] Run ablations: lifetime-only baseline; add recent retrieval; add explicit interests; add preference/state policy; add exploration; later add each R5 pilot independently. Freeze policy versions before collecting held-out outcomes. No per-person reweighting after reading the test outcomes; if iteration is necessary, increment version and collect a new later holdout. Log every deviation from the manifest.
- [ ] First private gate: zero explicit preference/state violations, zero unsupported explanation claims in reviewed top20 outputs across all modes/surfaces, complete lineage for all shown items, bounded300 candidates/24 unique items, reproducible saved runs and U/D critical workflow acceptance. These are release-quality gates, not proof behavioural modeling beats taste similarity.
- [ ] R6c product efficacy gate starts **after M2 private technical release**: a two-week study with at least **three distinct attributable unexpected recommendations actually played or bought**, saved visible exposure, prior unexpected/known response and later started_reported/bought_reported evidence; deduplicate titles/editions. Record enjoyment and later return separately using enjoyed_reported/returned_reported, even when played/bought technically passes. Historical Halo Wars evidence is prior anecdote unless required provenance exists; zero persisted feedback means it cannot be counted automatically. Wishlist, intention, install and general good_pick reactions do not satisfy the gate. Failure leads to documented rework or pause, not relabeling obvious fighting picks as discovery.
- [ ] Friend-stage gate: apply unchanged generic policy and schema to a small consented cohort with varied library sizes, sparse histories and interests; no hand-authored per-person multipliers. Collect explicit preferences through the same UI and lock evaluation protocol before looking at held-out results. Public/payments/aggregate graph claims remain outside this plan. Run full `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`; separately identify pre-existing failures with current evidence rather than copying stale counts.
- [ ] Publish the gate report and source-hash/test output in the central review packet; update stale thesis/validation statements in PM_BRIEF/master plan/CLAUDE through the integration owner. Review before the final integration commit; user-owned acceptance/observation steps cannot be marked complete by an agent.

**Acceptance:** Reproducible baseline and ablations, no future-feedback leakage, honest discovery counting, no claim of proven superiority from a unit suite or manually tuned author output.



## Reusable verified preparation

The coordinator has prepared C:/Users/owner/OneDrive/Documents/ChatGPT/Hyperion/docs/superpowers/execution/2026-10-15-hyperion/secret-scan-preflight.md (official temporary Gitleaks 8.30.1 path, checksums, redacted command; process PATH only, no global install). It scanned reviewed integration7527a851 with zero findings; that is not a final-head scan. Use the verified tool for actual staged/final checks instead of silently skipping.

The same C execution directory contains encoder-artifact-preflight.md (existing public all-MiniLM-L6-v2 local snapshot, exact11-file91.6MBmanifest,384dimmetadata, no runtime load/network). D1b owns publishing the sole runtime identity; R1 receives it by keyword; Q2 owns controlled pinned/checksummed package preparation and offline runtime proof. Preserve missing standalone LICENSE/NOTICE qualification, and include any later license text outside the fixed11-file model-manifest directory. Do not silently stamp historical vectors or substitute a remote/current model.

Read coordinator-seam-decisions.md for frozen R1 builder/result/currentmembership/recent-weight semantics and sole public-feature hash ownership. Actual reviewed producer source/contracts-index remain authoritative; the task dispatch clears prerequisites and identifies exact baseSHA.
