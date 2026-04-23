# Hyperion — Session Handoff

> Read this before doing anything. It's the single source of truth for where the project is right now. Update it at the end of each session.

**Last updated:** 2026-04-23 (late session, post fingerprint-width fix)
**Current stage:** Stage A engine feature-complete per spec §5. All three modes live (Similar + Playstyle + Mood), UI at `/recommend`, behavioural traits from 12.9 years of achievement unlock timestamps wired across Playstyle and Mood. Validation gate (≥3 picks acted on) is the only remaining Stage A deliverable — a user action, not a code task.

---

## Where we are

Recommendation engine is live end-to-end, backend + frontend. `POST /recommend` accepts `mode: "similar" | "playstyle" | "mood"` + `limit`, returns ranked games with human-readable reasons. UI at `/recommend` with three-tab mode toggle, skeleton loader, and typed error states. Tested locally against real Steam data (steam_id 76561198000001001).

**Architecture:**
- `backend/src/hyperion/recommender/` — five files:
  - `retrieval.py` — pgvector kNN + owned/abandoned/low-review filters
  - `scorers.py` — SimilarScorer + PlaystyleScorer + MoodScorer + ScoredGame, plus helpers (`_inferred_session_fit`, `_timing_affinity`, `_dropped_curve_penalty`, `_tag_overlap`, `_genre_alignment`)
  - `diversify.py` — normalize + MMR
  - `engine.py` — orchestrator, accepts `now: datetime | None` (defaults to now, used by Mood timing)
  - `tag_idf.py` — cached log-IDF weights over catalog tags, consumed by Playstyle
- `backend/src/hyperion/profile/` — `builder.py`, `models.py` (PlayerProfile dataclass), `embedding.py`, `traits.py`, **`session_analysis.py`** (cluster unlock timestamps into inferred sessions + behavioural traits)
- `backend/src/hyperion/routes/recommend.py` — FastAPI route, auth via `require_csrf`, rate-limited, quota-consumed
- `frontend/src/app/recommend/page.tsx` — client page with 3-tab mode toggle
- `frontend/src/components/recommendation-card.tsx` — per-pick card (cover, score, reasons, tags)
- `frontend/src/lib/api.ts` — `recommend()` helper with cookie + `X-CSRF-Token` plumbing, typed `ApiError`, 403-refresh retry
- All work on `main`. `feat/gamer-dna-card` was merged and local branch deleted; remote still exists at `origin/feat/gamer-dna-card`.

**Test state:** 227 passed, 4 skipped, 2 pre-existing failures (unrelated: `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`, `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`). Do not chase these unless asked.

---

## Catalog data quality

| | Count | % |
|---|---|---|
| Total catalog games | 19,219 | 100 |
| Embeddings | 19,219 | 100 |
| Tags | 19,219 | 100 |
| Cover URLs | 19,219 | 100 |
| Reviews ≥50 (recommendable) | 19,219 | 100 |
| HLTB main_hours | 11,529 | 60 |

Catalog is ~20k games (SteamSpy top-by-ownership). Full Steam is ~80k. Long-tail indies absent — spec §2 flags this as Stage B territory.

Tags backfilled via `python -m hyperion.catalog tag-details` (per-game SteamSpy `?request=appdetails`). ~2h wall, zero empties across 19k calls. Idempotent.

**Known gotcha:** `tag_details.py` has no DB-write retry. Docker Desktop going to sleep kills long runs silently. Job is resumable; just re-exec. Adding tenacity retry is parked as low-priority tech debt.

---

## Session highlights — what landed

### Backend engine work (all on `main`)

