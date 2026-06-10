# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> This file doubles as the **session handoff** — single source of truth for where the project is right now. Update it at the end of each session. For mission / stage-gate / steering context see [`docs/PM_BRIEF.md`](docs/PM_BRIEF.md); for security posture [`docs/SECURITY.md`](docs/SECURITY.md) is authoritative.

**Last updated:** 2026-06-10 (full-repo review + roadmap session)

---

## ⚠️ READ FIRST — the repo is forked and the DB belongs to the branch, not main

The live Postgres is at **alembic `0009`**; `main`'s migrations stop at **`0005`**. Running main's engine against the live DB crashes: `relation "player_achievements" does not exist` (a later migration renamed it `player_unlocks`).

Migrations 0006–0009 plus a large unmerged feature set live on local branch **`claude/agitated-germain-406ce5`** (single commit `37ade90`), checked out in the worktree **`.claude/worktrees/agitated-germain-406ce5`**. That branch is **NOT pushed to any remote**, and the worktree additionally holds **4 uncommitted files** — real auth code fixes (absolute redirect URLs against `frontend_url`; removal of the incorrect `openid.realm` re-check per OpenID 2.0 §11.4.2.1) that main only has as *documentation* (commit `6f256b6`).

What's on the branch (all tested, ~3,700 lines of tests, its own CLAUDE.md dated 2026-05-19):
- **Decision Report subsystem** (`backend/src/hyperion/decision/`) — wraps (does not modify) the recommender into 5 verdict buckets (Play next / Buy / Wait for sale / Likely bounce / Already played elsewhere?) with deterministic templated reasons, risk callouts, best-time-to-play hints. Routes: `POST /recommend/decision-report`, `POST /recommend/feedback`.
- **`recommendation_feedback` table** — purpose-built to capture the Stage A validation gate (user actions per pick).
- **Taste Model v2 corrections** — three-pool normalisation, franchise dedup, 21 subgenre facets, hardcoded per-user facet preferences, abandoned-owned → LIKELY_BOUNCE.
- **IGDB canonical-ID integration** (`catalog/igdb.py`) — written + tested, never run (needs Twitch app credentials).
- **Schema:** `player_achievements` → `player_unlocks` rename (lossless, source column for psn/xbox/gog), `platform_identities`, `catalog_games.igdb_game_id`.

**Until the fork is resolved:** run anything that touches the DB from the worktree, not from main's checkout. Do not run `alembic` from main against the live DB. First priorities for any session: (1) commit + push the worktree's auth fixes and branch, (2) validate the Decision Report (the Stage A gate), (3) merge `37ade90` into main.

---

## Commands

Everything routes through `just` (repo root) or the per-package tools:

```bash
just bootstrap        # decrypt sops .env, split per-tier, install pre-commit (idempotent)
just dev              # docker compose up postgres+redis, uv sync, uvicorn --reload (foreground)
just frontend         # pnpm dev in a second terminal (assumes `just dev` running)
just migrate          # alembic upgrade head — NOT auto-run on startup, deliberate
just snapshot         # python -m hyperion.ingestion ingest (weekly playtime snapshot)
just check            # ruff check + format --check + mypy + frontend lint + gitleaks
just edit-secrets     # open sops-encrypted .env (sops + age)
just backup / restore # pg_dump to/from the pgbackups volume
```

Backend (from `backend/`, venv managed by uv):
```bash
uv run pytest                                      # full suite
uv run pytest tests/recommender/test_scorers.py::test_name   # single test
uv run ruff check && uv run ruff format --check
uv run mypy                                        # NO path arg — packages come from pyproject [tool.mypy]
uv run alembic current / heads
```

Frontend (from `frontend/`, pnpm):
```bash
pnpm dev | build | lint | typecheck | format
```

Data pipeline CLIs (all idempotent + resumable):
```bash
python -m hyperion.catalog {seed|embed|enrich|tag-details}   # +canonical-ids on the branch
python -m hyperion.ingestion {ingest|achievements}
python -m hyperion.profile compute                            # profile JSON to stdout
```

Run the recommender directly (no HTTP/auth) — from `backend/`:
```python
uv run python -c "
import asyncio
from hyperion.db import get_sessionmaker, dispose_engine
from hyperion.recommender.engine import run_recommendation
async def main():
    sm = get_sessionmaker()
    async with sm() as s:
        for r in await run_recommendation(s, 76561198000001001, 'playstyle', limit=10):
            print(f\"{r['score']:.3f}  {r['name']}  -- {' | '.join(r['reasons'])}\")
    await dispose_engine()
asyncio.run(main())
"
```

---

## Architecture

**Stack:** FastAPI 0.115 + SQLAlchemy 2 async + Postgres 16/pgvector + Redis (Docker), sentence-transformers (MiniLM-L6-v2, 384-dim), Anthropic SDK; Next.js app router + Tailwind, no state library. uv/ruff/mypy backend, pnpm/eslint/tsc frontend. Backend + frontend run on the Windows host; only datastores are in Docker.

