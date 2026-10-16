# Hyperion development

The approved trustworthy-Hyperion design and execution amendments A1–A10 govern
the private Steam-first release. Read the selected task handoff, contracts index
and coordinator seam decisions before changing a producer. This checkout is a
delegated task worktree; the coordinator owns integration and release acceptance.

## Current recommendation path

The server captures account incarnation, preferences, explicit game states,
current complete library membership, immutable profile references and dismissals
in `recommendation_runs.inputs`. The sole canonical generator is
`recommender.run_adapter.generate_ranked_run`; SQL retrieval uses
`recommender.retrieval.SQLCandidateRepository`. `pipeline.rank_candidates` and
`decision.evidence_rules` own ordering and factual reasons/classification.
`evidence-v1` is produced only by `recommender.version`.

All HTTP generation uses the saved-run application/service. DB-success quota,
claims, generation/version/journal fences and immutable content apply to every
surface. Current/history reads do not build profiles. Legacy HTTP recommendation
and decision routes project saved canonical outputs; caller-fact narration is
unavailable with503. Legacy feedback remains unverified historical self-report,
with its accepted account-generation/journal fence.

The local engine and decision-service entry points only read an explicit saved
run. They require `expected_auth_generation` and `run_id`; `mode` and `scope` must
match that saved selection. Display limits cannot change candidates, scores,
preference factors, exclusions or evidence. Their intentional local signature
change closes the former unauthenticated recomputation/quota bypass.

The existing `CandidateRepository` port also supports
`generate_ranked_run_from_repository(..., expected_encoder_version=...)` for
frozen offline evaluation. It shares the SQL generator's owner check, retrieval,
policy, reasons and metadata construction. `None` keeps vectors unverified.
Neither entry point captures profiles or selects a different policy.

## Rules that protect factual output

- Account identity comes from the server session; new private routes require the
  captured `X-Account-Incarnation` assertion and mutations require CSRF. A supplied
  legacy assertion is validated. Never rebind old work to a new incarnation.
- Default scope is `library`; `discovery` requires known absence and `either`
  retains explicit unknown ownership. Never silently switch scope.
- Explicit exclusion, completed, played_elsewhere and not_for_me states override
  actionable picks. Paused/playing/dropped can remain resumable. A not_for_me
  source stops positive support without deleting observations or other interests.
- Similar uses supported anchor cosine, Playstyle uses supported tag/facet
  overlap, and Mood uses fresh recent cosine with genuine lifetime fallback.
  Explicit preferences apply before ordering. Stable app IDs break ties. Missing
  vectors add no diversity penalty. The accepted pipeline alone applies diversity.
- Ordering scores are internal. Strength comes from actual cited facts, with R4's
  distinct-title/shared-facet rule; unsupported duration, energy, difficulty,
  completion and purchase-value claims remain unknown. No per-pool normalization
  or score-derived confidence is supported.
- Public features have immutable hashes and verified input/encoder provenance.
  Never stamp historical vectors verified. Keep complete replay/export lineage.
- Pilots remain disabled. Do not tune ranking against held-out outcomes.

## Commands and local preview

Use the selected checkout and its locked dependencies. The normal backend checks
from `backend` are `python -m pytest`, `python -m ruff check`,
`python -m ruff format --check` and configured `python -m mypy`.
Frontend uses `pnpm test`, `pnpm typecheck`, `pnpm lint` and `pnpm build`.
Migrations are explicit, never startup work.

The trusted operator preview uses the canonical save/read service. Supply the
intended identity and incarnation explicitly. New ordinary runs are free; only
successful `--force-refresh` consumes the same SQL quota as HTTP. Reuse a
`--request-id` for an identical retry. `--run-id` reads issued history and cannot
be combined with creation-only options. Requested mode/scope must match history.

Synthetic example (replace with a captured, authorized account selection):

```powershell
python scripts/preview_decision_report.py --steam-id 101 `
  --account-incarnation 00000000-0000-0000-0000-000000000001 `
  --mode playstyle --scope library --limit 3
```

No command discovers a replacement incarnation. A stale generation is rejected;
an absent owner-scoped saved run returns404. A restricted empty result remains a
typed corrective409, never a shopping fallback or successful quota charge.

## Verification and preserved baseline