| Commit | What |
|---|---|
| `20e79b5` | **Mood mode** (spec §5 Mode 3) — completes the three-mode set. Scorer uses `recent_taste_embedding` (playtime_2weeks-weighted centroid) + `recent_session_profile`. Falls back to lifetime taste when no recent activity. |
| `43c818f` | **W9-10 UI** — `/recommend` page, RecommendationCard component, `api.ts` helper with CSRF plumbing. |
| `3416944` | **Catalog quality pass** — tag-details backfill, `_dedupe_by_name` kills duplicate Civ IV / LEGO Marvel entries, tag-overlap scorer component gives Playstyle per-card reason variety. |
| `3ff49fb` | **TF-IDF tag weighting** — `tag_idf.py` computes log(N/df) per tag, clamped [0.3, 3.0]. Cached per-process. Singleplayer (catalog floor, 0.405) gets de-emphasised; distinctive tags (Strategy 1.37, Anime 1.82) get amplified. |
| `81558a8` | **Genre-alignment penalty** — multiplicative 0.7 when a candidate's distinctive tag signature (top-3 by strength × IDF, excluding mode tags) has zero overlap with the user's distinctive fingerprint (IDF ≥ 0.6, excluding mode tags). `_MODE_TAGS` set: Singleplayer/Multiplayer/Co-op/PvP/PvE/MMO/etc. — describe HOW you play, not WHAT. |
| `ccb46a7` | **Behavioural traits module** — `session_analysis.py` clusters `PlayerAchievement.unlock_time` (gap > 3h = new session). Computes: inferred total_sessions + median/p90 session hours, binge_coefficient (stdev/mean), achievement_velocity, weekday + hour distributions, per-game completion-curve (rushed / steady / back-loaded / dropped), chase_gaps_days. 18 new unit tests. |
| `9a3efe0` | **Behavioural traits consumed by scorers** — replaces fake 45-min heuristic:<br>• `_inferred_session_fit` — dual-anchor fit (median × 30 and p90 × 30 as preferred game lengths), binge-weighted blend<br>• Mood gets `now: datetime` param + `_timing_affinity` (weekday × hour vs peak)<br>• `_dropped_curve_penalty` — 0.85 multiplier for 60+h games when dominant curve is "dropped"<br>• Reason text now names specific anchors: "Fits your ~30-min session style" / "Fits your occasional 3.0h-binge rhythm" / "Sundays are one of your peak play days" |
| `59c42f2` | **Genre fingerprint top-5 → top-15** — user-surfaced bug: Fighting tag sat at rank 10 in playtime-presence for a player with ~1370h of fighting games. Widening the window let Fighting, 2D Fighter, Arcade, Turn-Based, Competitive all land in the fingerprint. Five fighting games now appear in top-20 Playstyle (was zero). |

### Bug class lesson from the fingerprint fix

Tests passed. Top-5 fingerprint "looked defensible." But the algorithm was silently missing half the user's identity (4 of their top-10 played games are fighters, 1,370h combined). Only explicit user feedback ("where are the fighting games?") forced the investigation. **Unit tests prove correctness of the math, not correctness of the product.** Inspect real-user output end-to-end early, not just fixture output.

### Other fixes (earlier in session)

- `e80c2be` — seeder dedup by `app_id` before upsert, enrich uses per-worker sessions (async safety).
- `3c5d633` — pgvector array truthiness: always `cg.embedding is not None and len(cg.embedding) > 0`, never `if cg.embedding:`. Numpy arrays raise ValueError on ambiguous truth.

---

## Current recommendation quality (real user: 76561198000001001)

**Top-5 Playstyle picks after everything landed:**

| # | Score | Game | Primary reason |
|---:|---:|---|---|
| 1 | 100% | Galactic Civilizations I: Ultimate Edition | Matches your Turn-Based preference |
| 2 | 96% | Mortal Kombat 1 | **Matches your Fighting preference** |
| 3 | 90% | Tower of Fantasy (83h) | Matches your Anime preference \| Fits your 3.0h-binge rhythm |
| 4 | 86% | Marvel: Ultimate Alliance 2 | Matches your Multiplayer preference |
| 5 | 86% | Sid Meier's Civilization IV | Matches your Strategy preference |

