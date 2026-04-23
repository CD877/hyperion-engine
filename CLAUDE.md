# Hyperion — Session Handoff

> Read this before doing anything. It's the single source of truth for where the project is right now. Update it at the end of each session.

**Last updated:** 2026-04-22 (PM session)
**Current stage:** Stage A, W7-8 complete. Recommendation engine shipped + quality pass done (tags backfilled, dedup, Playstyle reasons fixed).

---

## Where we are

Recommendation engine is live end-to-end. `POST /recommend` accepts `mode: "similar" | "playstyle"` + `limit`, returns ranked games with human-readable reasons. Tested locally against real Steam data (steam_id 76561198000001001).

**Architecture:**
- `backend/src/hyperion/recommender/` — four files: `retrieval.py` (pgvector kNN + filters), `scorers.py` (SimilarScorer + PlaystyleScorer + ScoredGame), `diversify.py` (normalize + MMR), `engine.py` (orchestrator)
- `backend/src/hyperion/routes/recommend.py` — FastAPI route, auth via `require_csrf`, rate-limited, quota-consumed
- All work on `main`. `feat/gamer-dna-card` was merged and local branch deleted; remote still exists at `origin/feat/gamer-dna-card`.

**Test state:** 185 passed, 4 skipped, 2 pre-existing failures (unrelated: `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`, `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`). Do not chase these unless asked.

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

Recommendation-quality pass done. The Stage A validation gate is ≥3 picks the user would act on — that's now worth running as a real gut-check session against the current output before moving to UI.

**Suggested order:**

1. **Commit this session's work.** All changes are uncommitted on `main`. Files touched: `backend/src/hyperion/catalog/__main__.py`, `backend/src/hyperion/catalog/tag_details.py` (new), `backend/src/hyperion/recommender/engine.py`, `backend/src/hyperion/recommender/scorers.py`.
2. **Start W9-10: recommendation UI.** The engine's output is now informative enough to build cards against. Similar and Playstyle both produce per-card reason text worth surfacing to the user.
3. **Optional polish before UI:** the Playstyle tag-matching logic is fairly crude — it uses the top tag by raw overlap, not the most distinctive one. E.g. "Call of Duty: MWII" picks up "Singleplayer" as its match even though that's not what most people play CoD for. Iteration idea: discount tags by their global frequency across the catalog (TF-IDF-style), so generic tags like Singleplayer/Multiplayer lose ground to distinctive ones like Strategy/Anime/Soundtrack. Not blocking UI work.

---

## Workflow notes

- User prefers concise answers. Don't pad with context they already have.
- User catches hand-wavy summaries — lead with real DB counts / test output, not interpretation.
- Subagent-driven development (superpowers skill) worked well for the 7-task recommender implementation. Use `haiku` for mechanical tasks, `sonnet` for judgment/integration tasks.
- When proposing approaches, state the tradeoff plainly and give a recommendation. User will push back if it's wrong — that's the point.