Use only strict D0 disposable SQL targets. On Windows explicitly invoke
`C:/Program Files/Git/bin/bash.exe`; bare bash can select WSL. Preserve each random
run ID/env pointer before teardown. D0 checks generated credentials/project,
Compose labels, loopback nondefault port, sentinel and connected database identity.
Setup failures are errors. Never prune shared resources or fall back to live SQL.

The original checkout at `94e5559f1c0a45e275d0f92435c24511aa4da71a`, its user
changes and protected capture remain untouched. `evaluation/export_baseline.py`
deliberately verifies/imports that original source for historical compatibility;
it is not an entry point into the new wrappers. Do not alter that frozen boundary.
Private payloads and derived audits stay protected and ignored. Ranking changes
require bounded preserved-input factual checks, without provider recapture or
private outputs in Git/review messages.

---

## Architecture

**Stack:** FastAPI 0.115 + SQLAlchemy 2 async + Postgres 16/pgvector + Redis (Docker), sentence-transformers (MiniLM-L6-v2, 384-dim), Anthropic SDK; Next.js app router + Tailwind, no state library. uv/ruff/mypy backend, pnpm/eslint/tsc frontend. Backend + frontend run on the Windows host; only datastores are in Docker.

**Data flow:** Steam Web API → `ingestion/` (owned games, playtime snapshots, achievement unlocks) → Postgres → `profile/builder.py` computes a `PlayerProfile` **on demand per request, no persistence** → `recommender/`: `retrieval.py` (pgvector kNN over ~19k catalog embeddings, minus owned ∪ abandoned ∪ user-excluded ∪ low-review) → one of three scorers (`SimilarScorer`/`PlaystyleScorer`/`MoodScorer` in `scorers.py`, pure functions, each emitting a structured `Explanation` trace) → `normalize_scores` + MMR rerank (`diversify.py`) → `routes/recommend.py`. The catalog is built offline by `catalog/` (SteamSpy seed → embed → HLTB enrich → per-game tags).

**The profile is the product.** `PlayerProfile` blends shallow ratios (completionist, stickiness, difficulty_seeker, IDF-selected top-15 genre fingerprint) with behavioural traits clustered from 12.9 years of achievement `unlock_time` data (`profile/session_analysis.py`: inferred sessions, median/p90 session length, binge coefficient, weekday/hour distributions, completion-curve shape). Scorers weight *how* you play over *what* you've played — that's the differentiator (see PM_BRIEF).

**Security stack** (Stage A, all live): server-side Redis sessions (opaque cookie, idle+absolute TTL) → `auth/deps.py::require_session`; login-CSRF nonce (itsdangerous + Redis one-time consume); per-session HMAC CSRF token on mutations; fixed-window Redis rate limits per route; daily refresh quota (`entitlements/quota.py`). `steam_id` is **always** taken from the session, never from client input. structlog with sensitive-query masking.

