# Hyperion — Session Handoff

> Read this before doing anything. It's the single source of truth for where the project is right now. Update it at the end of each session.

**Last updated:** 2026-04-23 (late session, post behavioural-traits)
**Current stage:** Stage A engine feature-complete per spec §5. All three modes live. Playstyle has TF-IDF + mode-tag-filtered genre-alignment. **Behavioural-trait inference from 12.9 yrs of achievement unlock_time landed — PlayerProfile now carries real session stats, binge coefficient, weekday/hour distributions, completion-curve archetype. Signals are plumbed into the profile but not yet consumed by scorers.** Validation gate (≥3 picks acted on) is still the only Stage A deliverable that isn't code.

---

## Where we are

Recommendation engine is live end-to-end, backend + frontend. `POST /recommend` accepts `mode: "similar" | "playstyle" | "mood"` + `limit`, returns ranked games with human-readable reasons. UI at `/recommend` with three-tab mode toggle, skeleton loader, and typed error states. Tested locally against real Steam data (steam_id 76561198000001001).

**Architecture:**
- `backend/src/hyperion/recommender/` — five files: `retrieval.py` (pgvector kNN + filters), `scorers.py` (SimilarScorer + PlaystyleScorer + **MoodScorer** + ScoredGame), `diversify.py` (normalize + MMR), `engine.py` (orchestrator), `tag_idf.py` (cached log-IDF weights over catalog tags, consumed by Playstyle)
- `backend/src/hyperion/routes/recommend.py` — FastAPI route, auth via `require_csrf`, rate-limited, quota-consumed
- `frontend/src/app/recommend/page.tsx` — client page with Similar/Playstyle tabs
- `frontend/src/components/recommendation-card.tsx` — per-pick card (cover, score badge, reasons, tags). Matches the DNA card aesthetic.
- `frontend/src/lib/api.ts` — `recommend()` helper with cookie + `X-CSRF-Token` plumbing, typed `ApiError`, one-shot token-refresh retry on 403.
- All work on `main`. `feat/gamer-dna-card` was merged and local branch deleted; remote still exists at `origin/feat/gamer-dna-card`.

**Test state:** 217 passed, 4 skipped, 2 pre-existing failures (unrelated: `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`, `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`). Do not chase these unless asked.

---

## Catalog data quality (the honest numbers)

| | Count | % |
|---|---|---|
| Total catalog games | 19,219 | 100 |
| Embeddings | 19,219 | **100** |
| HLTB main_hours | 11,529 | 60 |
| HLTB attempted match | 12,821 | 66.7 |
| HLTB not found on HLTB | 6,398 | 33.3 |
| **Tags** | **19,219** | **100** |
| Cover URLs | 19,219 | 100 |
| Reviews ≥50 (recommendable) | 19,219 | 100 |

Tags backfilled via `python -m hyperion.catalog tag-details` — fetches SteamSpy `?request=appdetails&appid=N` per game. 100% population, zero empties across all 19,219 calls. Total wall time: ~2h (two workers × 1.1s delay each). Job is idempotent — re-runs skip rows where `tags != '{}'`.

**Gotcha:** the first backfill run died silently after ~7,400 rows when Docker Desktop went to sleep and Postgres dropped. No write retry in `tag_details.py` — so a transient DB blip kills the run. Resumable via re-exec, but worth adding tenacity retry on `write_session.execute` if we do another long ingest job. Logged as minor tech debt, not urgent.

---

## Open issues (in priority order)

