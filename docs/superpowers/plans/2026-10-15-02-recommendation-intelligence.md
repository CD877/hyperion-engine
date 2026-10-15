# Recommendation Intelligence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce useful, reproducible game recommendations from defensible player evidence, with one ranking policy shared by recommendations and decision reports, then evaluate narrowly scoped intelligence pilots.

**Architecture:** Read a versioned profile snapshot, explicit preferences and user game states; retrieve a bounded union from several candidate channels; apply one eligibility, scoring, preference, series and diversity pipeline; render decisions from typed evidence. The data lane saves the generated output and candidate trace as an immutable run. Achievement semantics and series reasoning enter behind independent flags only after held-out validation.

**Tech Stack:** Existing Python 3.12+, FastAPI, SQLAlchemy async/Postgres/pgvector, NumPy, pytest, uv, ruff and mypy. No new model dependency is required for the first private release.

**Spec:** `docs/superpowers/specs/2026-10-15-trustworthy-hyperion-design.md`. Read it before executing. This lane supersedes the ranking assumptions named below in `CLAUDE.md` and `docs/hyperion_master_execution_plan.md`; the central design governs cross-lane conflicts.

## Global Constraints

- This document is a plan, not authorization to execute it. Planning changed no source repository files, installed nothing, ran no live DB writes, and made no commits or pushes.
- Development checkout is `X:\Projects\Hyperion`; the plans live in `C:\Users\owner\OneDrive\Documents\ChatGPT\Hyperion`. Verify the selected execution checkout against the central task before running commands.
- D lane exclusively owns migrations, persistence ORM models, profile cache/rebuild service, preference/state storage and HTTP run DTOs. R requests contracts below; R must not create an alternate migration head.
- Authenticate the user from the session. No request-controlled Steam ID, profile, preference version, score, explanation or evidence becomes trusted input.
- Explicit preferences supersede implied negatives. Explicit exclusions/completed/played-elsewhere states remain authoritative until changed by the user. Playing/paused/dropped remain eligible for a truthful return-to-play suggestion; dropped alone does not mean dislike. Inactivity, low playtime, missing data and an achievement gap do not mean dislike or completion.
- Relative ranking scores remain internal in the new API. Legacy score fields may remain temporarily for compatibility; never call them a percentage match, probability, calibrated confidence or full-price purchasing advice.
- Unknown values are explicit. Catalog tags, review counts, HLTB, achievement rarity and unlock timestamps each describe different facts; none substitutes for unobserved duration, completion, difficulty or multiplayer behaviour.
- First useful private release comprises R1–R4 and the R6 baseline harness. R5 pilots are subsequent conditional work; absent IGDB/LLM credentials cannot block the private release.
- No entire-catalog paid labeling, new paid provider, autonomous training loop or cross-platform ingestion expansion is included. Pilot expansion requires measured results and a separate budget decision.
- Each ranking PR requires unit/contract checks and a read-only real-library top-20 comparison against a frozen snapshot. Product output being aesthetically plausible does not prove T1, T2 or T3.

## Review Focus

- Sparse/private/no-achievement libraries: return unknown evidence and explain the fallback without inventing session length or negative preference; R1/R2 tests own this.
- A strong minority interest outside the ten most-played titles: retain an explicit retrieval path without overwhelming the main list; R2 tests own this.
- A user rejects a subgenre or marks a game completed: both surfaces apply the same policy, including after a smaller display limit; R3 tests own this.
- Old mainline titles, remasters and ambiguous names: only verified typed relations support a series adjustment; R5 tests own this.
- A single candidate, equal scores, contradictory feedback or a changed catalog: never manufacture certainty or silently rewrite a saved explanation; R3/R4/R6 tests own this.

## Grounded starting point and changed decisions

Read source on 2026-10-15: `profile/{builder,models,traits,embedding,session_analysis}.py`, `recommender/{engine,retrieval,scorers,diversify,explanation}.py`, `decision/{service,templates,verdicts,schemas,preferences}.py`, `models/{catalog_game,recommendation_feedback}.py`, existing tests, `CLAUDE.md` and the master execution plan.

| Current behaviour | Required change and owner |
|---|---|
| Single unlock contributes 30 minutes; longer bursts add 45 minutes; legacy builder assumes 45-minute sessions. Audit supplied to this plan: 192/352 inferred sessions are single-unlock clusters, forcing median 30 minutes. | R1 exposes observed unlock bursts and uncertainty. Session duration stays unknown without measured boundaries. No alternate floor or tail tuning. |
| `PlaystyleScorer._trait_match` compares completion ratio to positive-review ratio, difficulty to inverse reviews, and library breadth to presence of HLTB. | R3 removes all three comparisons. They are different quantities, not weak versions of the same signal. |
| `/recommend` retrieves 200 lifetime-centroid neighbours; report retrieves 100. All modes retrieve lifetime taste even when Mood scores recent taste. | R2/R3 build the same bounded canonical candidate union before display/section limits. Recent/context and explicit-interest channels must actually retrieve. |
| Builder takes only the ten most-played titles for embedding **and** tag accumulation. | R1/R2 build tags from all positive-playtime supported catalog rows; retain distinct interest anchors. Ownership-only/unplayed purchases receive no positive taste weight. |
| Decision report alone applies hardcoded Dennie facet multipliers. Main recommendation can still show MK1 near the top. | D stores a reviewable preference seed; R3 consumes the same preference revision on both surfaces. No person-specific code branches in ranking. |
| >2h + 90 days inactive is high-confidence bounce; half of HLTB main hours excludes a title as played out; post-unlock play is called dropped. | R3/R4 remove these inferences. Preserve observed inactivity/playtime as neutral context. Only explicit bounce/dislike supports bounce wording. |
| Report thresholds use per-pool min–max scores and can give a lone item 1.0/HIGH; risk sometimes parses reason strings. | R4 separates selection/order from evidence strength and reads typed reason codes. No score-band confidence or automatic full-price claim. |
| Master plan calls T1 validated, prescribes whole-catalog semantics and fixed backward-series decay. | R5/R6 treat theses as unproven. Narrow validated pilot; no uniform old-game penalty or score rule copied from the earlier proposal. |

The source describes IGDB support but is not evidence that enrichment ran. Supplied audit reports zero mapped IGDB games; treat credentials as unavailable until an execution-time capability check says otherwise. Do not display cross-platform knowledge when no source records exist.

## File ownership map

All paths below are relative to `X:\Projects\Hyperion`.