Fighting picks now in top-20: Mortal Kombat 1 (#2), Capcom Fighting Collection (#7), Injustice 2 (#9), Street Fighter IV (#15), MvC Fighting Collection: Arcade Classics (#18). Zero CoD in top-15.

**User feedback captured across this session:**
- Halo Wars Definitive confirmed actionable interest — candidate #1 for gate check
- RE2 recommendation in earlier iteration was *not* a code bug; user played it on PS5. Steam API has zero visibility into cross-platform play. Logged as Path B item.
- User dismissed DoW III, Company of Heroes 3, Galactic Civilizations I as not interesting — they're turn-based/Civ-lineage heavy, RTS is a leap they haven't taken
- User's mental model of their own taste: "Civ + Fighters" as the two biggest categories. Algorithm now reflects that.

**Gate status:** Unclear. Halo Wars is 1 confirmed. Fighting picks are fresh — user hasn't responded to those yet. If any 2 of {Mortal Kombat 1, Capcom Fighting Collection, Injustice 2, SFIV, MvC Fighting Collection: Arcade Classics} stick, Stage A is done.

---

## PlayerProfile fields (full current schema)

```python
# Core
steam_id, computed_at, taste_embedding

# Shallow trait ratios (existing)
completionist, avg_session_hours, stickiness, recency_drift,
difficulty_seeker, genre_fingerprint (top-15), session_profile

# Recent-context (Mood mode)
recent_taste_embedding, recent_session_profile

# Behavioural traits from unlock-time clustering
inferred_total_sessions, inferred_median_session_hours, inferred_p90_session_hours,
binge_coefficient, achievement_velocity,
weekday_distribution (7 floats, Mon-Sun),
hour_distribution (24 floats, UTC),
dominant_curve_shape ("rushed" | "steady" | "back-loaded" | "dropped" | "unknown")
```

### Behavioural signature for test user (captured live from profile builder)

12.9 years of achievement-unlock data inferred:
- 352 sessions across 42 games
- Median session 0.50 h, P90 3.00 h (old `avg_session_hours` heuristic said 0.75 h — was wrong)
- Binge coefficient 0.983 — borderline spiky (short sessions with long-tail deep binges)
- Achievement velocity 1.88 unlocks/hr
- Dominant curve "steady" (not a rusher, not a back-loader)
- Sunday = 26.3% of play weight
- Hour peak 22:00-23:00 UTC (22-23:00 GMT/BST), dead window 04:00-10:00

### Top-15 genre fingerprint for test user

| # | Tag | Weight |
|---:|---|---:|
| 1 | Singleplayer | 0.125 |
| 2 | Multiplayer | 0.113 |
| 3 | Great Soundtrack | 0.098 |
| 4 | Strategy | 0.064 |
| 5 | Anime | 0.061 |
| 6 | Action | 0.061 |
| 7 | 2D | 0.056 |
| 8 | 2.5D | 0.054 |
| 9 | Arcade | 0.054 |
| 10 | Fighting | 0.054 |
| 11 | 2D Fighter | 0.054 |
| 12 | Competitive | 0.054 |
| 13 | Local Multiplayer | 0.054 |
| 14 | Turn-Based | 0.049 |
| 15 | Controller | 0.048 |

### IDF calibration table (from live `tag_idf` cache)

| Tag | IDF | Notes |
|---|---:|---|
| Singleplayer | 0.405 | floor — ubiquitous |
| Multiplayer | 1.327 | ~50% catalog coverage, not actually generic |
| Great Soundtrack | 1.905 | distinctive |
| Strategy | 1.368 | comparable to Multiplayer |
| Anime | 1.820 | distinctive |

**Lesson:** "generic tag" assumption only holds for Singleplayer in our catalog. Multiplayer and Strategy have comparable IDF. The mode-tag filter (`_MODE_TAGS`) was the real mechanism that stopped Multiplayer from dragging CoD into the top-10, not IDF alone.

---

## Retroactive play-history data sources — inventory + status

| Source | Status | Coverage for test user |
|---|---|---|
| Achievement `unlock_time` (stored + mined) | ✅ shipped | 831 events / 42 games / 12.9 yrs |
| `rtime_last_played` per game | ✅ used in builder + abandoned filter | 1 timestamp per game |
| Weekly playtime snapshots going forward | ⬜ not built | starts day we ship — no retrospective |
| Steam Year in Review 2022-2025 | ⬜ data lazy-loaded client-side, reverse-engineerable | 3-4 yrs annual granularity; covers non-achievement games |
| Steam reviews (timestamp + hrs-at-review anchor) | ❌ user wrote zero reviews | — |
| Wayback profile snapshots | ❌ zero archived | — |
| Cross-platform (PSN / Xbox / HLTB) | ⬜ user-initiated only, Stage B+ | — |

---

## Decisions locked in

- **pgvector array truthiness:** always `is not None and len(x) > 0`, never `if x:`. Don't reintroduce.
- **Top-10 playtime cap for taste_embedding:** profile builder slices to top-10 by playtime before the weighted centroid.
- **Abandoned game filter:** >2hr playtime + 90+ day inactivity excludes from candidates.
- **Mode tags are not genre signal:** `_MODE_TAGS` set hard-codes Singleplayer/Multiplayer/Co-op/PvP/PvE/MMO/Local Multiplayer/etc. Filtered out of both the candidate's signature and the user's fingerprint before genre-alignment checks.
- **Behavioural traits override heuristics when available:** `_inferred_session_fit` falls back to the legacy `session_profile` bucket only when `inferred_median_session_hours == 0` (cold-start player with no achievements). Don't re-add the 45-min constant anywhere.
- **Stage A is local-only.** No auth UX work, no Stripe, no LLM narration. Validation gate is solo — user acts on ≥3 recommendations.

---

## Infrastructure notes

- Docker Desktop hosts `hyperion-postgres` (Postgres 16 + pgvector) and `hyperion-redis`. Backend + frontend run on Windows host, not in Docker.
- `.venv` at `backend/.venv`. VS Code diagnostics often misdetect system Python (`C:\Python313`) — ignore sqlalchemy "module not found" warnings unless they surface at runtime.
- Redis is password-protected; `redis-cli` inside the container needs AUTH.
- `python -m hyperion.catalog {seed|enrich|embed|tag-details}` — all four idempotent and resumable.
- `just dev` brings up datastores + backend; `just frontend` in a second terminal for the UI. Steam OpenID login at `/auth/steam/login`.

### Running the recommender directly (no HTTP, no auth)

```bash
cd X:/Projects/Hyperion/backend
uv run python -c "
import asyncio
from hyperion.db import get_sessionmaker, dispose_engine
from hyperion.recommender.engine import run_recommendation

async def main():
    sm = get_sessionmaker()
    async with sm() as session:
        results = await run_recommendation(session, 76561198000001001, 'playstyle', limit=10)
    await dispose_engine()
    for r in results:
        reasons = ' | '.join(r['reasons'])
        print(f\"{r['score']:.3f}  {r['name']}  -- {reasons}\")

asyncio.run(main())
"
```

---

## Next session — suggested entry points

### Path A — hit the gate, then Stage B prep

1. Run `/recommend` in all three modes against your real library. Fighting picks are fresh this session — those are your best gate candidates alongside Halo Wars.
2. If ≥3 picks act-worthy, Stage A is done.
3. Stage B scope to consider: Stripe + Pro tier, LLM Taste Narrative (reads the existing reasons + behavioural fields), Sale Radar, affiliate links, public Steam OAuth UX polish, ~4x catalog expansion to full Steam (~80k).

### Path B — more engine polish

Rough priority:

1. **Structured explanation traces** — spec §5 calls for a rich `explanation` object (trait contributions, nearest-neighbor refs, score breakdown). Currently flat `reasons: string[]`. Raw data is in `ScoredGame`. Upgrade path is just a schema + formatter. Pro-tier LLM narration eventually reads this.
2. **IDF-weighted genre fingerprint** — current `compute_genre_fingerprint` ranks by raw playtime-weighted presence. If we multiply each tag's weight by its IDF before picking top-15, Singleplayer/Multiplayer drop out entirely (IDF × weight near floor), freeing slots for yet more distinctive tags. Would also make score separation sharper (current output has many games in 70-90% range because 15-entry fingerprint sums into higher absolute scores). One-function change to `profile/traits.py`.
3. **Start forward-looking weekly playtime snapshots** — scheduled task snapshots `owned_games.playtime_forever` weekly into `playtime_snapshots`. Diff week-over-week = per-game weekly playtime. Complements `unlock_time` (only fires for achievement-holders) and captures non-achievement games. Cheap: one query/week, tiny storage. After 6 months: real "what you were into in July vs December" view.
4. **Cross-platform "already played" blocklist** — user-maintained table + small UI. Caught during gate check: RE2 was recommended because user doesn't own it on Steam though they played on PS5. Half-session feature, real value for anyone multi-platform.
5. **Reverse-engineer Steam Year in Review** — `store.steampowered.com/yearinreview/{steam_id}/{year}/` renders real per-year playtime. Data is lazy-loaded client-side; needs devtools inspection to find the JSON endpoint. Annual granularity covers 2022-2025 and catches non-achievement games the `unlock_time` path misses.
6. **Mood reason enrichment** — cite specific recently-played titles the candidate resembles (mirror Similar's "Similar to 732hrs in Civ VI" pattern).
7. **Tune genre-alignment false positives** — CoH 3 and DoW III got penalised because their RTS/Wargame distinctive tags don't overlap with the user's fingerprint even though the user might enjoy them. Top-15 fingerprint expansion partially addressed this but worth re-testing. Consider loosening `_GENRE_MISMATCH_FACTOR` from 0.7 to 0.8, or checking signature overlap against a looser tag-family hierarchy.
8. **Add DB-write retry in `tag_details.py`** — Docker-sleep gotcha. Low priority.
9. **Two pre-existing test failures** — `test_invalid_steam_id_rejected[0]`, `test_dep_uses_ip_when_anonymous`. Not chased.

### Deliberately parked (Stage B+)

- Full Steam catalog expansion (~80k games) — spec §2 puts this in Stage B explicitly.
- Realtime presence polling for time-of-day — requires scheduler + consent UX + continuous call budget. Stage A single-user doesn't need it; achievement unlock_time clustering already gave us weekday + hour-of-day signal from retrospective data.
- Game-specific `GetUserStatsForGame` (Portal 2 level times, CS:GO K/D) — game-by-game, not generalisable, opportunistic only.

---

## Workflow notes

- User prefers concise answers. Don't pad with context they already have.
- User catches hand-wavy summaries — lead with real DB counts / test output, not interpretation.
- User pushes back on weak analysis — "how is there no fighting games in there?" was a product-level signal that the algorithm was silently broken for their taste. Treat user pushback as a debugging prompt, not a complaint to handle diplomatically.
- When proposing approaches, state the tradeoff plainly and give a recommendation. User will push back if it's wrong.
- Subagent-driven development (superpowers skill) worked well for the recommender implementation. Use `haiku` for mechanical tasks, `sonnet` for judgment/integration.
- **Lesson re-learned this session:** after any change that affects ranking output, run the recommender against real user data and *look at the top-10*, not just test fixtures. Multiple bugs (Fighting absence, session-length heuristic fakery, CoD overfitting) survived green test suites because nobody looked at the product output. Make it routine.