**Data flow:** Steam Web API → `ingestion/` (owned games, playtime snapshots, achievement unlocks) → Postgres → `profile/builder.py` computes a `PlayerProfile` **on demand per request, no persistence** → `recommender/`: `retrieval.py` (pgvector kNN over ~19k catalog embeddings, minus owned ∪ abandoned ∪ user-excluded ∪ low-review) → one of three scorers (`SimilarScorer`/`PlaystyleScorer`/`MoodScorer` in `scorers.py`, pure functions, each emitting a structured `Explanation` trace) → `normalize_scores` + MMR rerank (`diversify.py`) → `routes/recommend.py`. The catalog is built offline by `catalog/` (SteamSpy seed → embed → HLTB enrich → per-game tags).

**The profile is the product.** `PlayerProfile` blends shallow ratios (completionist, stickiness, difficulty_seeker, IDF-selected top-15 genre fingerprint) with behavioural traits clustered from 12.9 years of achievement `unlock_time` data (`profile/session_analysis.py`: inferred sessions, median/p90 session length, binge coefficient, weekday/hour distributions, completion-curve shape). Scorers weight *how* you play over *what* you've played — that's the differentiator (see PM_BRIEF).

**Security stack** (Stage A, all live): server-side Redis sessions (opaque cookie, idle+absolute TTL) → `auth/deps.py::require_session`; login-CSRF nonce (itsdangerous + Redis one-time consume); per-session HMAC CSRF token on mutations; fixed-window Redis rate limits per route; daily refresh quota (`entitlements/quota.py`). `steam_id` is **always** taken from the session, never from client input. structlog with sensitive-query masking.