| Task | Create | Modify |
|---|---|---|
| R1 | `backend/src/hyperion/profile/evidence.py`; `backend/tests/profile/test_evidence.py`; `docs/contracts/fixtures/evidence-v1.json` | `profile/models.py`, `profile/builder.py`, `profile/session_analysis.py`, `profile/traits.py`; existing profile tests |
| R2 | `backend/src/hyperion/recommender/contracts.py`, `channels.py`; `backend/tests/recommender/test_channels.py` | `profile/embedding.py`, `recommender/retrieval.py` |
| R3 | `backend/src/hyperion/recommender/policy.py`, `pipeline.py`, `run_adapter.py`; `backend/tests/recommender/test_policy.py`, `test_pipeline_parity.py` | `recommender/engine.py`, `scorers.py`, `diversify.py`; `decision/service.py`, `preferences.py`; existing scorer/engine/service tests |
| R4 | `backend/src/hyperion/decision/evidence_rules.py`; `backend/tests/decision/test_evidence_rules.py` | `recommender/explanation.py`, `decision/verdicts.py`, `templates.py`, `schemas.py`; narrator input projection; existing decision tests |
| R5 | `backend/src/hyperion/catalog/achievement_semantics.py`, `series_relations.py`; `backend/src/hyperion/profile/mode_evidence.py`; `backend/tests/catalog/test_achievement_semantics.py`, `test_series_relations.py`; `backend/tests/profile/test_mode_evidence.py`; `backend/tests/recommender/test_pilot_policy.py`; `backend/evaluation/pilots/README.md` | `catalog/igdb.py`, `catalog/__main__.py`, `recommender/policy.py` |
| R6 | `backend/evaluation/export_baseline.py` (standalone schema0009 read-only exporter); `backend/src/hyperion/evaluation/{__init__,__main__,dataset,metrics,runner}.py`; `backend/tests/evaluation/{test_export_baseline,test_dataset,test_metrics,test_runner}.py`; `backend/evaluation/{README.md,manifest.example.json}` | Narrow `.gitignore` private-artifact entry; `docs/PM_BRIEF.md`, `docs/hyperion_master_execution_plan.md`, `CLAUDE.md` (central integration owner incorporates factual updates) |

`profile/`, `recommender/`, `decision/` in the Modify column mean `backend/src/hyperion/…`. R touches no HTTP route while D is implementing run/legacy adapters. U lane owns `frontend/src/lib/api.ts` and all rendering; R provides the typed decision/reason contract for U to mirror.

## Cross-lane contracts to settle before R1/R2 merge

R owns `recommender/contracts.py`. D owns `profile/contracts.py`, `preferences/contracts.py`, run API schemas/storage and repositories. Define these as immutable dataclasses; serialize via D's DTOs rather than importing HTTP models into pure scoring.

```python
# D: profile/contracts.py
@dataclass(frozen=True)
class ProfileSnapshot:
    snapshot_id: UUID
    profile_version: str   # sha256(auth_generation,builder_version,ingestion_revision,
                           # catalog_version,UTCday,timezone,declared_input_revision)
    profile: PlayerProfile
    builder_version: str
    ingestion_revision: int
    catalog_version: str

# R: recommender/contracts.py; aliases exported from this module
Mode = Literal["similar", "playstyle", "mood"]
Channel = Literal["familiar", "recent", "compatible", "interest", "explore", "backlog"]
Strength = Literal["unknown", "limited", "supported"]

@dataclass(frozen=True)
class PilotFlags:
    achievement_semantics: bool = False
    series_intelligence: bool = False

@dataclass(frozen=True)
class RunContext:
    available_minutes: Literal[15, 30, 60, 120] | None = None
    energy: Literal["low", "medium", "high", "any"] = "any"
    social: Literal["solo", "coop", "competitive", "any"] = "any"
    discovery: Literal["familiar", "balanced", "adventurous"] = "balanced"

@dataclass(frozen=True)
class RunRequest:
    request_id: UUID
    mode: Mode
    context: RunContext
    as_of: datetime       # server-assigned, timezone aware UTC
    force_refresh: bool = False

@dataclass(frozen=True)
class ContextAssessment:
    field: Literal["available_minutes", "energy", "social", "discovery"]
    requested_value: str | int | None
    status: Literal["assessed", "not_assessed", "conflict"]
    reason: str
    evidence_ids: tuple[str, ...]

@dataclass(frozen=True)
class EvidenceRef:
    evidence_id: str
    kind: str            # stable controlled vocabulary from R1/R4
    source: str          # steam_library, steam_unlock, explicit_preference, user_state,
                         # catalog_tags, validated_semantics, verified_series
    app_ids: tuple[int, ...]
    observed_at: datetime | None
    sample_size: int
    coverage: float | None  # numerator/denominator both retained in detail
    strength: Strength
    detail: dict[str, object]

@dataclass(frozen=True)
class Candidate:
    app_id: int
    name: str
    embedding: tuple[float, ...]
    tags: tuple[str, ...]
    facets: tuple[str, ...]
    reviews: int
    positive_ratio: float | None
    hltb_main_hours: float | None
    owned: bool
    channels: tuple[Channel, ...]
    evidence: tuple[EvidenceRef, ...] = ()

@dataclass(frozen=True)
class RankingInputs:
    auth_generation: UUID  # session-captured expected account incarnation
    profile_snapshot: ProfileSnapshot
    preferences: PreferencesOut  # D contract; explicit facet_weights, revision
    game_states: Mapping[int, UserGameState]  # D: explicit states + provenance
    catalog_version: str
    prefs_revision: int
    state_revision: int
    feedback_revision: int
    active_dismissed_app_ids: frozenset[int]
    active_dismissal_digest: str
    library_synced_at: datetime | None
    achievement_synced_at: datetime | None

@dataclass(frozen=True)
class CandidateTrace:
    app_id: int
    pool: Literal["owned", "unowned"]
    channel_ids: tuple[Channel, ...]
    eligible: bool
    exclusion_codes: tuple[str, ...]
    base_score: float
    adjusted_score: float
    selection_score: float  # diversity-adjusted internal value
    adjustments: tuple[dict[str, object], ...]
    evidence_refs: tuple[EvidenceRef, ...]
    features: dict[str, float | None]
    catalog_snapshot: dict[str, object]

@dataclass(frozen=True)
class GeneratedItem:
    app_id: int
    rank: int
    score: float          # internal/legacy compatibility only
    verdict: str | None
    shown_reason: str
    reasons: tuple[str, ...]
    explanation: dict[str, object]
    pool: Literal["owned", "unowned"]
    section: str | None
    context_assessments: tuple[ContextAssessment, ...]

@dataclass(frozen=True)
class GeneratedRun:
    items: tuple[GeneratedItem, ...]  # max24 unique; lead/alternatives are members
    candidate_snapshot: tuple[CandidateTrace, ...]  # max300, includes rejected items
    policy_version: str
    exclusions_summary: dict[str, int]
    notes: tuple[str, ...]
    lead_app_id: int | None
    alternative_app_ids: tuple[int, ...]  # max2
    owned_app_ids: tuple[int, ...]        # max12
    discovery_app_ids: tuple[int, ...]    # max12
    context_assessments: tuple[ContextAssessment, ...]
    sampling_seed: str  # retained deterministic exploration seed
```