All three of the previously open recommendation-quality issues (#1 empty tags, #2 duplicate titles, #3 Playstyle reason monotony) are **closed** this session. See "Recommendation quality" below for the current state.

Remaining minor items:
- **No write-retry in `tag_details.py`** — see the Docker-sleep gotcha in the data-quality section. Low priority unless we plan another long-running ingest job.
- **Two pre-existing test failures** — unchanged from previous session: `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`, `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`. Not chased.

---

## Catalog pipeline bugs (fixed this session)

- **Seeder `CardinalityViolationError`** — SteamSpy returned duplicate `app_id` across pages; `INSERT ... ON CONFLICT DO UPDATE` rejected two rows targeting the same PK. Fix: dedupe by `app_id` in `store.py::upsert_catalog_batch` before insert. Later occurrences win.
- **Enrich nested-transaction error** — `enrich_hltb` originally took an `AsyncSession` and ran concurrent tasks sharing it (`asyncio.gather` + `session.begin()`). SQLAlchemy async sessions are not concurrent-safe. Fix: changed signature to accept `async_sessionmaker` and each task creates its own session. Caller updated in `__main__.py`.

Both fixes committed on `main`.

---

## Recommendation quality — what's working vs. what isn't

**Similar mode** — unchanged, still gut-check passes. Representative output:
- 1.000 Sid Meier's Civilization IV — *Similar to 732hrs in Civ VI*
- 0.851 Civilization IV: Colonization
- 0.656 Marvel vs Capcom Fighting Collection — *Similar to 692hrs in UMVC3*

Dedup lives in `engine._dedupe_by_name` — normalizes title (strip edition suffixes like "GOTY"/"Complete"/"Remastered", lowercase, drop punctuation), keeps highest-scoring occurrence. Runs after normalize + before MMR so the pool is clean when diversity ranking fires.

**Playstyle mode** — fixed. Representative output (real user):
- 1.000 Galactic Civilizations I — *Matches your Singleplayer preference | Matches your medium session style*
- 0.932 Call of Duty: Black Ops III — *Matches your Multiplayer preference | Matches your medium session style*
- 0.832 Warhammer 40k: Dawn of War III — *Matches your Strategy preference | Achievement depth matches your completionist score*
- 0.765 Halo Wars Definitive — *Matches your Strategy preference | Matches your medium session style*

All 10 cards now have a unique, informative primary reason. Implementation in `scorers.py::_tag_overlap` + `PlaystyleScorer._trait_match`:
- New tag-overlap component with weight 0.30 (session 0.25, achievement 0.20, difficulty 0.15, stickiness 0.10). Weights still sum to 1.0.
- Computes weighted overlap of `game.tags` × `profile.genre_fingerprint`.
- **Key trick**: when a concrete tag match is found, the tag reason is forced into position 0 of the reasons list — it doesn't have to win on weighted contribution. Session/achievement fits fire near 1.0 for nearly every game, which was drowning out tag signal even when tags were the most *informative* reason. Forcing the promotion is what gives per-card variety.

---

## Infrastructure notes

- Docker Desktop hosts `hyperion-postgres` (Postgres 16 + pgvector) and `hyperion-redis`. Backend and frontend run on Windows host, not in Docker.
- `.venv` at `backend/.venv`. VS Code diagnostics often misdetect system Python (`C:\Python313`) — ignore sqlalchemy "module not found" warnings unless they surface at runtime.
- Redis is password-protected; `redis-cli` inside the container needs AUTH. Not a blocker for direct-to-DB recommender testing.
- `python -m hyperion.catalog {seed|enrich|embed|tag-details}` is the CLI. All four are idempotent and resumable.

### Running the recommender directly (no HTTP)

Fastest way to validate changes without fighting CSRF/session auth:

```bash
cd X:/Projects/Hyperion/backend
uv run python -c "
import asyncio
from hyperion.db import get_sessionmaker, dispose_engine
from hyperion.recommender.engine import run_recommendation

async def main():
    sm = get_sessionmaker()
    async with sm() as session:
        results = await run_recommendation(session, 76561198000001001, 'similar', limit=10)
    await dispose_engine()
    for r in results:
        print(f\"{r['score']:.3f}  {r['name']}  -- {r['reasons'][0] if r['reasons'] else ''}\")

asyncio.run(main())
"
```

---

## Decisions locked in

- **pgvector array truthiness:** always check `cg.embedding is not None and len(cg.embedding) > 0`, never `if cg.embedding:`. pgvector returns numpy arrays which raise `ValueError` on ambiguous truth testing. All four call sites fixed; don't reintroduce.
- **Top-10 playtime cap for taste_embedding:** profile builder slices to top-10 by playtime before computing the weighted centroid, so unplayed library purchases don't dilute taste signal.
- **Abandoned game filter:** owned games with >2hrs playtime and no activity in 90+ days are excluded from candidates. Trust-killer to surface a game someone tried and dropped.
- **Stage A is local-only.** No auth UX work, no Stripe, no LLM narration. The validation gate is the single user (you) acting on ≥3 recommendations you wouldn't otherwise have found.

---

## Next session — suggested entry point

Stage A engine is feature-complete per spec §5. **The only remaining Stage A deliverable is the validation gate: author acts on ≥3 recommendations they wouldn't have found otherwise.** That's you actually clicking/buying/playing games from `/recommend`, not more code.

### Path A — hit the gate, then move to Stage B prep

1. Run `/recommend` in all three modes against your real library.
2. Bookmark picks worth trying. If you find ≥3, Stage A is done.
3. Next session: decide whether to push into Stage B work (Stripe + Pro tier, LLM Taste Narrative, Sale Radar, affiliate links, public Steam OAuth UX, ~4x catalog expansion to full Steam) or polish what's here first.

### Path B — polish before gate (if the current output feels off)

Landing spots, rough priority:

1. **Consume the new behavioural traits in scorers** ← highest leverage now. PlaystyleScorer's session-length fit currently reads `profile.session_profile` (bucket derived from the fake 45-min constant). Switch to `profile.inferred_median_session_hours` / `inferred_p90_session_hours` for real per-player session math. Could also add a **new Mood component**: hour-of-day affinity when scoring (if user peaks at 22-23:00, pick shorter HLTB-main games if query arrives at 22:30, leaning on median; pick deeper games if query arrives Sunday afternoon, leaning on p90). This is where the 12.9 yrs of data finally flows into rankings.
2. **Structured explanation traces** — spec §5 calls for a rich `explanation` object (trait contributions, nearest-neighbor refs, score breakdown). We return a flat `reasons: string[]`. The raw data exists in `ScoredGame` — just needs a schema + formatter. Pro-tier LLM narration eventually reads this object. Now even richer with the behavioural fields — e.g. "matches your Sunday-evening binge pattern."
3. **Start forward-looking weekly playtime snapshots** — write a scheduled task that snapshots `owned_games.playtime_forever` every week into a `playtime_snapshots` table. Diff week-over-week = weekly playtime per game. Complements unlock_time (which only exists for achievement-holders) and captures *non-achievement games* in the timeline. Cheap: one query/week, tiny storage. After 6 months, we have a real "what were you into in July vs December" view. Stage A local-only is fine for this — Docker runs → snapshotter runs.
4. **Cross-platform "already played" blocklist** — real user limitation surfaced during gate check: RE2 was recommended because user doesn't own it on Steam even though they played it on PS5/XSX. Hyperion has zero visibility into non-Steam play history. Simple fix: user-maintained blocklist table + small UI for adding entries. Filter applied alongside the existing owned-games filter in `retrieval.fetch_candidates`. Half-session feature, non-trivial value for anyone with multi-platform play.
5. **Expand `compute_genre_fingerprint` from top-5 to top-15** — the genre-alignment penalty over-penalises strategy-adjacent candidates (CoH 3, DoW III) because their RTS/Wargame signatures don't intersect the user's top-5 fingerprint. A broader fingerprint would include 4X, Turn-Based Strategy, RTS (if user owns any) and reduce the false-positive rate.
6. **Reverse-engineer Steam Year in Review** — HTML page at `store.steampowered.com/yearinreview/{steam_id}/{year}/` renders real per-year playtime per game for 2022-2025 but data is lazy-loaded client-side. Annual granularity historical is narrower than the unlock_time path (~3yrs vs 12.9yrs) but CAPTURES non-achievement games. Worth it if the per-week snapshot path doesn't move fast enough on its own.
7. **Mood reason enrichment** — could cite specific recently-played titles the candidate resembles, mirroring Similar's "Similar to 732hrs in Civ VI" pattern.
8. **Add DB-write retry in `tag_details.py`** — Docker-sleep gotcha. Low priority, no long ingest jobs queued.
9. **Two pre-existing test failures** — still not chased.

### Retroactive play-history data sources — evidence + status

| Source | Status | Coverage for test user |
|---|---|---|
| Achievement `unlock_time` (already stored + now analysed) | ✅ shipped via session_analysis.py | 831 events / 42 games / 12.9 yrs |
| `rtime_last_played` per game (already stored) | ✅ used in profile.builder | 1 timestamp per game |
| Weekly playtime snapshots going forward | ⬜ not built | starts day we ship — no retrospective |
| Steam Year in Review 2022-2025 | ⬜ not built, data is scrapeable | 3-4 yrs annual granularity, covers non-achievement games |
| Steam reviews (timestamp + hours-at-review anchor) | ❌ unavailable for this user (no reviews written) | — |
| Wayback Machine profile snapshots | ❌ zero archived for this user | — |
| Cross-platform (PSN / Xbox / HLTB completion log) | ⬜ user-initiated only, Stage B+ territory | — |

### Behavioural signature — captured this session

12.9 years of achievement-unlock data inferred:
- 352 sessions across 42 games
- Median session 0.50 h, P90 3.00 h (old `avg_session_hours` heuristic said 0.75 h — was wrong)
- Binge coefficient 0.983 (borderline spiky — short sessions with long-tail deep binges)
- Achievement velocity 1.88 unlocks/hr
- Dominant curve "steady" (not a rusher, not a back-loader)
- Sunday = 26.3% of play weight
- Hour peak 22:00-23:00 UTC, dead window 04:00-10:00

### Playstyle recommendation quality — current state for strategy-leaning user

After the mode-tag-filtered genre-alignment penalty, steam_id 76561198000001001 (Civ VI + UMVC3 heavy-play, Strategy + Anime distinctive) sees:

- Top-6 all strategy/RPG-tagged: Halo Wars, Banner Saga 3, Witcher Adventure, Supreme Commander 2, Civ IV Warlords, Civ III
- One CoD entry survives at #7 with a 0.7 penalty applied (trait fits are genuinely high, penalty is firm but not a kill)
- CoD MWII / Monster Energy Supercross dropped out of top-10 entirely
- CoH 3 and DoW III collateral-penalised (false positive — see Path B item #3)

Considered a net-positive tradeoff vs. pre-penalty output which led with CoD Black Ops III at 98%.

### IDF weights — calibration notes for future tuning

Real numbers for this user's top genres (all from `tag_idf.get_tag_idf` on the current 19k catalog):

| Tag | IDF | Notes |
|---|---:|---|
| Singleplayer | 0.405 | floor — ubiquitous |
| Multiplayer | 1.327 | ~50% coverage, NOT as generic as assumed |
| Great Soundtrack | 1.905 | high — distinctive signal |
| Strategy | 1.368 | similar to Multiplayer |
| Anime | 1.820 | high — distinctive |

Lesson: the "generic tag" assumption only applies to Singleplayer in our catalog. Multiplayer and Strategy have comparable IDF, so when a user's profile weights Multiplayer higher (0.24 vs Strategy 0.14) the math correctly surfaces Multiplayer matches — that's not a bug, it's the scorer reading the player's real preferences. The lingering noise is not an IDF problem.

### Non-blocking data-coverage note

Catalog is ~20k games (SteamSpy top by ownership). Full Steam is ~80k. Long-tail indies and low-owner games are absent from candidates. Spec §2 flags this as a Stage B deliverable ("Catalog expanded from ~20k to full Steam catalog"), so leaving alone.

---

## Workflow notes

- User prefers concise answers. Don't pad with context they already have.
- User catches hand-wavy summaries — lead with real DB counts / test output, not interpretation.
- Subagent-driven development (superpowers skill) worked well for the 7-task recommender implementation. Use `haiku` for mechanical tasks, `sonnet` for judgment/integration tasks.
- When proposing approaches, state the tradeoff plainly and give a recommendation. User will push back if it's wrong — that's the point.