**Narrator** (`narrator/caller.py`): `POST /recommend/narrate` → claude-opus-4-7, profile JSON in a prompt-cached system prefix (sorted-key serialisation — don't break this, it silently invalidates the cache), per-pick payload outside the breakpoint. Returns 503 when `ANTHROPIC_API_KEY` unset. Module deliberately named `caller.py` (a `narrate.py` submodule gets shadowed by the package `__init__` from-import).

**Decision Report subsystem** (`backend/src/hyperion/decision/`): wraps (does not modify) the recommender into 5 verdict buckets. Key modules:
- `verdicts.py` — `Verdict` + `Confidence` StrEnums + `classify()`. Precedence: ALREADY_PLAYED_RISK > LIKELY_BOUNCE > PLAY_NEXT > BUY_OR_WISHLIST > WAIT_FOR_SALE.
- `templates.py` — pure functions: `why_this_fits`, `risk` (None when no honest signal), `best_time_to_play`, `evidence_tags`, `source_mode_label`.
- `schemas.py` — `DecisionItem` dataclass + Pydantic output models + `SECTION_LABELS`.
- `service.py` — `build_decision_report` orchestrator: three-pool normalisation (active-owned / abandoned-owned / unowned), cross-pool classification, franchise dedup per section.
- `facets.py` — 21 subgenre facets across Fighting/RPG/Strategy extracted from Steam tags + name regex.
- `preferences.py` — per-user facet weights (multiplicative, applied BEFORE normalisation). Hardcoded for Dennie at Stage A; shaped for Stage B DB-backed `get_preferences(steam_id)`.
- `diversity.py` — `dedupe_by_franchise(items, max_per_stem=1)` per section.
Routes: `POST /recommend/decision-report`, `POST /recommend/feedback`.

**`recommendation_feedback` table** (`models/recommendation_feedback.py`, migration `0008`): one row per user reaction. Denormalised by design — `mode`, `rank`, `score`, `verdict`, `shown_reason` written at submission time so rows stay interpretable when scorers/templates evolve. `feedback_reason` nullable column (migration `0009`) with CHECK constraint for subgenre-level signal.

**Schema (DB at alembic `0009` = head):** `player_achievements` → `player_unlocks` rename (lossless, `source` column for psn/xbox/gog), `platform_identities`, `catalog_games.igdb_game_id`, `recommendation_feedback` + `feedback_reason`.

**Taste Model v2:** abandoned-owned → LIKELY_BOUNCE, three-pool normalisation, franchise dedup, 21 subgenre facets, hardcoded per-user facet preferences.

**IGDB canonical-ID integration** (`catalog/igdb.py`): written + tested. Needs Twitch app credentials (`IGDB_CLIENT_ID` + `IGDB_CLIENT_SECRET` via `just edit-secrets`) before the `canonical-ids` CLI runs. Token lifecycle: ~60-day client-credentials token, proactive refresh within 1 day of expiry, reactive on 401.

**Frontend:** 4 pages — `/recommend` (3-mode tabs, cards with collapsible explanation + exclusion footer), `/dna` (live profile card + exclusions list), `/decision-report` (four-section layout with verdict badges, confidence chips, Steam CTAs, per-verdict feedback buttons), home. All API calls through `frontend/src/lib/api.ts` (cookie + `X-CSRF-Token`, typed `ApiError`, 403-refresh retry).

---

## Locked decisions — do not relitigate

- **pgvector truthiness:** always `x is not None and len(x) > 0`, never `if x:` (numpy raises on ambiguous truth).
- **IDF is a fingerprint *selection* filter, not a weighting filter.** Top-15 tags picked by `playtime × idf`; weights stay normalised raw playtime. PlaystyleScorer applies IDF separately at scoring time — baking it into the fingerprint double-applies.
- **`_MODE_TAGS`** (Singleplayer/Multiplayer/Co-op/PvP/…) describe HOW you play, not WHAT — excluded from genre-alignment checks. This filter, not IDF, is what kept CoD out of the top-10.
- **Behavioural traits override heuristics:** `_inferred_session_fit` falls back to the legacy session bucket only when `inferred_median_session_hours == 0`. Never re-add the 45-min constant.
- **Abandoned filter:** >2h playtime + 90 days inactive ⇒ excluded from candidates and ⇒ LIKELY_BOUNCE verdict (HIGH confidence regardless of score; empirical bounce evidence trumps any score-band call).
- **Taste embedding:** top-10 games by playtime, playtime-weighted centroid.
- **`/profile` never returns embeddings** (size + privacy). Dedicated consent-gated endpoint if ever needed.
- **Auth:** redirect URLs must be absolute against `frontend_url`; never re-check `openid.realm` on callback — Steam doesn't echo it (OpenID 2.0 §11.4.2.1); signed `return_to` matching IS the realm binding.
- **Migrations are explicit** (`just migrate`), never auto-run at startup.
- **Decision Report verdict precedence (locked, see `decision/verdicts.py`):** ALREADY_PLAYED_RISK > LIKELY_BOUNCE (abandoned-owned or dropped-curve) > PLAY_NEXT (owned + not-abandoned + score ≥ SCORE_HIGH) > BUY_OR_WISHLIST (unowned + score ≥ SCORE_HIGH) > WAIT_FOR_SALE (default LOW). Do not reorder.
- **`recommendation_feedback` rows are denormalised by design.** `score`/`verdict`/`shown_reason`/`mode` written at submission time — re-deriving from a join with a mutating engine silently invalidates historical signal.
- **Three-pool normalisation is intentional.** Two-pool lets abandoned games' preference-boosted scores dominate the owned-pool max and suppress active-backlog scores below SCORE_HIGH (the exact failure that emptied PLAY_NEXT in v1).
- **Preferences apply BEFORE normalisation.** Applying after means top-of-pool stays at 1.0 regardless.
- **`dedupe_by_franchise` is per-section, not global.** Different verdicts can hold different items from the same franchise (e.g. Civ VI in BUY + Civ IV in LIKELY_BOUNCE). Within a verdict, only one survives.
- **Played-out filter is owned-pool-only.** HLTB-aware: exclude when `playtime_hours >= hltb_main_hours × 0.5`; flat 50h ceiling when HLTB null. Never apply to the unowned pool — high playtime on an unowned game is impossible.
- **`Verdict.WAIT_FOR_SALE` enum value stays.** The UI relabel ("Wishlist for later") is cosmetic-only — feedback rows + analytics stay joinable on the enum string.
- **Decision Report scoring is unchanged from the recommender.** The report composes existing scorers; no new ML, no per-pool mode mixing in v1 ("mixed" reserved in `SourceMode` for future use).

**The recurring bug class here:** green unit tests with silently-wrong product output (top-5 fingerprint missing 1,370h of fighting games; fake 45-min session heuristic). After any ranking-affecting change, run the recommender against the real user and read the top-10/20. Tests prove the math, not the product.

---

## Current state

- **Fork reunified (2026-06-12/13).** Branch `claude/agitated-germain-406ce5` merged into main at merge commit `3152b2e` (auth fixes `7b1070c`, docs `6be7f80` included). mypy/lint cleanup commit `d0fb5a7` on top: mypy 0 errors, ruff check+format clean (branch code reformatted to lockfile ruff 0.15.10). Everything that was on the branch is now on main: Decision Report subsystem, `recommendation_feedback` table, Taste Model v2 corrections, IGDB canonical-ID integration, migrations 0006–0009, `player_unlocks` rename, `platform_identities`, auth fixes (absolute redirects against `frontend_url`; `openid.realm` check removed). Worktrees `agitated-germain` + `condescending-chaplygin` removed; local branches `claude/condescending-chaplygin-ef29b1`, `claude/elegant-maxwell-10a836`, `feat/stage-a-security-baseline`, `claude/agitated-germain-406ce5` deleted (`agitated-germain` still exists on origin as archive). `backend/logs/` purged (already gitignored).
- **Verified against live DB:** alembic current == heads == `0009`. Backend: 441 passed / 4 skipped / only the 2 known pre-existing failures. Frontend: install/typecheck/lint/test(16)/build all green. App-boot smoke OK.
- **Product smoke (real user, live DB):** playstyle top-5 = GalCiv I, MK1 (0.978), Civ IV, Final DOOM, DW7XL; all 5 fighting picks in top-20; zero CoD; decision report all verdict buckets firing, LIKELY_BOUNCE on KOF XV/XIII + TEKKEN 8 with risk callouts, `best_time_to_play` populated. Note (not a bug): playstyle list order is non-monotonic in score — that's the MMR diversifier.
- **Auth fixes verified at runtime:** GET `/auth/steam/login` 302s to steamcommunity with signed nonce in `return_to`; hostile callback 302s to `http://localhost:3000/?error=auth_failed` (absolute against `frontend_url`). Full browser login click-through still pending (needs the real user).
- **Pending — blocked on Dennie:** (1) `git push origin main` — local main is 3 commits + 1 merge ahead of origin (plus this handoff commit); (2) Task Scheduler weekly snapshot job (command prepared, needs manual setup); (3) browser login → `/decision-report` click-through; (4) **THE GATE**: validation feedback session (needs ≥2 more acted-on picks, 1 confirmed from Halo Wars Definitive). ~15 dependabot branches appeared on origin (GitHub Actions + frontend deps) — untriaged.
- **Stage A gate** (≥3 picks acted on — a user action, not a code task) is the only open Stage A deliverable. Validation query: `SELECT user_action, COUNT(*) FROM recommendation_feedback WHERE user_steam_id = 76561198000001001 AND user_action IN ('good_pick', 'interested', 'wishlisted', 'installed', 'played') GROUP BY user_action;` — sum ≥ 3. Fighting picks (MK1, Capcom Fighting Collection, Injustice 2, SFIV, MvC) are the live candidates.
- **Tests:** 441 passed / 4 skipped (verified post-merge from main's checkout). Two pre-existing failures not to chase unless asked: `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`, `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`.
- **mypy: 0 errors. ruff: clean.** (`d0fb5a7`)
- **Data (live DB):** catalog 19,219 (100% embedded/tagged/covered, 60% HLTB), unlocks 2,833, owned 121, snapshots 242 across 2 dates — weekly Task Scheduler entry for `just snapshot` still not set up (manual until then).
- Known infra gotchas: Docker Desktop sleeping kills long catalog runs silently (`tag_details.py` has no DB-write retry — parked debt); Redis needs AUTH inside the container; Postgres role is `hyperion`, not `postgres`; VS Code often misdetects the venv — ignore phantom import warnings. **Docker Desktop crash-loop (observed 2026-06-10):** orphaned unix-socket files at `%LOCALAPPDATA%\Docker\run\dockerInference` and `%LOCALAPPDATA%\docker-secrets-engine\engine.sock` prevent startup ("The file cannot be accessed by the system"). Fix: kill Docker processes, *rename* (not delete — deletion fails) those parent dirs, restart Docker Desktop. Stale `*_stale_*` renamed dirs in `%LOCALAPPDATA%` can be deleted after a reboot. Watch for recurrence after unclean shutdowns.

---

## Review findings (2026-06-10 full pass) — wastage & debt

Backend:
1. **Per-request profile recomputation** — `build_profile()` runs on every `/profile` and `/recommend` call; no cache, no persistence. Fine for 1 user, the first thing to break at Stage B. (`routes/profile.py`, `routes/recommend.py`)
2. **Process-lifetime caches with no invalidation** — `tag_idf` (stale after catalog updates until restart), narrator client, engine singletons. `reset_cache()` exists but only tests call it.
3. **Duplicated `fake_redis` autouse fixtures** ×3 (`tests/auth/`, `tests/security/`, `tests/recommender/` conftests) — hoist to `tests/conftest.py`.
4. **Dead config knobs:** `steam_http_timeout_connect_s`/`_read_s` defined but never read; client hardcodes `timeout=10.0`.
5. ~~**`backend/logs/` 2.5 MB of tag-details run logs** — gitignore/clean.~~ Done (`d0fb5a7`).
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

1. ~~**Reunify the fork:**~~ **Done (2026-06-12/13).** Merge commit `3152b2e`, mypy 0 errors, ruff clean, 441 tests passing, worktrees/branches cleaned up, product smoke green. **One step outstanding: `git push origin main`** (3 commits + 1 merge ahead of origin — blocked on Dennie).
2. **Hit the Stage A gate** via `recommendation_feedback` rows — nothing else matters until this passes (or honestly fails).
3. **Profile productionisation** (the Stage B precondition): persist `PlayerProfile` (Postgres row or Redis TTL ~5 min), rebuild triggered by ingestion events instead of per-request; put a profile-service seam between routes and builder so the cache strategy can change without touching routes. Add IDF cache invalidation keyed on catalog version.
4. **Multi-tenancy:** `steam_id` as task parameter everywhere (it's still a global setting in ingestion), scheduled per-user ingestion, Steam OAuth onboarding UX, Stripe + tiered quota (quota layer already exists), observability per tenant.
5. **The learning loop** (this is the moat-builder): `recommendation_feedback` becomes training signal — offline eval set from verdict outcomes, scorer weights move from constants to per-user learned preferences (the hardcoded facet preferences are the explicit prototype of this), A/B harness for ranking changes. Every "wrong/obvious/act now" verdict makes the product better.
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


## U4 private frontend prefix (16 October 2026)

The isolated feedback-state-ui branch implements attributable intent versus reported outcomes, restored dismissal projection and revisioned game corrections on accepted base `6c2f4819a562c282d552ea80a521296dfadc37bc`. It consumes existing D2/D4 contracts through the captured account transport; it does not activate backend routes or change ranking. See `docs/superpowers/execution/2026-10-15-hyperion/u4-report.md` for exact commits, evidence and remaining actual HTTP/browser gates. The blank A3 private protocol template is adjacent; completed participant records stay outside Git. Fresh scoped review PASS; this reviewed frontend prefix is integrated in private-release. Full U4 backend HTTP/browser and private-release acceptance remain open.
Full aggregate/browser, definitive900-run storage/HTTP p95, physical recovery,
actual Steam use and private-release gates have separate owners. Passing a focused
task suite does not certify those gates or behavioral efficacy. Historical product
claims and legacy algorithms remain available in the original Git baseline only.