`PreferencesOut` supplies `revision:int,declared_input_revision:int,facet_weights:dict[str,float],timezone:str|None,typical_available_minutes:Literal[15,30,60,120]|None`; >1 is explicit interest, <1 explicit aversion, 1 neutral. Timezone is a confirmed IANA name. `declared_input_revision` changes only when timezone/typical-available-minutes declarations change. R derives interested/averse facets from one map. `UserGameState` supplies `app_id:int,revision:int,status:Literal["unknown","unplayed","playing","paused","completed","dropped","played_elsewhere"],excluded:bool,enjoyment:Literal["enjoyed","not_for_me"]|None,note:str|None,source="user_report"` with optional platform metadata. Missing state defaults to unknown/revision0. Known-played derives from playing/paused/completed/dropped/played_elsewhere but does not by itself mean completed/disliked. Want-to-play is an intent event, not a state. Do not synthesize a negative state from historical generic bad-pick feedback. D stores update provenance; R treats a user report as a user report, not an independently observed event.

Observed profile/cache version is `sha256(auth_generation,builder_version,ingestion_revision,catalog_version,UTC_as_of_day,confirmed_timezone,declared_input_revision)`. Facet-only preferences and game-state changes rerank from unchanged observations without recomputing them. Recommendation cache version additionally contains full preferences/state revisions, active-dismissal digest, mode/context and ranking config/version. Never put the current clock instant in request idempotency hashing. Account generation scopes both caches even when erased/recreated accounts have reset counters and the same Steam ID.

D1 creates `User.auth_generation:UUID` once per account incarnation and captures it in Redis sessions, `CurrentUser`, sync jobs and run work. The wire `/me.account_incarnation:string` aliases this internal UUID. R receives the session-captured value in `RankingInputs.auth_generation`; D3 carries it as `expected_auth_generation` through generation and finalization, then compares current User under its commit lock before saving/charging. Missing user or a different generation aborts; never replace the expected value with a fresh post-generation lookup. An old in-flight run or old Redis session cannot become valid after erase/relogin creates the same Steam ID, even if Redis cleanup fails.

Public D request is exactly `{request_id, mode, context, force_refresh:false}`; `as_of` exists only on the internal R request and is assigned by D **after** idempotency lookup. It is excluded from the request payload fingerprint and does not introduce clock instability on replay. No surface or display limit affects the new run cache/candidate policy. D projects IDs into `lead`, `alternatives`, `owned`, `discovery` item objects. One lead and up to2 alternatives; up to12 owned and12 discovery detail items, with at most24 distinct app IDs in the saved item set. Lead and alternatives must be members of that set. Mode/context/correction changes use deterministic version-key generation or cached runs for free; only an explicit successful force refresh consumes quota. R does not perform quota mutations.

Sampling seed contract: normal `force_refresh=false` uses `sha256(auth_generation, deterministic_ranking_version_key, "ordinary")`, where the version key includes observed profile/catalog/builder versions, full preferences/state revisions, active-dismissal digest, UTC day, mode/context and policy config. It excludes request_id and clock instant so normal cache misses/retries do not secretly reroll. A new forced request uses `sha256(auth_generation, deterministic_ranking_version_key, "forced", request_id)`; it bypasses ordinary version-key reuse and actually resamples the exploration channel. Store the chosen seed in GeneratedRun/D3 run config. Same forced request ID/payload replays the saved run with the same seed and one charge; a new forced request ID changes seed. If the eligible universe is exhausted the output may coincide despite resampling; do not promise every refresh yields a new game.

D migration requests: versioned profile JSON with evidence/provenance; immutable runs and bounded candidates; run-item linkage for feedback; typed explicit user game states; versioned facet interests/avoids; catalog version and user ingestion/state/feedback revisions. R5 later requests achievement schemas, versioned multi-label annotations and verified typed series edges. D decides migration ordering/names and rejects incompatible storage shapes before execution. No R task assumes schema exists until D's disposable-database migration tests pass.

`CandidateTrace.catalog_snapshot` includes the bounded scoring projection: name, tags/facets, embedding384 or null, review count/ratio, HLTB catalog value, ownership and verified semantic/series inputs with versions. `features` retains actual component values including missing values, rather than only final scores. Limit tag/facet/label lengths/counts at DTO boundaries. This allows replay against changed catalog rows without copying the whole user library into every event. ProfileSnapshot retains anchor/evidence inputs; D's artifact store owns retained source snapshots.

Avoid an import cycle: `profile/models.py` uses postponed annotations and `if TYPE_CHECKING: from hyperion.recommender.contracts import EvidenceRef`; no runtime import of ranker contracts. `profile/evidence.py` imports `PlayerProfile` only under TYPE_CHECKING for projection annotations; builder imports actual evidence dataclasses after module initialization. `PilotFlags` is defined in R2 contracts before R3 uses it; R5 implements the flagged behaviour, not the type. D populates successful source timestamps in RankingInputs, never a failed-fetch/render timestamp.

Dismissal contract from D4: `dismissed` carries reason not_tonight/not_interested/wrong_subgenre/wrong_combat_style/too_old/already_known/already_played_elsewhere/other/null and scope this_run/until_tomorrow. Default this_run hides only the current served view and selects next lead from retained stored items; immutable saved evidence stays unchanged. Until_tomorrow digest enters the version/cache key, expires at next midnight in confirmed timezone else UTC, and excludes those app IDs until expiry. No dismissal writes permanent exclusion or facet preference. Permanent correction is a separate explicit D2 update. Natural expiry changes digest without requiring a worker revision bump.

### R1: Replace invented traits with versioned evidence (1.5–2.5 days)

**Files:** R1 row above. Consumes normalized owned-game/unlock/catalog rows from existing builder; D supplies ingestion revision/catalog version at snapshot boundary. Produces `PlayerProfile.evidence:tuple[EvidenceRef,...]`, `interest_anchors:tuple[TasteAnchor,...]`, `profile_schema_version="evidence-v1"`; the internal legacy fields may remain for deserializing old snapshots but are excluded from scoring/public copy.

