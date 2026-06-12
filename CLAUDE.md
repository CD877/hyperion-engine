# Hyperion — Session Handoff

> Read this before doing anything. It's the single source of truth for where the project is right now. Update it at the end of each session.

**Last updated:** 2026-05-19 (auth fixes — login was broken end-to-end)
**Current stage:** Stage A engine feature-complete per spec §5. Decision Report v1 shipped + hardened + corrected (squashed into commit `37ade90`). Taste Model v2 corrections landed (abandoned→LIKELY_BOUNCE, 3-pool normalisation, franchise dedup, facets, preferences). **This session: two surgical auth fixes — uncommitted on top of `37ade90` — that unblock fresh Steam OpenID login.** The 10-card validation pass is now actually runnable.

**Cross-platform ingestion still deprioritised** — PSN/Xbox/GOG steps 3-5 parked. Validation gate (≥3 picks acted on) is measured via the `recommendation_feedback` table.

## Auth fixes pending commit (2026-05-19)

Two bugs surfaced when Dennie tried to do the 10-card validation pass. Both fixed in-place, lint + tests green, **NOT yet git-committed** (verify login works end-to-end first).

1. **Auth redirect target was relative.** `auth/routes.py:42,119` used `RedirectResponse("/", ...)` and `_AUTH_FAILED_REDIRECT = "/?error=auth_failed"` — both relative to the backend origin. Since `/auth/steam/*` is on `localhost:8000`, both success and failure paths landed at `http://localhost:8000/` which has no route (`{"detail":"Not Found"}`). Fix: new `_auth_failed_response()` helper builds an absolute URL against `settings.frontend_url`; success redirect uses `settings.frontend_url` directly. Now lands at `http://localhost:3000/` (success) or `http://localhost:3000/?error=auth_failed` (failure).

2. **`verify_callback` checked `openid.realm` against settings — but Steam never sends realm back.** Per OpenID 2.0 §11.4.2.1, `openid.realm` is request-side only. Every fresh login was failing with "realm mismatch" (logged as `openid_verify_failed`). Existing sessions kept refreshing via `refresh_session` so the bug was invisible until someone tried to re-auth. Tests passed because `_valid_payload` in `tests/auth/test_openid_hostile.py` hand-built a payload with a synthetic realm — the fixture embedded the same wrong assumption. Fix: deleted the 2-line realm check in `auth/steam.py`, dropped the `openid.realm` row from the realm-or-return_to parametrize. **Lossless security** — `return_to` matching (line 153, signed by Steam, in callback) is the real realm-binding defense and is unchanged. `SECURITY.md` §4.1 updated to reflect what we actually check.

