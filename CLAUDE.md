# Hyperion — Session Handoff

> Read this before doing anything. It's the single source of truth for where the project is right now. Update it at the end of each session.

**Last updated:** 2026-04-22
**Current stage:** Stage A, W7-8 complete (recommendation engine shipped).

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
| **Tags** | **0** | **0** 🚨 |
| Cover URLs | 19,219 | 100 |
| Reviews ≥50 (recommendable) | 19,219 | 100 |

Zero tags is not a bug in our code — **SteamSpy's `?request=all` endpoint does not return tags**. The schema parser accepts them (`schemas.py`), but the wire data is missing the field. Tags only come from `?request=appdetails&appid=N`, which is one HTTP call per game.

**Decided direction:** implement a `tag-details` CLI subcommand that fetches `appdetails` per app_id, updates the `tags` column. ~6 hours for all 19k games at ~1 req/s. Runs in background. Not yet built.

---

## Open issues (in priority order)

1. **Tags are empty** — highest-impact data gap. Blocks Playstyle reason variety and genre fingerprint quality. See recommended fix above.
2. **Duplicate rows in recommendation responses** — e.g. "Sid Meier's Civilization IV" appears twice at score 1.000 because Steam has multiple store entries per game. MMR doesn't dedupe because the duplicates have identical embeddings (diversity penalty = 0 against themselves). Fix: dedupe by normalized name in `engine._format_response` or earlier in retrieval.
3. **PlaystyleScorer reason monotony** — every card shows the same 1-2 reasons ("Matches your medium session style" / "Achievement depth matches your completionist score"). Root cause: the trait-match components rank similarly for nearly every candidate. Dependent on tags (#1) — once tag-based matching is in, this should ease naturally. If not, rotate reasons to force variety across results.

---

## Catalog pipeline bugs (fixed this session)

- **Seeder `CardinalityViolationError`** — SteamSpy returned duplicate `app_id` across pages; `INSERT ... ON CONFLICT DO UPDATE` rejected two rows targeting the same PK. Fix: dedupe by `app_id` in `store.py::upsert_catalog_batch` before insert. Later occurrences win.
- **Enrich nested-transaction error** — `enrich_hltb` originally took an `AsyncSession` and ran concurrent tasks sharing it (`asyncio.gather` + `session.begin()`). SQLAlchemy async sessions are not concurrent-safe. Fix: changed signature to accept `async_sessionmaker` and each task creates its own session. Caller updated in `__main__.py`.

Both fixes committed on `main`.

---

## Recommendation quality — what's working vs. what isn't

**Similar mode** — works well. Real-world test output:
- 1.000 Sid Meier's Civilization IV — *Similar to 732hrs in Civ VI*
- 0.851 Civilization IV: Colonization
- 0.656 Marvel vs Capcom Fighting Collection — *Similar to 692hrs in UMVC3*

These are picks a real Civ/UMVC3 player would plausibly buy. The engine passes the gut check for Similar.

**Playstyle mode** — functional but not yet sharp. All cards currently get the same two reasons. Scores differentiate correctly but explanations don't. Will improve with tags (#1).

---

## Infrastructure notes

- Docker Desktop hosts `hyperion-postgres` (Postgres 16 + pgvector) and `hyperion-redis`. Backend and frontend run on Windows host, not in Docker.
- `.venv` at `backend/.venv`. VS Code diagnostics often misdetect system Python (`C:\Python313`) — ignore sqlalchemy "module not found" warnings unless they surface at runtime.
- Redis is password-protected; `redis-cli` inside the container needs AUTH. Not a blocker for direct-to-DB recommender testing.
- `python -m hyperion.catalog {seed|enrich|embed}` is the CLI. All three are idempotent and resumable.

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

User wants quality-first (per the Stage A gate). Three-step plan:

1. **Implement `python -m hyperion.catalog tag-details`** — new CLI subcommand. Fetches SteamSpy `appdetails` per app_id, updates `tags` column. Rate-limit ~1 req/s. Idempotent (skip rows where tags are already populated). Run in background for ~6 hours.
2. **Dedupe duplicate-title picks in engine response** — cheap fix, big visual quality win.
3. **Re-run recommendation test after tags land.** Check Playstyle reason variety. If still monotonous after tags are in, fix the scorer's reason selection (currently picks top 2 components by contribution; may need rotation across results).

Only after that: start on W9-10 (recommendation UI).

---

## Workflow notes

- User prefers concise answers. Don't pad with context they already have.
- User catches hand-wavy summaries — lead with real DB counts / test output, not interpretation.
- Subagent-driven development (superpowers skill) worked well for the 7-task recommender implementation. Use `haiku` for mechanical tasks, `sonnet` for judgment/integration tasks.
- When proposing approaches, state the tradeoff plainly and give a recommendation. User will push back if it's wrong — that's the point.