Public evidence projection for U/D is `profile/evidence.py::profile_evidence_out(profile, profile_version)->dict[str,object]`; test that embeddings/internal scores never enter it:

```json
{
  "schema_version":"evidence-v1","profile_version":"sha256-version",
  "observations":[
    {"id":"unlock_burst_count","label":"Observed unlock bursts","value":352,
     "unit":"bursts","source_class":"observed","sample_size":831,"eligible_count":null,
     "coverage":null,"source":"steam_unlock","observed_at":null,
     "time_coverage":{"from":null,"to":null},"computation_version":"evidence-v1",
     "limitations":["Unlock bursts do not measure play sessions"]},
    {"id":"measured_session_duration","label":"Session duration","value":null,
     "unit":"hours","source_class":"unknown","sample_size":0,"eligible_count":null,
     "coverage":null,"source":"none","observed_at":null,
     "time_coverage":{"from":null,"to":null},"computation_version":"evidence-v1",
     "limitations":["Measured session boundaries are unavailable"]}
  ],
  "interests":[{"facet":"tactical_rpg","source":"explicit",
    "supporting_title_count":0,"evidence_ids":["pref:revision:facet"]}],
  "unavailable":["session_duration","difficulty_preference"]
}
```

Counts illustrate the supplied audit, not runtime constants. `value` is number/string/null; `source_class` is observed/declared/inferred/unknown. Coverage requires a known eligible denominator. Interest source is observed_play/explicit. Actual observation/time coverage dates replace null only when recorded; do not use render time. This contract distinguishes user declarations from telemetry. R1 publishes a synthetic version of this JSON as `docs/contracts/fixtures/evidence-v1.json`; U2 consumes it directly, and D's `private-api-v1.json` profile evidence references the same schema. R1 contract tests load the fixture and compare producer keys/types so frontend and backend cannot both pass against unrelated mocks.

- [ ] Write failing tests in `test_evidence.py` using timezone-aware fixed dates. Define `describe_unlock_bursts(events, as_of)` in `profile/evidence.py` and pin the actual observations:

```python
def test_single_unlock_does_not_measure_a_session():
    now = datetime(2026, 10, 15, tzinfo=UTC)
    result = describe_unlock_bursts([(10, now)], now)
    assert result["burst_count"] == 1
    assert result["single_unlock_bursts"] == 1
    assert result["observed_spans_seconds"] == (0.0,)
    assert result["session_duration_hours"] is None

def test_unlock_gap_does_not_imply_bounce():
    now = datetime(2026, 10, 15, tzinfo=UTC)
    events = [(10, now - timedelta(days=120)), (10, now - timedelta(days=100))]
    result = describe_unlock_bursts(events, now)
    assert "bounced" not in result
    assert "completed" not in result
    assert result["session_duration_hours"] is None
```

- [ ] Run `uv run pytest tests/profile/test_evidence.py -q` from `backend`; expect missing function/import failure before implementation.
- [ ] Implement observed burst metadata using existing same-game 3h clustering, excluding future/zero timestamps and counting rejected records; delete duration floor/tail use. Rename internal inference documentation to unlock-burst analysis. A three-hour grouping rule defines a burst, never an actual play session. Its observed span is not an estimated session length.

```python
def describe_unlock_bursts(events, as_of):
    valid = sorted(set((app, ts) for app, ts in events if ts.year >= 2009 and ts <= as_of))
    bursts = cluster_sessions(valid)
    return {
        "burst_count": len(bursts),
        "single_unlock_bursts": sum(b.unlocks == 1 for b in bursts),
        "observed_spans_seconds": tuple((b.ended_at - b.started_at).total_seconds()
                                        for b in bursts),
        "session_duration_hours": None,
        "rejected_event_count": len(events) - len(valid),
    }
```

- [ ] Change builder evidence: `achievement_unlock_ratio` uses achieved/known eligible achievements with denominator and coverage; `rare_unlock_exposure` describes observed global percentages without difficulty wording; `library_engagement_breadth` describes >30min games/owned games without retention wording. Recent activity ratio is activity share, not taste drift. Event weekday/hour distributions count observed unlock events/bursts and identify UTC/source coverage; local labels require the user's confirmed IANA timezone and conversion from raw UTC timestamps, never hardcoded offsets. Unknown timezone omits local claims. Never claim a preferred playing time or schedule from unlocks. Zero denominators produce `None` and unknown, not a preference value of zero.
- [ ] Define `TasteAnchor(app_ids:tuple[int,...], embedding:tuple[float,...], tags:tuple[str,...], source:Literal["lifetime","recent","interest"], evidence_ids:tuple[str,...])` in `profile/evidence.py`. Accumulate tags from **all** supported positive-playtime games. Keep centroid as the familiar baseline, plus up to eight distinctive tag-group anchors and one recent anchor; sort source games by app_id to make the snapshot deterministic. Bound each title's anchor weighting to `log1p(minutes)` so one 10,000h title cannot erase every minority interest; keep raw observed minutes in evidence and baseline raw-minute weighting in R6 ablation. Apply IDF only to tag selection as before. Explicit interests are supplied later by preferences, not invented from ownership.
- [ ] Add builder regression with eleven supported played titles: the eleventh has an RPG tag absent from the top ten, and remains in the tag evidence/anchor set. Add empty/private library and duplicate/future unlock tests; assert unavailable durations and ratios are unknown and no embedding leaks into the public projection.
- [ ] Update old trait tests that asserted fabricated duration to assert observed spans/unknown instead; keep a test that the 192 single-unlock/160 multi-unlock synthetic fixture never yields a measured 30-minute median. Run `uv run pytest tests/profile -q`; expect all profile tests green.
- [ ] Coordinate D snapshot invalidation: bump `builder_version` and schema version; rebuild after ingestion, builder/catalog change, UTC as-of day, confirmed timezone or declared-profile revision change; retain old snapshots for old runs. Facet-only corrections and game-state updates invalidate ranking, not unchanged observation computation. Existing saved outputs must not be reinterpreted under new semantics. Add a builder-call-count test: facet/state correction changes the next ranked run while builder calls stay constant; declaration/data-version change adds one build. Review before committing a self-contained R1 branch.

**Acceptance:** No candidate score/reason consumes fabricated session duration, rarity-as-difficulty or achievement-gap-as-bounce. Missing observations are visible. R1 alone does not claim recommendation improvement.

### R2: Retrieve candidates through multiple auditable channels (2–3 days)

**Files:** R2 row; consumes R1 anchors and D preferences. Produces `retrieve_candidates(session, inputs:RankingInputs, request:RunRequest)->tuple[Candidate,...]` in `channels.py` and shared retrieval helpers in `retrieval.py`.