**Locked decisions added (don't reintroduce):**

- **Auth redirects must be absolute against `settings.frontend_url`.** The backend has no root route; relative `/` redirects 404. Use `f"{settings.frontend_url}{path}"` for any user-facing redirect from an auth handler.
- **Never re-add a check on `openid.realm` from callback params.** Steam (OpenID 2.0 §11.4.2.1) never echoes realm in the positive-assertion response. The realm-binding defense is `openid.return_to` matching exactly — `return_to` is in `openid.signed` so Steam authenticates it. The realm check was dead-wrong code; the fixture in `test_openid_hostile.py:_valid_payload` is now faithful to real Steam shape (synthetic realm field removed from the parametrize, kept in `_valid_payload` itself only for backward compat of other tests that read other fields out).

**Verification:** `pytest tests/auth -q` → 58 passed (was 59; -1 parametrize row removed). ruff + mypy clean on touched files.

**Cross-platform workstream — partially in flight, deferred.** Goal was to ingest play history (achievements + playtime) from PSN, Xbox, GOG and merge with Steam for stronger taste signal + true "already played" filter. Build order is (1) IGDB canonical game IDs → (2) `PlatformIdentity` + `PlayerUnlock` schema → (3) PSN ingest → (4) GOG → (5) Xbox via OpenXBL. Epic is locked (no public library API) and skipped. **Steps 1 and 2 code complete (prior session);** runtime verification of both waits on Twitch app registration + Docker being up. **Step 3 (PSN) deferred until Decision Report v1 has shipped + validated.** ALREADY_PLAYED_RISK verdict bucket exists and is wired to read cross-platform `player_unlocks.igdb_game_id` matches — currently always empty, lights up automatically when PSN ingest lands.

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
- `backend/src/hyperion/decision/` — **Decision Report v1 (new this session):**
  - `verdicts.py` — `Verdict` + `Confidence` StrEnums + `classify()` deterministic classifier. Precedence: ALREADY_PLAYED_RISK > LIKELY_BOUNCE (dropped-curve) > PLAY_NEXT (owned + high) > BUY_OR_WISHLIST (unowned + high) > WAIT_FOR_SALE (unowned + medium or LOW default).
  - `templates.py` — pure functions: `why_this_fits`, `risk` (None when no honest signal), `best_time_to_play` (None for cold-start), `evidence_tags`, `source_mode_label`.
  - `schemas.py` — `DecisionItem` dataclass (service-layer) + `DecisionItemOut`/`DecisionSectionOut`/`DecisionReport` Pydantic models + `SECTION_LABELS`.
  - `service.py` — `build_decision_report` orchestrator: gathers unowned (`fetch_candidates`) + owned-backlog pools, scores both via same mode, cross-pool min-max normalises, classifies + templates each, groups + caps per section.
- `backend/src/hyperion/profile/` — `builder.py`, `models.py` (PlayerProfile dataclass; now includes `games_owned` + `total_playtime_minutes` for UI headline stats), `embedding.py`, `traits.py`, **`session_analysis.py`** (cluster unlock timestamps into inferred sessions + behavioural traits)
- `backend/src/hyperion/routes/recommend.py` — FastAPI route, auth via `require_csrf`, rate-limited, quota-consumed
- `backend/src/hyperion/routes/profile.py` — `GET /profile`, `require_session` auth, rate-limited 30/min. Returns scalar traits + IDF-weighted fingerprint + behavioural fields. Embeddings deliberately omitted (privacy + payload size).
- `backend/src/hyperion/routes/decision.py` — **new this session.** `POST /recommend/decision-report` (require_csrf, rate-limited 60/min, consumes daily refresh quota) + `POST /recommend/feedback` (require_csrf, rate-limited 60/min, NO quota — feedback is always free).
- `backend/src/hyperion/models/recommendation_feedback.py` — new ORM. One row per user reaction to a shown item; denormalises `score`/`verdict`/`shown_reason`/`mode` so analytics survive scorer/template tuning. CHECK constraints on `user_action`, `mode`, and "app_id OR igdb_game_id required."
- `frontend/src/app/recommend/page.tsx` — client page with 3-tab mode toggle
- `frontend/src/app/dna/page.tsx` + `dna-client.tsx` — `/dna` page now fetches real `/profile` data, maps to `GamerProfile`, derives a rule-based archetype + tagline from dominant traits. No more `DEMO_PROFILE`.
- `frontend/src/app/decision-report/page.tsx` + `decision-report-client.tsx` — **new this session.** Four-section layout (Play next / Buy or wishlist / Wait for sale / Likely skip / Already played?) with 3-tab mode toggle, skeleton grid, typed error states.
- `frontend/src/components/decision-card.tsx` — **new this session.** Per-item card with verdict badge, confidence + source-mode chip, `why_this_fits`, risk panel (only when present), best-time-to-play row, evidence tags, four feedback buttons (good_pick / bad_pick / interested / not_interested). One submit → row in `recommendation_feedback`.
- `frontend/src/components/recommendation-card.tsx` — per-pick card (cover, score, reasons, tags)
- `frontend/src/lib/api.ts` — `recommend()`, `fetchProfile()`, `fetchDecisionReport()`, `submitFeedback()` helpers. New typed `Verdict` / `Confidence` / `UserAction` / `DecisionItem` / `DecisionReportResponse` shapes mirror the backend Pydantic models. Internal `postWithCsrf<T>` helper consolidates the 403-refresh-retry pattern.
- All work on `main`. `feat/gamer-dna-card` was merged and local branch deleted; remote still exists at `origin/feat/gamer-dna-card`.

**Test state:** Backend 334 passed (326 baseline + 8 new played-out filter tests), 4 skipped, 2 pre-existing failures (unrelated: `tests/ingestion/test_integration.py::test_invalid_steam_id_rejected[0]`, `tests/security/test_ratelimit.py::test_dep_uses_ip_when_anonymous`). Do not chase these unless asked. Frontend `pnpm tsc --noEmit` + `pnpm lint` + `pnpm test` all clean — 16 Vitest+RTL tests covering DecisionCard CTA / per-verdict feedback / WAIT_FOR_SALE relabel and DecisionReportClient empty-section hiding.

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
| `cf68d9a` | **IDF-weighted fingerprint + GET /profile + DNA card wired.** `compute_genre_fingerprint` accepts an optional `tag_idf` map and ranks tags by `playtime × idf` for top-n selection. Weights stay normalised raw playtime — IDF is *only* a selection filter — so the Playstyle scorer's existing per-tag IDF multiplication doesn't double-apply. New `GET /profile` (session-auth, 30/min rate limit) returns the full PlayerProfile minus embeddings. `/dna` is now a real client component fetching live data; archetype + tagline derived from `dominant_curve_shape` / `completionist` / `binge_coefficient` / `stickiness` rules. `PlayerProfile` gained `games_owned` + `total_playtime_minutes` for headline stats. 3 new unit tests on the IDF rerank path. |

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

# Headline library stats (UI only; not used by scorers)
games_owned, total_playtime_minutes

# Shallow trait ratios (existing)
completionist, avg_session_hours, stickiness, recency_drift,
difficulty_seeker, genre_fingerprint (top-15, IDF-weighted selection),
session_profile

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

This is the **pre-IDF-weighting** snapshot from session 2026-04-23. After the
2026-04-25 change (`cf68d9a`), Singleplayer (IDF 0.405) and any other
floor-IDF tags drop out of the top-15 selection — they're now ranked by
`playtime × idf` rather than raw playtime. **Re-capture this table next
session against real DB to confirm which tags fill the freed slots.**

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
| Cross-platform (PSN / Xbox / GOG) | 🚧 active workstream — step 1 (IGDB canonical IDs) scaffolded this session, awaiting runtime verification | — |

---

## Taste Model v2 — corrections from real-data validation (2026-05-16)

Validation against Dennie's real library exposed five product failures with the v1 + hardened report. Each got a surgical fix in this PR. No PSN, no LLM, no scoring rewrite.

| Failure | Fix | Files |
|---|---|---|
| Civ: Beyond Earth (owned 6.8h since 2015) ranked #1 and fell through to WAIT_FOR_SALE LOW | Classifier: new precedence rule `owned + abandoned → LIKELY_BOUNCE` (HIGH confidence regardless of score). Beats PLAY_NEXT on conflict; empirical bounce evidence trumps embedding similarity. | `decision/verdicts.py` |
| PLAY_NEXT empty despite 71 viable backlog candidates | Service: three-pool normalisation — active-owned, abandoned-owned, unowned each min-max normalised separately so abandoned games (which get the highest preference-adjusted raw scores) don't suppress active-backlog scores below SCORE_HIGH. | `decision/service.py` |
| Multiple Civ-family titles filled one section | Diversity: `dedupe_by_franchise(items, max_per_stem=1)` applied per section, BEFORE the limit cap. Stem extraction strips publisher prefix ("Sid Meier's"), subtitles after `:` / `-`, Roman + Arabic numerals, edition tokens. Civ III/IV/V/VI/Beyond Earth → one item; GalCiv stays separate. | `decision/diversity.py` |
| Fighting recs treated MK/NetherRealm = traditional 2D = anime fighter | Facets: subgenre extraction from Steam tags + name regex. 21 facets across Fighting/RPG/Strategy. NetherRealm gated on name (MK/Injustice — Steam tags don't distinguish reliably). | `decision/facets.py` |
| RPG/JRPG/action-RPG affinity had no path into the report | Preferences: per-user facet weights (multiplicative score adjustment, BEFORE normalisation). Dennie's prefs hardcoded: NetherRealm × 0.4, traditional/anime/tag fighter × 1.3, JRPG/action-RPG × 1.2, open-world/party-based RPG × 1.15. Single-user Stage A; Stage B persists per-user. | `decision/preferences.py` |

**Real-data preview before vs after** (steam_id 76561198000001001, playstyle mode):

| | Before v2 | After v2 |
|---|---|---|
| Total items | 6 | 15 |
| Non-empty sections | 2 | 4 |
| PLAY_NEXT | 0 | 4 (Fallout: NV, KOTOR, Stick Fight, FF7) |
| BUY_OR_WISHLIST | 3 (CIV-skewed + 1 MK) | 1 (MvC Fighting Collection: Arcade Classics) |
| WAIT_FOR_SALE (now "Wishlist for later") | 3 (incl. Beyond Earth at score 1.0) | 5 (Ori, HL2, Grim Fandango, XCOM, Worms) |
| LIKELY_BOUNCE | 0 | 5 (KoF XV, KoF XIII, Tekken 8, GG XX, DBFZ — all owned+abandoned) |
| ALREADY_PLAYED_RISK | 0 (dormant — PSN not ingested) | 0 (unchanged — still dormant) |

**Verdict precedence (updated):**

1. `ALREADY_PLAYED_RISK` — cross-platform unlock evidence. Empty until PSN ingest.
2. `LIKELY_BOUNCE (abandoned-owned)` — owned + abandoned. HIGH regardless of score. **New in v2.**
3. `LIKELY_BOUNCE (dropped-curve)` — long HLTB + `dominant_curve == "dropped"`.
4. `PLAY_NEXT` — owned + not-abandoned + score ≥ SCORE_HIGH.
5. `BUY_OR_WISHLIST` — unowned + score ≥ SCORE_HIGH.
6. `WAIT_FOR_SALE` — unowned + score ≥ SCORE_MEDIUM OR default LOW.

**Pipeline (updated):**

```
1. build_profile
2. get_preferences(steam_id)        ← NEW: Dennie's hardcoded facet weights
3. fetch unowned (kNN, capped 100)
4. _fetch_owned_pool (capped 100, played-out filtered, LEFT JOIN hltb)
5. _score_pool × 2 (PlaystyleScorer / SimilarScorer / MoodScorer per mode)
6. _apply_preferences × 2            ← NEW: multiplicative facet weights
   ↳ also extracts facets for DecisionItem.facets field
7. Split owned_scored into active + abandoned subsets
   normalize_scores × 3 (active_owned, abandoned_owned, unowned)  ← NEW: 3-way split
8. Sort combined desc by raw_score, assign rank
9. classify() per candidate
10. Group by verdict
11. dedupe_by_franchise per section   ← NEW: max 1 per stem
12. Cap per section
```

**Backend feedback_reason prep (UI deferred to next PR).** Migration `0009_feedback_reason` adds a nullable `feedback_reason` column on `recommendation_feedback` with CHECK in `{wrong_subgenre, played_and_bounced, too_old, wrong_series, wrong_combat_style, too_similar, not_enough_variety, already_played_elsewhere}`. The route accepts the field; pre-v2 clients omitting it still succeed (null-default).

**Test posture:** backend 416 passed (334 baseline → +82 this PR), same 2 pre-existing failures. Frontend 16 Vitest tests unchanged + green. ruff + mypy clean on all new files.

**Locked decisions added this PR (don't reintroduce):**

- Abandoned owned → LIKELY_BOUNCE has HIGH confidence regardless of score. The empirical bounce evidence is stronger than any score-band call.
- Three-pool normalisation (active-owned, abandoned-owned, unowned) is intentional. Two-pool normalisation lets abandoned games' preference-boosted scores dominate the owned-pool max and suppress active-backlog scores below SCORE_HIGH — i.e. exactly the failure that emptied PLAY_NEXT.
- Preferences apply BEFORE normalisation. Applying after means top-of-pool stays at 1.0 regardless and the relative reordering is wasted.
- `dedupe_by_franchise` is per-section, not global. Different verdicts can hold different items from the same franchise (e.g. Civ VI in BUY_OR_WISHLIST + Civ IV in LIKELY_BOUNCE for an abandoned-owner). Within a single verdict, only one survives.
- Per-user prefs are hardcoded for Dennie in `decision/preferences.py`. The function `get_preferences(steam_id)` is shaped for a Stage B DB-backed lookup so call sites won't change when persistence lands.

---

## Decision Report v1 (the commercial wedge — shipped + hardened)

**Premise.** Generic recommendations are commodity. The wedge is helping the user *decide*: play tonight from backlog, wishlist a strong fit, save for later, skip entirely, or "you've already played this elsewhere." The product surface shifted from "a list of 10 games" to "four buckets of decisions, each with an actionable verdict + risk callout + Steam store CTA."

**Hardening pass (2026-05-15).** Six fixes shipped:

1. **Steam store CTA on every card** — clickable cover + visible "View on Steam ↗" button, `target="_blank" rel="noopener noreferrer"`. Skipped (null-safe) when `app_id` is null (IGDB-only cross-platform items, when those arrive).
2. **Per-verdict feedback buttons** — `FEEDBACK_BUTTONS_BY_VERDICT` map in `decision-card.tsx`. PLAY_NEXT shows "Playing tonight / Not feeling it"; BUY_OR_WISHLIST shows "Wishlist / Not for me / Already played elsewhere"; WAIT_FOR_SALE shows "Wishlist for later / Skip"; LIKELY_BOUNCE shows "Good call, skip / I'll try anyway"; ALREADY_PLAYED_RISK shows "Yes, played / No, fresh to me". Backend enum unchanged — the 8 allowed `user_action` values still all submittable via API.
3. **"Wait for sale" relabeled to "Wishlist for later"** in the UI — both `SECTION_LABELS[Verdict.WAIT_FOR_SALE]` (server-side) and `VERDICT_BADGE.WAIT_FOR_SALE` (client-side). Backend `Verdict` enum value stays `WAIT_FOR_SALE` for analytics/feedback-row stability. We don't have Steam price data; promising sale intelligence we don't have was overclaiming.
4. **Played-out filter in `_fetch_owned_pool`** — owned games above the played-out threshold are dropped from the PLAY_NEXT candidate pool. HLTB-aware: when `hltb_main_hours` is known, exclude when `playtime_hours >= hltb_main_hours × 0.5`. Falls back to a flat 50h ceiling when HLTB is null. Constants `_PLAYED_OUT_FLAT_HOURS` (50) and `_PLAYED_OUT_HLTB_FRACTION` (0.5). The abandoned-set is still computed over the *full* owned library — abandoned status is independent of played-out exclusion.
5. **Empty sections hidden** — `decision-report-client.tsx`'s new `SectionsOrEmptyState` component filters out empty buckets entirely (no more "No items in this bucket" placeholder copy). When *all* sections are empty, renders one informative empty state instead. Notes banner always renders alongside (still useful for degradation hints).
6. **Frontend test infrastructure** — Vitest + RTL + jsdom + jest-dom installed. 16 frontend tests (CTA presence/absence, verdict-specific button sets, click submits correct action, empty-section hiding, all-empty fallback, notes banner). `pnpm test` runs them.

**API.**

- `POST /recommend/decision-report` — body `{mode: "similar"|"playstyle"|"mood", limit_per_section: 1-10}` (default 5). Returns `{steam_id, source_mode, sections[], items[], notes[]}` where `items[]` is the flat top-N for analytics and `sections[]` is the grouped UI layout. Consumes one daily refresh quota slot. Same auth + CSRF posture as `/recommend`.
- `POST /recommend/feedback` — body `{app_id, igdb_game_id, mode, rank, score, verdict, shown_reason, user_action, feedback_note?}`. **Does not consume quota** — feedback is always free. CHECK validates `user_action` against the allowed set and requires `app_id` OR `igdb_game_id`.

**Verdict precedence (locked, see `decision/verdicts.py` docstring):**

1. `ALREADY_PLAYED_RISK` — cross-platform unlock evidence (`player_unlocks.igdb_game_id` match with `source != 'steam'`). Always HIGH confidence. Empty until PSN ingest lands.
2. `LIKELY_BOUNCE` — dropped-curve evidence (long HLTB game + `dominant_curve_shape == "dropped"`). Beats PLAY_NEXT on conflict: behavioural pattern is stronger signal than ownership.
3. `PLAY_NEXT` — owned, not abandoned, score ≥ SCORE_HIGH (0.80 post-normalisation).
4. `BUY_OR_WISHLIST` — unowned + score ≥ SCORE_HIGH.
5. `WAIT_FOR_SALE` — unowned + score ≥ SCORE_MEDIUM (0.55), AND the safe LOW-confidence default for anything else. Never pushes a purchase.

**Confidence (per item):** HIGH ≥ 0.80, MEDIUM ≥ 0.55, LOW < 0.55. Pinned to the same thresholds the classifier uses.

**Per-item shape (mirrors the frontend `DecisionItem` type one-for-one):**
```
app_id, igdb_game_id (nullable), name, cover_url, score, verdict,
confidence, why_this_fits, risk (nullable), best_time_to_play (nullable),
evidence_tags[], source_mode ("similar"|"playstyle"|"mood"|"mixed"), rank
```

**Safe-degradation contract.** Each field has a documented "no signal" form so the report still renders for cold-start / no-cross-platform / no-curve users:
- `igdb_game_id` → `None` when the catalog row isn't backfilled yet (Step 1's `canonical-ids` job hasn't run).
- `risk` → `None` when there's no honest warning. Templating returns `None` rather than placeholder text.
- `best_time_to_play` → `None` when the user has zero `weekday_distribution`/`hour_distribution` activity.
- `ALREADY_PLAYED_RISK` → bucket stays empty (and a top-level `note` says "cross-platform play history not available yet") until PSN ingestion fills `player_unlocks` with non-Steam rows.
- No taste embedding at all → empty sections in canonical order + a "sync your Steam library" note.

**Feedback table (`recommendation_feedback`, migration 0007).** Denormalised by design: `mode`, `rank`, `score`, `verdict`, `shown_reason` are written at submission time so the row stays interpretable when scorers/templates evolve. Allowed `user_action` values (DB CHECK): `interested`, `not_interested`, `already_played_elsewhere`, `wishlisted`, `installed`, `played`, `good_pick`, `bad_pick`. **Per-verdict UI surfaces (post-hardening):** PLAY_NEXT → played/not_interested; BUY_OR_WISHLIST → wishlisted/not_interested/already_played_elsewhere; WAIT_FOR_SALE → wishlisted/not_interested; LIKELY_BOUNCE → good_pick/interested; ALREADY_PLAYED_RISK → already_played_elsewhere/interested. All 8 actions remain submittable via the API for future hooks.

**Validation gate (replaces the "≥3 picks acted on" check).** Run:
```sql
SELECT user_action, COUNT(*) FROM recommendation_feedback
WHERE user_steam_id = 76561198000001001
  AND user_action IN ('good_pick', 'interested', 'wishlisted', 'installed', 'played')
GROUP BY user_action;
```
Stage A is done when the sum is ≥ 3.

**Locked decisions (don't reintroduce):**

- Scoring is unchanged. The Decision Report composes the existing scorers; no new ML, no new tuning. If you reach for "let's adjust the score formula in service.py" — wrong file.
- LLM narration stays parked. Templates are deterministic for v1 so Stage B's LLM swap is a single wiring change (it'll read the same `evidence_tags` + `score` + `risk` structure).
- Owned-backlog scoring uses the SAME mode (Similar / Playstyle / Mood) as the unowned pool. No per-pool mode mixing in v1; "mixed" is reserved in the `SourceMode` type for future use.
- Feedback rows are denormalised on purpose. Re-deriving `score`/`verdict`/`shown_reason` from a join with a mutating engine would silently invalidate historical signal.
- `Verdict.WAIT_FOR_SALE` enum value stays. The UI relabel ("Wishlist for later") is cosmetic-only — feedback rows + analytics queries continue to use `WAIT_FOR_SALE` so historical data stays joinable.
- Played-out filter is **owned-pool-only**. Never apply it to the unowned recommendation pool — a high-playtime *unowned* game is impossible by definition (you can't have playtime on a game you don't own). The filter exists only to keep already-engaged backlog titles out of PLAY_NEXT.

---

## Cross-platform ingestion (active workstream)

**Goal:** read achievements + playtime from PSN, Xbox, GOG; cross-reference with Steam so the recommender sees the player's true catalog (caught during gate check — RE2 was recommended because user owns it on PS5, not Steam) and behavioural traits aggregate across stores.

**Platform tradeoffs locked in:**

| Platform | Path | Auth | TOS | Status |
|---|---|---|---|---|
| PSN | `psn-api` / `PSNAWP` reverse-engineering mobile API | NPSSO cookie paste, ~60d expiry | gray; not sanctioned | step 3 — design decided, code not started |
| Xbox | OpenXBL (xapi.us) | $5/mo API key | sanctioned (third-party) | step 5 — only if needed |
| GOG | local `galaxy-2.0.db` SQLite | one-time file upload | local file read | step 4 — only if user uses Galaxy |
| Epic | none viable | — | — | **skipped** — no public library API |

**Q1/Q2/Q3 decisions agreed this session:**
- **Q1 — Playtime merge across platforms:** YES. PSN 80h Hades + Steam 12h Hades = 92h for the `taste_embedding` weighting. Stronger signal beats per-store silo.
- **Q2 — PSN trophies into `session_analysis.py`:** YES for aggregate traits (weekday/hour distributions, session count, median session length, binge coefficient — more timestamps = better signal). NO for per-game completion curves — those stay platform-scoped because PSN trophies and Steam achievements have different unlock densities and the same game on both platforms may have been played in different life phases. Implement via a `source: enum("steam"|"psn"|"xbox")` column on the existing `PlayerAchievement` table (renamed to `PlayerUnlock` in step 2's migration).
- **Q3 — Solo scope:** Stage A is single-user (you only). NPSSO token paste UX is brutal for multi-user; storing encrypted tokens for 10k users is real security work; TOS risk scales with userbase. Punt productionising to Stage B alongside Stripe + auth UX.

**Build order:**

1. ✅ **IGDB canonical IDs (code written, not yet run)** — adds `igdb_game_id` + `igdb_external_game_id` to `catalog_games`; new `python -m hyperion.catalog canonical-ids` command. Code lives in `backend/src/hyperion/catalog/igdb.py` + `canonical_ids.py`. Migration `0005_igdb_canonical_ids`. 16 unit tests, all passing. **Runtime verification waits on user**: (a) register a Twitch app, (b) set `IGDB_CLIENT_ID` + `IGDB_CLIENT_SECRET` via `just edit-secrets`, (c) Docker up + `just dev` + `alembic upgrade head` + run `uv run python -m hyperion.catalog canonical-ids`. Expected: ~80 IGDB requests, <60s wall, most of 19,219 catalog rows mapped; expect a long tail of "no IGDB match" for obscure regional releases (marked with `igdb_external_game_id = 0` sentinel so re-runs skip them).
2. ✅ **`PlatformIdentity` table + `PlayerUnlock` rename + cross-platform columns (code written, not yet run)** — migration `0006_player_unlocks_and_platform_identities`. Schema changes:
   - `player_achievements` renamed → `player_unlocks`.
   - `app_id` INT replaced with `source_game_key` TEXT (Steam stores `app_id::text`; PSN concept ID, Xbox TitleId, GOG ID later).
   - Adds `source` TEXT NOT NULL DEFAULT 'steam' with CHECK constraint to {steam, psn, xbox, gog}.
   - Adds denormalised `igdb_game_id` BIGINT (backfilled from `catalog_games` for Steam rows in the migration itself; PSN/Xbox/GOG ingestion fills it at write time).
   - PK rebuilt as `(steam_id, source, source_game_key, api_name)`.
   - New indexes `idx_pu_steam_source` + `idx_pu_igdb_game`; old `idx_pa_steam_app` dropped.
   - **New `platform_identities`** table: `(user_steam_id, platform)` PK + `external_id`, `auth_payload_encrypted` (BYTEA, app-layer encrypted), `token_expires_at`. Multi-user productionisation punted to Stage B per Q3.
   - Existing `ingestion/store.py:upsert_achievements` hardcodes `source='steam'`. `profile/builder.py` filters `PlayerUnlock` to `source='steam'` for backward compat; cross-source aggregation lands when PSN data exists.
   - Suite still 267 passed, same 2 pre-existing failures. Migration not yet applied — runtime verification next session.
3. **PSN ingestion against the test user's PSN account** — psn-api library, NPSSO from `playstation.com` devtools, trophy unlock timestamps + PS5 playtime. Trophy writes go into `player_unlocks` with `source='psn'`, `source_game_key=<PSN concept ID>`, `igdb_game_id` resolved via `IGDBClient.lookup_external_games(CATEGORY_PLAYSTATION, [...])`. Profile builder rewires to aggregate behavioural traits across sources at this point (currently Steam-only).
4. **GOG ingestion via `galaxy-2.0.db` upload** — only if the user actually has meaningful GOG playtime.
5. **Xbox via OpenXBL** — only if RE2-class cross-platform misses keep happening on Xbox titles.

### Twitch app registration (required before step 1 runs)

1. Go to https://dev.twitch.tv/console/apps → Register Your Application.
2. Name: anything (e.g. "Hyperion"). OAuth Redirect URL: `http://localhost` (IGDB uses client-credentials, redirect is unused but required). Category: "Application Integration."
3. After creation, copy the Client ID. Click "New Secret" to mint the secret.
4. Run `just edit-secrets`, fill in `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET`, save (re-encrypts via sops).
5. Run `just bootstrap` to re-split into `backend/.env`.

### IGDB integration design notes (locked in)

- **Canonical ID = IGDB `game` ID.** No abstract `Game` table — `igdb_game_id` IS the canonical column on `CatalogGame`. If we ever leave IGDB, treat its ID as one of many sources and build a canonical table then. Premature today.
- **Per-UID duplicate handling:** when IGDB returns multiple `external_games` rows for the same Steam app_id (regional re-releases, dupes), pick the lowest `game` ID — that's the oldest canonical entry and almost always the "main" record. Test `test_lookup_picks_lowest_game_id_on_duplicates` pins this behaviour.
- **No-match sentinel:** rows IGDB has no Steam entry for get `igdb_external_game_id = 0` written so re-runs skip them. The SELECT filter in `canonical_ids.py` is `igdb_game_id IS NULL AND (igdb_external_game_id IS NULL OR igdb_external_game_id != 0)`.
- **Token lifecycle:** Twitch client-credentials tokens last ~60 days. The client refreshes proactively when within 1 day of expiry (wall-clock `time.time()`, not monotonic — so a long-running process surviving system sleep doesn't think a stale token is fresh) and reactively on a 401 with one retry. In-memory only; no DB persistence.
- **Stage A enrichment, not a service secret.** IGDB credentials sit alongside `STEAM_API_KEY` in the same SecretStr posture; not Stage B placeholders. Adding them to `BACKEND_KEYS` in `scripts/bootstrap.sh` is the only env-split touchpoint.

---

## Decisions locked in

- **pgvector array truthiness:** always `is not None and len(x) > 0`, never `if x:`. Don't reintroduce.
- **Top-10 playtime cap for taste_embedding:** profile builder slices to top-10 by playtime before the weighted centroid.
- **Abandoned game filter:** >2hr playtime + 90+ day inactivity excludes from candidates.
- **Mode tags are not genre signal:** `_MODE_TAGS` set hard-codes Singleplayer/Multiplayer/Co-op/PvP/PvE/MMO/Local Multiplayer/etc. Filtered out of both the candidate's signature and the user's fingerprint before genre-alignment checks.
- **Behavioural traits override heuristics when available:** `_inferred_session_fit` falls back to the legacy `session_profile` bucket only when `inferred_median_session_hours == 0` (cold-start player with no achievements). Don't re-add the 45-min constant anywhere.
- **IDF is a fingerprint *selection* filter, not a weighting filter.** `compute_genre_fingerprint` ranks by `playtime × idf` to decide which tags make the top-15, but the resulting weights are normalised raw playtime. The Playstyle scorer separately multiplies by IDF at scoring time. Don't bake IDF into the fingerprint weights — that double-applies and over-rewards rare tags.
- **`/profile` does not return embeddings.** 1,536-float vectors are large, useless to the UI, and a privacy smell. If a future feature needs them, add a dedicated endpoint with explicit consent UX.
- **Stage A is local-only.** No auth UX work, no Stripe, no LLM narration. Validation gate is solo — user acts on ≥3 recommendations.

---

## Infrastructure notes

- Docker Desktop hosts `hyperion-postgres` (Postgres 16 + pgvector) and `hyperion-redis`. Backend + frontend run on Windows host, not in Docker.
- `.venv` at `backend/.venv`. VS Code diagnostics often misdetect system Python (`C:\Python313`) — ignore sqlalchemy "module not found" warnings unless they surface at runtime.
- Redis is password-protected; `redis-cli` inside the container needs AUTH.
- `python -m hyperion.catalog {seed|enrich|embed|tag-details|canonical-ids}` — all idempotent and resumable. `canonical-ids` additionally needs `IGDB_CLIENT_ID` + `IGDB_CLIENT_SECRET` (Twitch app).
- `just dev` brings up datastores + backend; `just frontend` in a second terminal for the UI. Steam OpenID login at `/auth/steam/login`.
- `just snapshot` runs `python -m hyperion.ingestion ingest` — fetches fresh Steam playtime and writes one row per owned game into `playtime_snapshots`. Wire this to **Windows Task Scheduler weekly** for forward-looking analytics. Schedule example:
  - Open Task Scheduler → Create Basic Task → trigger Weekly, e.g. Sundays 02:00
  - Action: Start a program → `just.exe`, arguments `snapshot`, start-in `X:\Projects\Hyperion`
  - The job is idempotent; firing twice the same day is fine (unique constraint dedupes).
  - First useful diff output appears after ~3 snapshots; seasonal drift after ~8+ weeks.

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

### Worktree state on handoff (2026-05-16)

**Branch:** `claude/agitated-germain-406ce5`. **Status: nothing committed yet.** Four PRs' worth of work sits as uncommitted changes:

1. IGDB canonical IDs scaffolding (Stage 1 of the parked cross-platform workstream)
2. `player_unlocks` rename + `platform_identities` table (Stage 2)
3. Decision Report v1 + Feedback Capture (the commercial wedge)
4. Decision Report v1 hardening (CTAs, per-verdict buttons, played-out filter, "Wishlist for later" relabel, empty-section hiding)
5. Taste Model v2 corrections (abandoned→LIKELY_BOUNCE, three-pool normalisation, facets, preferences, franchise dedup, feedback_reason schema prep)

`git status` shows: 1 staged rename, 15 modified files, 30+ untracked files (entire `decision/` module, facets/preferences/diversity modules, migrations 0005-0009, frontend components + tests, scripts).

**Commit strategy (Dennie's call at session close):**

Preferred — split into 4 PRs in this order:
1. **IGDB + migration reconciliation** (catalog/igdb.py, canonical_ids.py, migrations 0005-0007, models/platform_identity.py, models/player_unlock.py rename, ingestion/store.py source='steam' default, profile/builder.py source filter)
2. **Decision Report v1 + feedback capture** (decision/{verdicts,templates,schemas,service}.py, models/recommendation_feedback.py, migration 0008, routes/decision.py, frontend /decision-report page + DecisionCard, api.ts helpers)
3. **Decision Report hardening** (Steam CTA, per-verdict buttons, "Wishlist for later" rename, played-out filter, hidden empty sections, Vitest+RTL setup + tests)
4. **Taste Model v2 corrections** (abandoned→LIKELY_BOUNCE classifier, three-pool normalisation, facets, preferences, franchise dedup, feedback_reason schema prep, migration 0009)

Acceptable shortcut if branch is staying messy through Stage A — one squash:
```
feat(decision): add decision report and taste model corrections
```
Tag mentally as "validation branch, not clean production history."

**Don't tidy git before validation.** The 10-card pass is the gate. Commit-then-validate is fine; validate-then-commit is also fine; what's not fine is letting tidy-up consume the session and leaving validation pending again.

**DB state:** `alembic_version = 0009` (all migrations applied during the reconcile pass). Schema includes `excluded_games`, `catalog_games.igdb_*`, `player_unlocks` (renamed from `player_achievements`), `platform_identities`, `recommendation_feedback` with `feedback_reason`.

**Process state:** backend + frontend dev servers were started during validation but should be stopped at session end. The next session restarts cleanly with `just dev` + `just frontend` (or just direct uvicorn/pnpm-dev if the worktree's sops env isn't decrypted).

**Real-data Taste Model v2 preview output** (steam_id 76561198000001001, playstyle, limit=5): 4 PLAY_NEXT (Fallout: NV / KOTOR / Stick Fight / FF7), 1 BUY_OR_WISHLIST (MvC Fighting Collection: Arcade Classics), 5 WAIT_FOR_SALE, 5 LIKELY_BOUNCE (all owned+abandoned fighters: KoF XV, KoF XIII, Tekken 8, GG XX, DBFZ), 0 ALREADY_PLAYED_RISK. Captured live; reproducible via `uv run python scripts/preview_decision_report.py playstyle 5`.

### ⚠️ THE pending validation — the actual reason all this code exists

**Dennie has not yet done the 10-card pass.** All the QA + diagnosis + Taste Model v2 work was driven by ONE preview run against real data; we haven't yet recorded a single `recommendation_feedback` row. The validation gate query is still:

```sql
SELECT user_action, COUNT(*) FROM recommendation_feedback
WHERE user_steam_id = 76561198000001001
  AND user_action IN ('interested', 'wishlisted', 'installed', 'played')
GROUP BY user_action;
```

Stage A is done when the sum is ≥ 3.

**Procedure for next session:**

1. Bring services up: `just dev` + `just frontend` (datastores stay up between sessions). If sops/age aren't set up in the worktree, run uvicorn + pnpm dev directly — `backend/.env` was copied from main during the migration-reconcile pass.
2. Sign in via Steam OpenID at `http://localhost:8000/auth/steam/login`.
3. Open `http://localhost:3000/decision-report` in all three modes (Similar / Playstyle / Mood).
4. Click feedback buttons honestly. Submit at least 3-5 actionable signals.
5. Run the validation query. If gate clears → Stage A is validated, the wedge is real, move to Stage B prep. If not → diagnose per the failure-mode map (bad picks vs bad verdicts vs bad reasons vs good-picks-no-action).
6. **Don't add new code until the validation has run.** The temptation to keep polishing without user signal is the failure mode that gave us the v1→v2 cycle.

### The actual decision criterion

After the 10-card pass, the question is:

> **Does the decision report make Dennie want to act?**

- **Yes** (≥3 honest positive actions, ≥1 game actually played or queued) → PSN ingestion is justified as the next workstream. Better cross-platform data sharpens the wedge.
- **No** (fewer positive actions, or actions that feel performative not genuine) → the model still isn't commercially compelling. Don't add data; fix the model. Diagnose per the failure-mode map (bad picks → scoring; bad verdicts → classifier; bad reasons → templates; good picks no action → UX/value-prop).

Either way: **no PSN, no LLM, no model tuning until the validation run completes.**

### Known follow-up (do not chase before validation lands)

**Owned + active + medium-score lands in WAIT_FOR_SALE LOW.** Identified during Taste Model v2 verification. The classifier has no middle band for owned games scoring between SCORE_MEDIUM and SCORE_HIGH — they default to WAIT_FOR_SALE LOW, which is mislabelled (you can't "wait for a sale" on a game you already own). Symptom: Ori, HL2, Grim Fandango, XCOM EU, Worms Clan Wars are owned by Dennie and appear in WAIT_FOR_SALE LOW. Fix would be either a new bucket ("Maybe replay") or a softer PLAY_NEXT LOW gate. **Don't ship this until v2 has been validated with real feedback** — premature additional buckets just inflate scope.

**Batch 4 — Decision Report v1 + Feedback Capture (from 2026-05-13 session, this session)**

Independent of Batches 2/3 — the report endpoint works without IGDB IDs (just leaves `igdb_game_id` null on items, and ALREADY_PLAYED_RISK stays empty). Migration 0007 only adds the `recommendation_feedback` table, no relations to other migrations.

1. `alembic upgrade head` — applies migration `0007_recommendation_feedback`. Sanity check:
   ```sql
   \d recommendation_feedback
   -- Empty until first user interaction:
   SELECT COUNT(*) FROM recommendation_feedback;  -- 0
   ```
2. Smoke-test the report endpoint from a logged-in browser console (assumes you're signed in via Steam OpenID):
   ```js
   const csrf = (await (await fetch("http://localhost:8000/api/csrf", {credentials: "include"})).json()).token;
   const r = await fetch("http://localhost:8000/recommend/decision-report", {
     method: "POST", credentials: "include",
     headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf},
     body: JSON.stringify({mode: "playstyle", limit_per_section: 5})
   });
   console.log(await r.json());
   ```
   Expect: 200; `sections` array of 5 (one per verdict, in canonical order); `items` flat list; `notes` warning that cross-platform is dormant.
3. Open `/decision-report` in the browser. Confirm the four (+1) sections render with verdict badges + confidence chips + reasons + feedback buttons. Click a feedback button → it should grey out and say "Recorded: good_pick" (or similar).
4. Verify the feedback row landed:
   ```sql
   SELECT id, user_steam_id, app_id, mode, verdict, user_action, shown_reason, created_at
   FROM recommendation_feedback ORDER BY id DESC LIMIT 5;
   ```
5. Validation gate (replaces "≥3 picks acted on"):
   ```sql
   SELECT user_action, COUNT(*) FROM recommendation_feedback
   WHERE user_steam_id = 76561198000001001
     AND user_action IN ('good_pick', 'interested', 'wishlisted', 'installed', 'played')
   GROUP BY user_action;
   ```
   Stage A is done when the sum is ≥ 3.

If the report comes back empty: check `notes` for the cold-start "sync your Steam library" or "no candidates" hints — those tell you whether the issue is profile or catalog. If feedback POST returns 422, the route's Pydantic + DB CHECK guards are doing their job — `user_action` or `mode` is out of the allowed set.

### Path A — hit the gate, then Stage B prep

1. Open `/decision-report` in all three modes (Similar / Playstyle / Mood) against your real library and click feedback buttons. The validation gate is **3 rows in `recommendation_feedback` with `user_action` in {good_pick, interested, wishlisted, installed, played}** — see Batch 4 query.
2. If the gate clears, Stage A is done. The wedge is validated; move to Stage B prep.
3. Stage B scope to consider: Stripe + Pro tier, LLM Taste Narrative (reads `evidence_tags` + `score` + `risk` from the decision-item shape — wiring is one swap), Sale Radar, affiliate links, public Steam OAuth UX polish, ~4x catalog expansion to full Steam (~80k).

### Path B — more engine polish

Rough priority:

1. **Continue cross-platform ingestion** (see "Cross-platform ingestion" section above) — after step 1 backfill verified, the next deliverable is the `PlatformIdentity` + `PlayerUnlock` migration, then PSN. This subsumes the older "already played blocklist" parked item (item 3 below) because PSN ingestion gives us authoritative cross-platform ownership rather than a manually-maintained list.
2. **Structured explanation traces** — spec §5 calls for a rich `explanation` object (trait contributions, nearest-neighbor refs, score breakdown). Currently flat `reasons: string[]`. Raw data is in `ScoredGame`. Upgrade path is just a schema + formatter. Pro-tier LLM narration eventually reads this.
3. **Start forward-looking weekly playtime snapshots** — scheduled task snapshots `owned_games.playtime_forever` weekly into `playtime_snapshots`. Diff week-over-week = per-game weekly playtime. Complements `unlock_time` (only fires for achievement-holders) and captures non-achievement games. Cheap: one query/week, tiny storage. After 6 months: real "what you were into in July vs December" view.
4. **Reverse-engineer Steam Year in Review** — `store.steampowered.com/yearinreview/{steam_id}/{year}/` renders real per-year playtime. Data is lazy-loaded client-side; needs devtools inspection to find the JSON endpoint. Annual granularity covers 2022-2025 and catches non-achievement games the `unlock_time` path misses.
5. **Mood reason enrichment** — cite specific recently-played titles the candidate resembles (mirror Similar's "Similar to 732hrs in Civ VI" pattern).
6. **Tune genre-alignment false positives** — CoH 3 and DoW III got penalised because their RTS/Wargame distinctive tags don't overlap with the user's fingerprint even though the user might enjoy them. Top-15 fingerprint expansion partially addressed this; IDF-weighted selection (this session) probably shifted things further — re-test before tuning. Consider loosening `_GENRE_MISMATCH_FACTOR` from 0.7 to 0.8, or checking signature overlap against a looser tag-family hierarchy.
7. **DNA card polish** — current `/dna` lands the wiring but the card was designed against a more polished demo (Steam persona name, share URL, etc). Add `persona_name` to the session, expose via `/profile`, replace "Your DNA" placeholder. Maybe add a "Reset/refresh profile" action since `build_profile` is computed on-demand.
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