**Narrator** (`narrator/caller.py`): `POST /recommend/narrate` → claude-opus-4-7, profile JSON in a prompt-cached system prefix (sorted-key serialisation — don't break this, it silently invalidates the cache), per-pick payload outside the breakpoint. Returns 503 when `ANTHROPIC_API_KEY` unset. Module deliberately named `caller.py` (a `narrate.py` submodule gets shadowed by the package `__init__` from-import).

**Frontend:** 3 pages — `/recommend` (3-mode tabs, cards with collapsible explanation + exclusion footer), `/dna` (live profile card + exclusions list), home. All API calls through `frontend/src/lib/api.ts` (cookie + `X-CSRF-Token`, typed `ApiError`, 403-refresh retry). The branch adds `/decision-report`.

---

## Locked decisions — do not relitigate

- **pgvector truthiness:** always `x is not None and len(x) > 0`, never `if x:` (numpy raises on ambiguous truth).
- **IDF is a fingerprint *selection* filter, not a weighting filter.** Top-15 tags picked by `playtime × idf`; weights stay normalised raw playtime. PlaystyleScorer applies IDF separately at scoring time — baking it into the fingerprint double-applies.
- **`_MODE_TAGS`** (Singleplayer/Multiplayer/Co-op/PvP/…) describe HOW you play, not WHAT — excluded from genre-alignment checks. This filter, not IDF, is what kept CoD out of the top-10.
- **Behavioural traits override heuristics:** `_inferred_session_fit` falls back to the legacy session bucket only when `inferred_median_session_hours == 0`. Never re-add the 45-min constant.
- **Abandoned filter:** >2h playtime + 90 days inactive ⇒ excluded from candidates (and on the branch ⇒ LIKELY_BOUNCE verdict).
- **Taste embedding:** top-10 games by playtime, playtime-weighted centroid.
- **`/profile` never returns embeddings** (size + privacy). Dedicated consent-gated endpoint if ever needed.
- **Auth:** redirect URLs must be absolute against `frontend_url`; never re-check `openid.realm` on callback — Steam doesn't echo it; signed `return_to` matching IS the realm binding.
- **Migrations are explicit** (`just migrate`), never auto-run at startup.

**The recurring bug class here:** green unit tests with silently-wrong product output (top-5 fingerprint missing 1,370h of fighting games; fake 45-min session heuristic). After any ranking-affecting change, run the recommender against the real user and read the top-10/20. Tests prove the math, not the product.

---

## Current state

- **Stage A gate** (≥3 picks acted on — a user action, not a code task) is the only open Stage A deliverable. The branch's Decision Report + `recommendation_feedback` table exist precisely to capture it. Halo Wars Definitive = 1 confirmed; fighting picks (MK1, Capcom Fighting Collection, Injustice 2, SFIV, MvC) are the live candidates.
- **Tests:** main 277 passed / 4 skipped; branch ~416 passed. Two pre-existing failures not to chase unless asked: `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`, `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`.
- **mypy on main: 9 errors in 6 files** (config.py Settings call-args ×3, narrator/caller.py create() overload, auth/routes.py samesite literal, scorers.py bare dict ×2, quota.py Any-return, health.py await type). CI's backend job will fail until cleared.
- **Data (live DB):** catalog 19,219 (100% embedded/tagged/covered, 60% HLTB), unlocks 2,833, owned 121, snapshots 242 across 2 dates — weekly Task Scheduler entry for `just snapshot` still not set up (manual until then).
- **origin/main is in sync** as of `6f256b6`; PR #2 auto-closed as merged. The `claude/agitated-germain-406ce5` branch is the only unpushed work — plus its 4 uncommitted auth files.
- Known infra gotchas: Docker Desktop sleeping kills long catalog runs silently (`tag_details.py` has no DB-write retry — parked debt); Redis needs AUTH inside the container; Postgres role is `hyperion`, not `postgres`; VS Code often misdetects the venv — ignore phantom import warnings.

---

## Review findings (2026-06-10 full pass) — wastage & debt

Backend:
1. **Per-request profile recomputation** — `build_profile()` runs on every `/profile` and `/recommend` call; no cache, no persistence. Fine for 1 user, the first thing to break at Stage B. (`routes/profile.py`, `routes/recommend.py`)
2. **Process-lifetime caches with no invalidation** — `tag_idf` (stale after catalog updates until restart), narrator client, engine singletons. `reset_cache()` exists but only tests call it.
3. **Duplicated `fake_redis` autouse fixtures** ×3 (`tests/auth/`, `tests/security/`, `tests/recommender/` conftests) — hoist to `tests/conftest.py`.
4. **Dead config knobs:** `steam_http_timeout_connect_s`/`_read_s` defined but never read; client hardcodes `timeout=10.0`.
5. **`backend/logs/` 2.5 MB of tag-details run logs** — gitignore/clean.
6. Scorer weights (`_SESSION_W` etc.) and IDF floor/ceiling are code-edit-only constants — fine now, must become configurable when the feedback loop starts tuning them.
7. Test gaps: `/readyz` untested, no true E2E (seed → profile → recommend → assert shape), no retry-path tests for the Steam client.

Frontend:
1. **`DEMO_PROFILE` dead code** in `components/dna-card.tsx` (still the default prop fallback — risk of fake data rendering).
2. **Unused deps:** `lucide-react`, `class-variance-authority` — remove from package.json.
3. Duplicated error-state rendering between `recommend/page.tsx` and `dna-client.tsx` — extract a shared `<ErrorState />`.
4. Cover image has `alt=""` — should be `alt={rec.name}`; no AbortController on profile fetch.

---

## Roadmap — the realistic peak, and the ladder to it

**The peak:** the cross-platform *playstyle intelligence layer* — the only dataset that models how people play (session rhythm, binge shape, completion curves, difficulty appetite) rather than what they bought, spanning Steam/PSN/Xbox/GOG via IGDB canonical IDs. Consumer surface (Pro recommendations + DNA card + narrated taste) funds it; the durable asset is the aggregate playstyle graph and its B2B API (publisher insights, embeddable rec widgets). Stages and gates are defined in PM_BRIEF — gates are honest; a failed gate means stop or pivot, not push on.

The engineering ladder, in order, each rung shippable on its own:

1. **Reunify the fork** (now): commit the worktree auth fixes, push the branch, run the Decision Report validation pass, merge `37ade90`, clear the 9 mypy errors, delete stale worktrees/branches. One codebase, one schema, everything on origin.
2. **Hit the Stage A gate** via `recommendation_feedback` rows — nothing else matters until this passes (or honestly fails).
3. **Profile productionisation** (the Stage B precondition): persist `PlayerProfile` (Postgres row or Redis TTL ~5 min), rebuild triggered by ingestion events instead of per-request; put a profile-service seam between routes and builder so the cache strategy can change without touching routes. Add IDF cache invalidation keyed on catalog version.
4. **Multi-tenancy:** `steam_id` as task parameter everywhere (it's still a global setting in ingestion), scheduled per-user ingestion, Steam OAuth onboarding UX, Stripe + tiered quota (quota layer already exists), observability per tenant.
5. **The learning loop** (this is the moat-builder): `recommendation_feedback` becomes training signal — offline eval set from verdict outcomes, scorer weights move from constants to per-user learned preferences (the hardcoded facet preferences on the branch are the explicit prototype of this), A/B harness for ranking changes. Every "wrong/obvious/act now" verdict makes the product better.
6. **Catalog ×4** (20k → ~80k full Steam) + embedding/IDF refresh pipeline; long-tail indie coverage is where cross-genre surprise recommendations actually live.
7. **Cross-platform ingestion:** IGDB canonical IDs (code ready, needs Twitch app), then PSN/Xbox/GOG adapters writing into the already-shipped `player_unlocks`/`platform_identities` schema. Kills the "played it on PS5" blind spot for everyone, not just via manual exclusions.
8. **Stage C surface:** aggregate playstyle insights API + embeddable widget, with consent/privacy architecture designed in (per-user data never leaves; only aggregates are sold).

Deliberately parked: realtime presence polling (unlock clustering already gives time-of-day), per-game stats APIs (not generalisable), narrator effort/A-B tuning until narration has users.

---

## Workflow notes

- User is a solo dev (Dennie), concise answers, leads with real counts/test output over interpretation. Pushback like "where are the fighting games?" is a debugging signal, not a complaint.
- State tradeoffs plainly with a recommendation; skip pre-plans in Stage A shipping mode; push per-deliverable.
- Subagent-driven development works well here: haiku for mechanical work, sonnet for judgment/integration.
- After any ranking change: run against the real library and read the output. Routine, not optional.