- [ ] Write pure retrieval merge tests against `merge_channels(channels:Mapping[Channel,Sequence[Candidate]], cap:int=300)->tuple[Candidate,...]`. Use a local `candidate(app_id, channel)` factory returning `Candidate(app_id,str(app_id),(1.0,0.0),("RPG",),(),100,.8,None,False,(channel,))`.

```python
def test_minority_interest_survives_familiar_overflow():
    familiar = [candidate(i, "familiar") for i in range(1, 201)]
    interest = [candidate(999, "interest")]
    merged = merge_channels({"familiar": familiar, "interest": interest}, cap=20)
    assert 999 in {x.app_id for x in merged}
    assert len(merged) == 20

def test_duplicate_preserves_channel_provenance():
    merged = merge_channels({"familiar": [candidate(1, "familiar")],
                            "recent": [candidate(1, "recent")]})
    assert len(merged) == 1
    assert merged[0].channels == ("familiar", "recent")
```

- [ ] Run `uv run pytest tests/recommender/test_channels.py -q`; confirm failure before implementing.
- [ ] Implement round-robin union in stable channel order, joining duplicates by app_id and retaining every source/evidence reference. Balanced raw retrieval quotas: familiar100, recent40, compatible40, interest40, explore20, backlog60; canonical deduplicated cap300. Discovery=familiar uses familiar120/explore0, adventurous uses familiar80/explore40; other bounds stay fixed. Store quota map in trace. Legacy display limits never change quotas. A source returning fewer candidates does not change another source's scoring rule. These resource/fairness hypotheses require R6 evaluation; they are not empirically optimal weights.
- [ ] Familiar channel queries lifetime centroid and distinct supported anchors. Recent queries recent centroid only when present and successful library sync is within24h; at24h–7d mark stale and use lifetime fallback with no present-tense claim; beyond7d omit recent channel entirely. Compatible uses **available shared observables**: mode tags/facets present both in observed-play history and catalog; structured achievement labels are unavailable until R5 validation. Describe V1 compatibility as catalog-attribute overlap, not validated behavioural intelligence. Do not call HLTB short-session fit. If catalog lacks required fields, compatible returns no candidates and an explicit coverage note.
- [ ] Interest channel queries each explicit interested facet through `decision.facets.extract_facets`/tag indexing, with a deterministic review-count/app_id order. Explore takes a reproducible sample of eligible supported catalog rows outside the first familiar page using the stored ordinary/forced `sampling_seed` contract above; bounds repeatability/cost and allows long-tail items. Low-review items may enter explore with a `limited_catalog_evidence` note; review count is catalog evidence, not preference or difficulty. Never fetch the entire catalog in application memory. Test ordinary requests with different IDs but identical versions/context produce identical seeds/candidates; forced different IDs produce different seeds; same forced ID/payload replays identical output. Use a synthetic sufficiently large exploration universe to assert changed sampling, separately testing a one-item universe may legitimately return the same item.
- [ ] Backlog channel fetches owned catalog rows up to60 ordered by explicit facet interest, least played, then app_id. It does not exclude via half-HLTB or inactivity. Catalog rows without embeddings can still enter explicit interest/backlog tag scoring; absent embedding is missing similarity evidence, not automatic rejection. Current social context uses catalog solo/coop/competitive capability only; unknown capability is not false fit. Available_minutes/energy are stored but not_assessed in V1 because no measured per-session or energy-demand attributes exist.
- [ ] Pin missing-channel allocation: recent absent/stale transfers its40 request slots to familiar only if a lifetime anchor exists; compatible absent transfers its40 to explicit-interest if any, otherwise familiar; interest absent transfers its40 to familiar; if no lifetime anchor, transferred slots go to catalog-only exploration even for familiar discovery, clearly labeled fallback. Backlog absent transfers nothing because ownership cannot be invented. Explore/fallback selects up to120 unowned catalog rows by deterministic seeded hash/review evidence, with known exclusions removed. All transfers remain within300 canonical candidates and do not increase displayed12+12 caps. With no profile, no declarations and no catalog, return empty with `no_usable_evidence`; with catalog but no personal evidence, show exploratory/limited items and explicit fallback notes. Add tests pinning each transfer and no-slot-overflow.
- [ ] Add adapter test with a fake repository recording query vectors: lifetime `[1,0]`, recent `[0,1]`, RPG anchor distinct; assert recent and RPG calls occur. Add no-playtime but explicit-interest test: returns candidates rather than hard 404. Add identity merge and excluded-ID filtering in SQL plus policy recheck tests. Execute `uv run pytest tests/recommender/test_channels.py tests/profile/test_embedding.py -q`.
- [ ] Record channel coverage, latency/query count and rejection count in traces. Review R2 with R3 contracts before commit; do not enable new candidates in live output until R3 central policy is ready.

**Acceptance:** Retrieval changes with recent context and explicit minority interests; all returned sources are traceable; candidate cap and SQL bounds hold; output length never changes the canonical pool.

### R3: Share ranking, preferences, exclusions and series policy (2.5–4 days)

**Files:** R3 row. `pipeline.py` produces `rank_candidates(candidates:tuple[Candidate,...], inputs:RankingInputs, request:RunRequest, flags:PilotFlags, *, affinity:AffinityProjection|None=None)->tuple[CandidateTrace,...]`. The canonical generator supplies the verified immutable `RetrievalResult.affinity` already computed by R2b. Without that keyword the pure compatibility path supports explicit declarations only; observed source affinity is unavailable, never reconstructed from stale aggregate vectors. See the implementation coordinator seam ruling. `run_adapter.py` exports `async generate_ranked_run(session, steam_id:int, request:RunRequest, inputs:RankingInputs)->GeneratedRun`, called by D `recommendation_runs/service.py`. No profile rebuild or preference read inside the generator.

- [ ] Add policy tests with the R2 `candidate` factory. `CandidatePolicyFacts` contains `explicit_state:str|None`, `excluded:bool`, `enjoyment:Literal["enjoyed","not_for_me"]|None`, `averse_facets:tuple[str,...]`, `interested_facets:tuple[str,...]`, `playtime_minutes:int|None`, `last_played:datetime|None`, `hltb_main_hours:float|None`, all defaulting to None/False/empty tuples. Map D state without inferring dislike from dropped. `eligibility(candidate, facts)->tuple[str,...]` returns exclusion codes; neutral observations return no codes.

```python
def test_inactive_half_hltb_is_not_completed_or_disliked():
    facts = CandidatePolicyFacts(playtime_minutes=600,
        last_played=datetime(2020, 1, 1, tzinfo=UTC), hltb_main_hours=20.0)
    assert eligibility(candidate(10, "backlog"), facts) == ()

@pytest.mark.parametrize("facts,code", [
    (CandidatePolicyFacts(excluded=True), "explicit_exclusion"),
    (CandidatePolicyFacts(explicit_state="completed"), "explicit_completed"),
    (CandidatePolicyFacts(explicit_state="played_elsewhere"), "reported_played_elsewhere"),
    (CandidatePolicyFacts(enjoyment="not_for_me"), "reported_not_for_me"),
])
def test_explicit_state_blocks_actionable_pick(facts, code):
    assert eligibility(candidate(10, "interest"), facts) == (code,)

def test_dropped_does_not_mean_disliked():
    assert eligibility(candidate(10, "backlog"),
        CandidatePolicyFacts(explicit_state="dropped")) == ()
```

- [ ] Run `uv run pytest tests/recommender/test_policy.py -q`; require failing import/function tests first.
- [ ] Remove unsupported scorer components: session/HLTB fit, review-ratio completion/difficulty match, HLTB-presence stickiness match, dropped-curve penalty and candidate-independent timing bonus. Retain honest similarity/tag/facet overlap components with named evidence IDs. Initial scoring uses no newly trained weights: Similar orders by maximum supported anchor cosine; Playstyle by supported tag/facet overlap then cosine; Mood by recent cosine then lifetime fallback. Use stable tuple ordering and map it to internal ordering values for MMR; publish the exact order policy as `evidence-v1`. Do not silently preserve the old 80/20 claim after removing its components.
- [ ] Apply explicit exclusions/completed/played_elsewhere/not_for_me reports first; apply versioned explicit facet preferences to nonnegative similarity/overlap components before ranking; cap aggregate preference multiplier to `[0.25,4]` and disclose each factor internally. Explicit interested facets cannot undo direct game states; the user must change the state. Playing/paused/dropped may receive resume suggestions with truthful status. Explicit interested preferences **do** override inferred low-affinity/old-series soft adjustments. Facet weights below1 are soft aversions, not hard genre exclusions. No generic bad_pick/not_interested event becomes a whole-genre ban.
- [ ] Implement shared deterministic order: eligibility → mode evidence features → explicit preference adjustments → validated series adjustments (identity while pilot off) → canonical internal rank → diversity/edition grouping → projection. Maintain owned/unowned presentation pools but do not normalize a pool and interpret its maximum as certainty. MMR selection acts on all eligible canonical candidates and stable app_id tie breaks; candidates with missing embeddings use no similarity penalty rather than calling `max()` on an empty iterator. Preserve typed ownership and source evidence. Canonical output stores at most24 distinct items, with lead/up to2 alternatives drawn from those items and detail lists capped12 owned/12 discovery. No surface argument exists in generation.
- [ ] Have `engine.run_recommendation` and `decision.service.build_decision_report` become thin compatibility wrappers around `generate_ranked_run`/D run service. Remove `_score_pool`, `_top3_played_embeddings`, `_apply_preferences` and duplicate heuristic definitions after both callers use the shared equivalents. D owns route wiring; do not race-edit route files. `decision/preferences.py` becomes a compatibility adapter to the persisted preference snapshot; remove the hardcoded user registry after D's reviewable seed import is complete.
- [ ] Add parity tests: format the same generated run through both compatibility surfaces; assert overlapping app_ids have identical candidate base/adjusted score, exclusion codes, preference factors and evidence refs. Legacy limit5 versus20 has identical complete candidate snapshot; only projected items differ. Assert a changed explicit preference revision changes MK-like fixture ranking in **both** surfaces; use synthetic tags, no per-person expected ordering. Assert lead/alternative IDs are members of items, at most24 unique items and at most12 per owned/discovery detail list.
- [ ] Add tests for equal scores/single candidate/no embedding, all candidates excluded, all completed, and playing/paused/dropped states. Add contradictory generic feedback and explicit positive preference case: generic feedback has no implicit suppressive effect. Context tests: available_minutes30 with HLTB10h remains not_assessed; low energy remains not_assessed; solo request against verified multiplayer-only capability returns conflict, absent capability returns not_assessed. Conflict cannot silently become assessed after diversity. Run `uv run pytest tests/recommender tests/decision/test_service.py tests/decision/test_preferences.py -q`, then `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`.
- [ ] Add dismissal boundary tests: this_run changes only projected lead/alternatives from saved candidates, not saved serialized evidence; until_tomorrow blocks the app until the confirmed-zone next midnight then re-admits it using a new active-dismissal digest; repeated idempotent dismissal never doubles state changes; permanent exclusion remains separate. D owns event/database/idempotency tests; R owns pure eligibility/projection/time-boundary tests. Run `uv run pytest tests/recommender/test_policy.py tests/recommender/test_pipeline_parity.py -q`.
- [ ] Add the R/D fencing integration test in `test_pipeline_parity.py` using D3's disposable database fixture: pause `generate_ranked_run` after capturing generationA; erase account; recreate same Steam ID with generationB and reset revisions; release generatorA. Assert finalization rejects the stale generation, creates no run/event/quota charge and cannot serve data via generationB's cache. Assert an old Redis session remains rejected even if cleanup is deliberately made to fail. D3 owns lock/transaction implementation; R ensures its adapter never drops or replaces the expected generation. Run `uv run pytest tests/recommender/test_pipeline_parity.py -q` with the disposable DB service running.
- [ ] Gate merge on D adapter integration and frozen before/after top20 per mode. Store traces locally with IDs redacted in shareable review reports. Commit R3 after policy review; keep `recommendation_policy_version` set to the reviewed version, not arbitrary runtime tuning.

**Acceptance:** A common candidate receives identical policy across surfaces; exclusions/preferences cannot be bypassed by small source pools, display limits, modes or exploration. No unexplained manual tuning for the author or friend-stage users.

### R4: Make verdicts and reasons reflect actual evidence (1.5–2.5 days)

**Files:** R4 row. Produces `DecisionEvidence` in `decision/evidence_rules.py`, `classify_evidence(evidence:DecisionEvidence)->DecisionAssessment`, and `render_reason(refs:tuple[EvidenceRef,...])->str`. R updates internal schemas; U mirrors public fields and D serializes/saves them.

- [ ] Define `DecisionEvidence(owned:bool, explicit_state:str|None, has_affinity:bool, affinity_refs:tuple[EvidenceRef,...], catalog_coverage:float|None, excluded:bool=False, enjoyment:Literal["enjoyed","not_for_me"]|None=None)` and `DecisionAssessment(verdict:Verdict, evidence_strength:Strength, reason_codes:tuple[str,...])`. Test that rank does not create confidence:

```python
def test_one_relative_winner_is_not_supported_evidence():
    ev = DecisionEvidence(False, None, False, (), None)
    result = classify_evidence(ev)
    assert result.verdict == Verdict.WAIT_FOR_SALE
    assert result.evidence_strength == "unknown"

def test_inactivity_has_no_bounce_reason():
    ev = DecisionEvidence(True, None, True, (), .8)
    result = classify_evidence(ev)
    assert result.verdict == Verdict.PLAY_NEXT
    assert "bounce" not in " ".join(result.reason_codes)
```

- [ ] Run `uv run pytest tests/decision/test_evidence_rules.py -q` and verify failure before implementing.
- [ ] Implement classifier using direct facts: reported played_elsewhere → `ALREADY_PLAYED_RISK`; excluded/not_for_me → `LIKELY_BOUNCE` **only in optional review/history projection**, with "You excluded this"/"You reported this was not for you" wording, excluded from actionable output; explicit completed → history only; dropped alone never creates bounce. Owned eligible supported affinity → `PLAY_NEXT`; unowned eligible supported affinity → `BUY_OR_WISHLIST`; unknown/limited evidence → `WAIT_FOR_SALE` compatibility enum with honest "Worth exploring"/"Wishlist for later" copy. New owned limited-evidence output uses "Explore your backlog" rather than purchase CTA. Keep enum wire values while separating section/action semantics in DTO; do not change historical rows.
- [ ] Evidence strength is about support: `supported` requires either an explicit relevant preference or at least two distinct observed played-game anchors sharing the cited facet; `limited` requires one cited observable source; `unknown` has no affinity source. Publish `sample_size`, source count, coverage numerator/denominator independently. These thresholds define wording, not predictive accuracy. Multiple unlocks in one title are not multiple independent titles. Coverage never defaults to100% when denominator unknown.
- [ ] Render reasons by stable codes and actual evidence refs: `explicit_interest` → "You asked for tactical RPGs"; `played_tag_overlap` → "Shares tactical RPG tags with [cited played titles]"; `recent_similarity` → "Similar to [cited recently played title]"; `exploration` → "An exploratory pick outside your usual shortlist; evidence is limited". Attach citations/app IDs/provenance to each. Do not use language like "you play online" from ownership or a store tag. Unknown optional risk/best-time returns null; remove inference from text substrings, dropped curves and unlock-time peaks.
- [ ] Add truthfulness tests: arbitrary `reasons=["genre penalty", "ranked champion"]` cannot create a risk/mode trait; changing strings leaves assessment unchanged. Positive review ratio cannot produce difficulty/achievement reason. HLTB can display "Estimated main-story length ~20h (catalog estimate)" as factual metadata only. A missing explicit/verified cross-platform source cannot create already-played risk.
- [ ] Narrator receives only the selected saved run item and validated evidence projection through D's trusted lookup, not caller-supplied scores/reasons. In the first private release, narration may be disabled while canonical item lookup is wired; the core deterministic explanation remains complete. Add a test that unsupported terms cannot enter narrator evidence payload, and coordinate U copy removal of probability/price certainty and legacy confidence chips.
- [ ] Run `uv run pytest tests/decision tests/recommender/test_explanation.py -q`; then inspect frozen top20 explanations for every mode and both surfaces. Review every displayed factual claim against a referenced source record; output a failure list, not a subjective quality score. Commit the reviewed R4 change with the revised contract.

**Acceptance:** Every substantive claim has typed evidence; a lone normalized winner never becomes HIGH confidence. Session suitability, difficulty, completion, bounce and online-play claims do not appear without corresponding data. Saved run explanations remain unchanged after preference/catalog/code revisions.

### R5: Validate achievement semantics and series pilots before scoring (4–7 days, conditional)

**Files:** R5 row. D owns all pilot storage migrations. Consumes persisted achievement schemas and verified catalog identity mappings when available. Produces versioned multi-label evidence/typed series relations; `PilotFlags(achievement_semantics:bool=False, series_intelligence:bool=False)` gates ranking contributions separately. These flags do not gate the R1–R4 corrections.

- [ ] Freeze a roughly30–50-title pilot manifest selected across the user's relevant fighting, strategy and RPG interests plus contrasting examples. Include missing/hidden schemas and ambiguous edition/series cases. Split by game/franchise, never individual achievements, into annotation-development and untouched validation groups; record app IDs and sha256 source/prompt/taxonomy versions. Fetch only pilot schemas with resumable Steam calls after D's storage seam exists. No automatic whole-catalog job.
- [ ] Define a multi-label `AchievementAnnotation(api_name:str, labels:tuple[str,...], status:Literal["accepted","unknown","disputed"], source:Literal["rule","model","human"], taxonomy_version:str, classifier_version:str, evidence_text:str, reviewed:bool)`. Allowed labels: online-competitive, online-coop, local-multiplayer, story-campaign, collectible-completion, difficulty-challenge, grind-mastery, exploration, speedrun. Empty labels is unknown; hidden/missing text receives no story prior. Disagreement is disputed until resolution; the LLM never wins by default.
- [ ] Write failure tests before implementation. `validate_annotation` returns a normalized annotation; `aggregate_mode_evidence(unlocks, annotations)` returns `dict[str,tuple[int,int]]` as unique supporting titles and eligible titles, excluding unknown/disputed:

```python
def test_hidden_without_text_is_unknown():
    out = classify_achievement(name="???", description="", hidden=True)
    assert out.labels == ()
    assert out.status == "unknown"

def test_multilabel_is_preserved():
    out = classify_achievement(name="Ranked partners",
        description="Win ten ranked online matches with a friend", hidden=False)
    assert set(out.labels) == {"online-competitive", "online-coop"}

def test_locked_achievement_is_not_player_mode_evidence():
    assert aggregate_mode_evidence([], {"ranked": accepted_online_annotation()}) == {}
```

Define `accepted_online_annotation()` in that test file by constructing the annotation dataclass with accepted status, online-competitive label, rule source, fixed versions/text and reviewed=True. Treat the multilabel phrase as a controlled synthetic taxonomy test, not proof all real games' descriptions are unambiguous.

- [ ] Run `uv run pytest tests/catalog/test_achievement_semantics.py tests/profile/test_mode_evidence.py -q`; implement conservative high-precision rules and schema validation. Optional model labeling is a separate user-approved bounded pilot batch with token/cost estimate and hard maximum spend; missing credentials leaves status unavailable. Store model output as a proposal with source/prompt/version, not truth.
- [ ] Human-review held-out text at title/franchise level before any scoring: initial pilot hypothesis is precision≥.85 for online-competitive/online-coop individually on at least30 positive examples per evaluated class; report precision/recall, counts and Wilson intervals, unknown/disputed rate and title coverage. These thresholds are pre-registered safety hypotheses, not validated performance or proof of generalization. If the pilot lacks enough positives, mark insufficient evidence and keep the flag off. Deduplicate near-identical achievement templates across splits. Author-profile visibility is a product check, not the validation metric.
- [ ] For series, define `SeriesEdge(source_app_id:int,target_app_id:int,relation:Literal["sequel","remaster_of","remake_of","edition_of","collection_contains","spinoff_of"],source:str,verified:bool,observed_at:datetime,version:str)`. IGDB mapping may be a source if credentials and coverage exist; otherwise use a tiny versioned manually reviewed overlay with provenance URLs/data and no claim of catalog-wide support. Name regex may propose edges but never verify or score them. Non-mainline entries have no arbitrary numeric position.
- [ ] Write `series_adjustment(candidate_id:int,explicit_interested:bool,edges:tuple[SeriesEdge,...],played_ids:frozenset[int])->tuple[float,str|None]` tests: no verified edge→`(1,None)`; explicit positive→identity; older unrelated/unknown→identity; a remaster of a played game→identity with edition context; sequel→identity with forward context. Do not implement fixed age/gap decay or community-active claims without measured liveness. Initial pilot adds reasons and edition grouping; a negative sequel/old-entry factor requires separate validated preference outcome evidence.
- [ ] Run `uv run pytest tests/catalog/test_series_relations.py tests/recommender/test_pilot_policy.py -q`; execute R6 ablations `baseline`, `semantics`, `series`, `both` on the frozen dataset. Each flag remains off unless quality improves without preference/explanation regressions. Document low coverage explicitly; rollback independently disables the flag and restores the last reviewed policy version; old saved runs retain original annotations/edge versions.

**Acceptance:** Multi-label/unknown/provenance survive end to end; only unlocked accepted labels affect player mode evidence; title-held-out evidence precedes any semantics scoring; older entries are not uniformly worse; edition/remaster claims use typed verified relationships. No claim that the thesis is proven by the author's hand-selected examples.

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

## Sequence, flags and rollback

1. P0 source/DB selection → **R6a independent schema0009 exporter and completed dated manifest before D1 migrations/fresh sync or R1/R2 behaviour changes** → D1/R2a reviewed contracts → R1 evidence (D can build cache/state persistence in parallel) → R2 channels → R3 shared policy with D run persistence → R4 explanations with U rendering → R6b technical replay → M2 → R6c real study. R6a never waits for D5 export or new profile/run tables. Baseline capture cannot be deferred until after migrations, refreshed data or corrections change it.
2. R5 begins only after the private pipeline is useful and R6 baseline exists. Annotation and series pilots can proceed independently once D migrations exist; they do not delay fixes to unsupported claims.
3. `recommendation_policy_version` is a server deployment allowlist (`legacy`, `evidence-v1`), captured in every run. `achievement_semantics_enabled=false` and `series_intelligence_enabled=false` default off. U never submits ranking flags. Enable pilots only for the private evaluation cohort with immutable policy versions.
4. Rollback pilots independently to off. If `evidence-v1` runtime fails, serve previously saved runs with version/date and offer retry; do not silently fall back to unsupported legacy explanations. If temporarily reverting a ranking deployment, retain R1/R4 truthfulness corrections and explicit exclusions. D uses additive migrations with old snapshots/runs readable; never drop user feedback or overwrite immutable run payloads to roll back.
5. Candidate or persistence failures produce a typed unavailable result through D, retaining last saved run; empty/all-excluded is a successful empty result with rejection counts, not a recommendation failure. Empty unusable output never consumes forced-refresh quota. Missing optional catalog/semantic/IGDB data yields a coverage note, never made-up evidence.
6. D retains detailed runs/candidate/events90 days, weekly playtime365 days and current profile/preferences while account exists. R-generated snapshots include enough bounded attributes to replay rather than only a catalog-version string. Old snapshots remain while referenced by a retained run. Local R6 private exports are access-restricted, listed in deletion inventory, expire after90 days or account-erasure request and never enter Git. Public achievement annotation/series fixtures carry no personal history.

## Effort and review boundaries

R1–R4 plus initial R6: roughly **9.5–15.5 engineering days**, including meaningful tests and lane integration, excluding real-user observation, dependency provisioning and PR latency. R5: **4–7 additional days**, conditional on data/credentials/annotation availability; collecting adequate held-out labels may require more elapsed time. These are ranges, not commitments. R6's file ownership additionally includes the narrow `.gitignore` entry for private evaluation artifacts; coordinate that single shared-file change with the integration owner.

Each R task is one independently reviewable deliverable with red→green tests, trace/product read and a review packet. During authorized implementation, commit only that task's files after review; no planning-session commits occur. Do not dispatch a new reviewer per tiny 2-minute edit: use one implementer per coherent task, a focused independent review at evidence/contracts/policy boundaries, and one integrated review after D/U/R converge. When D and R touch the same integration seam, stop parallel edits and land the contract owner first.

## Plan self-review

- Scope covers profile evidence, minority/recent retrieval, behavioural compatibility constrained to available attributes, explicit preferences, exclusions, common ranking, truthful decision reasons, run lineage and evaluation; storage/routes/UI remain assigned to D/U.
- Typed interfaces match the D seam: profile version is a string, immutable snapshot ID is UUID; server controls `as_of`; both candidate and item bounds are explicit. Imports between pure contracts and persistence/API flow one way.
- R6a is independent of D5 export and captures schema0009/recorded source plus broad candidate universe before D1 mutations; all baseline artifacts use `backend/evaluation/local/2026-10-15/`. R6b is M2 technical replay; R6c begins only after M2 real release.
- Account-generation fencing survives erase/relogin with the same Steam ID and failed Redis cleanup. Observed profile keys include declared-profile revision/day/timezone but not unrelated facet/state revisions; ranking cache includes the latter corrections.
- Review Focus cases each have assigned task tests. Unknown/private/sparse input never receives invented measured traits. Source-size and normalization differences cannot alter shared policy.
- Whole-catalog paid labels, backward age-decay constants, rarity-as-difficulty and score-as-confidence from prior plans are explicitly superseded. All intelligence pilots remain conditional and independently reversible.
- The plan deliberately preserves manual user validation as a real external dependency; it does not manufacture gate success from green code checks.
