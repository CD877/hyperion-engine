# Hyperion — Design Spec

**Date:** 2026-04-14
**Author:** Dennie Charles (with Claude, brainstorming session)
**Status:** Draft, pending review

## 1. Product Summary

Hyperion is a game recommendation engine that builds a deep gamer profile from Steam data (owned games, playtime, achievements, play rhythm) and predicts what a gamer should play next. Unlike genre-based "if you liked X, you'll like Y" engines, Hyperion tries to capture *how* a player plays — completionist vs. grazer, marathon vs. short-burst, difficulty-seeker vs. comfort-player — and uses those signals to surface recommendations that match the player's rhythm even across genres.

**Core differentiator:** a "playstyle-first" recommendation mode that weights how-you-play signals at 80% and taste similarity at 20%, producing cross-genre surprises justified by structured trait explanations.

**Stance:** Steam-only for v1, architected so other providers (PSN, Xbox, GOG, Epic) can plug in later without disturbing the profile or recommender modules.

## 2. Staged Rollout

The product ships in three stages. Each stage has a concrete gate and a clear money model. Stage gates are honest — a failed validation is a reason to stop or pivot, not push on.

### Stage A — Personal tool (Months 0–3)

One user (the author). Full engine working locally. All three recommendation modes. Structured "Why?" explanations. Gamer DNA share card built to final-polish quality because it doubles as the project's visual benchmark.

**Gate to stage B:** the author personally acted on ≥3 recommendations (bought or played) that they wouldn't have found otherwise. This is the validation that matters — not user counts, not revenue.

**Money:** $0 in, ~$15/mo out. Pure cost center. Expected and correct.

### Stage B — Public consumer launch (Months 4–9)

Public web app, Steam OAuth sign-in, free + Pro ($4–5/mo) tiers live with Stripe, LLM Taste Narrative feature, Sale Radar, affiliate links (Steam, Fanatical, Humble) on every recommendation. Catalog expanded from ~20k to full Steam catalog (~80k games).

**Money in:** Pro subscriptions are the primary revenue stream (breaks even on infra with ~20 Pro users). Affiliate revenue compounds with traffic but is small at this scale.

**Money out:** $40–80/mo infra, ~$0.05/Pro user/month for LLM narration, transactional email.

**Target by end of stage B:** 5k–15k free users, 2–4% Pro conversion, $500–2k/mo gross. These are "if things go okay" numbers, not promises.

**Launch playbook:** Lead with the Gamer DNA card on r/Steam, r/patientgamers, r/gamingsuggestions. Share the author's own DNA card on Twitter/Bluesky. Design the OpenGraph preview to be irresistibly shareable. HN Show HN only once there are ~100 Pro users and a credible story.

### Stage C — B2B / data layer (Month 10+)

Only launched if stage B works. Not a rebuild — the same Python backend now exposes paid APIs, sells aggregate playstyle insights to publishers, and offers embedded recommendation widgets for indie marketplaces and newsletters. The consumer app is the data flywheel; stage C is where that data becomes the moat.

**Money:** Target one $2k/mo API customer + aggregate insight sales by month 15+. Realistic upper band: $5k–15k/mo by year 2 if all stages compound.

## 3. Architecture

Python modular backend + Next.js frontend. Four logical modules in one backend codebase — these are boundaries for understanding and testability, **not** microservices. One deploy, one repo in stage A.

```
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│ 1. Ingestion     │───▶│ 2. Profile       │───▶│ 3. Recommender   │
│ (provider adapt.)│    │ (playstyle model)│    │ (modes + ranker) │
└──────────────────┘    └──────────────────┘    └──────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
    ┌──────────────────────────────────────────────────────────┐
    │ 4. Catalog + Vector Store (Postgres + pgvector)          │
    │    games, tags, embeddings, HLTB, reviews                │
    └──────────────────────────────────────────────────────────┘
                                ▲
                                │
                        ┌───────┴────────┐
                        │  Web / API     │
                        │  (Next.js)     │
                        └────────────────┘
```

### Module boundaries

**Ingestion.** Knows about external providers (Steam Web API in v1). Exposes one internal interface: `get_player_profile(steam_id) → NormalizedPlayerData`. Adding a new provider is one new adapter; no other module changes. This is the plug point for PSN/Xbox/GOG in the future.

**Profile.** Pure functions. Takes `NormalizedPlayerData` and produces a `PlayerProfile` object (traits + embedding). No I/O in core functions — I/O lives at the edges. Easy to test with fixtures. This module is the "story of how they play."

**Recommender.** Takes a `PlayerProfile` + a `mode` and returns ranked games from the catalog. All three modes are different scoring strategies over the same candidate pool.

**Catalog + Vector Store.** Postgres with `pgvector`. Holds the universe of games, their embeddings, and enrichment data (HLTB, review scores, Steam tags, achievement schemas). Refreshed by a nightly background job, never by user requests.

### Stack

- **Backend:** Python 3.12, FastAPI, `sentence-transformers` for embeddings (`all-MiniLM-L6-v2`, 384-dim, local, free), `howlongtobeatpy` for length data.
- **Frontend:** Next.js 14 (App Router), shadcn/ui + Tailwind, Framer Motion for micro-interactions.
- **Data:** Postgres 16 + pgvector for catalog, embeddings, and user data. Redis for Steam API response caching.
- **Auth:** Sign in with Steam (OpenID).
- **Hosting (stage A):** Single Hetzner VPS (~$8/mo) running the whole stack via Docker Compose.
- **Hosting (stage B+):** Same VPS scaled up, managed Postgres, Cloudflare in front. Stripe for payments.

### Why this stack over alternatives

Full-stack TypeScript monolith was considered and rejected: the ML/data ecosystem is weaker in TypeScript and a recommendation engine is primarily a data problem. Two-language setup is a one-time weekend tax; the library gap is permanent. Serverless was rejected because embedding computation and nightly catalog refreshes don't fit the model, and cold-starts hurt recommendation UX.

## 4. The PlayerProfile (data model)

This is the heart of the product. The profile answers two different questions with two different representations:

- **What does the player like?** → `taste_embedding`, a 384-dim vector, computed as the playtime-weighted average of embeddings for games they've actually played.
- **How does the player play?** → `traits`, a structured bag of signals extracted deterministically from playtime, achievements, and session patterns.

```python
PlayerProfile(
    steam_id: str,
    taste_embedding: Vector(384),       # weighted avg of played game embeddings
    traits: {
        completionist: 0.78,            # avg achievements earned / available
        stickiness: 0.62,               # % of library with >20hrs played
        session_profile: "marathon",    # short-burst | medium | marathon
        difficulty_seeker: 0.31,        # ratio of rare achievements earned
        genre_fingerprint: {rpg: 0.4, strategy: 0.3, ...},
        recency_drift: {from: "rpg", to: "roguelike"},
    },
    recent_context: [last 10 games with hours + completion %],
    generated_at: timestamp,
)
```

### Derived signals

- **Completionist score (0–1):** Mean of `achievements_earned / achievements_available` across games with ≥2hr playtime. Weighted toward games the player actually engaged with, not drive-by purchases.
- **Session length profile:** Inferred from 2-week playtime vs. historical estimates. Categorized as short-burst (<1hr avg session), medium (1–3hr), or marathon (3hr+).
- **Stickiness:** Ratio of >20hr games vs. <2hr games in the library. High = finishes things; low = grazer.
- **Genre fingerprint:** Weighted vector across genres, weighted by **hours played, not games owned.** Critical distinction — someone with 2,000 hours in CS:GO and 50 unplayed RPGs is a competitive player, not an RPG fan.
- **Difficulty seeker:** Proportion of earned achievements with <10% global unlock rate. Distinguishes hardcore players from comfort players.
- **Recency drift:** Compares last 30/90 days against lifetime patterns. Detects mood shifts. Input to Mood mode.
- **Abandonment pattern:** Games with >5hrs then nothing for 90+ days. Some players hate this (dropped = boring); others welcome palate cleansers. Recorded but not yet used in scoring.

### Cold start (small libraries)

- **<10 games with playtime:** Force Similar mode only, show "profile maturing" banner. Don't fake confidence we don't have.
- **10–30 games:** Traits get confidence intervals, trait-based scoring is down-weighted proportionally.
- **30+ games:** Full engine.

## 5. The Recommender

### Candidate retrieval (shared by all three modes)

1. Start from the full catalog (~20k in stage A, ~80k in stage B).
2. Filter: not already owned, minimum review threshold (>50 reviews), availability.
3. Vector search: top 500 games nearest to user's `taste_embedding` via pgvector kNN.

This reduces the scoring pool to ~500 candidates before any mode-specific logic runs. Keeps latency low and scoring costs bounded.

### Mode 1 — Similar

"More of what you loved." Ranks purely by cosine similarity to the user's top-3 most-played games' embeddings (not the profile centroid — averaging blurs strong preferences). Slight recency decay prevents #1 from being a 2015 CRPG the user already tried twice.

```python
score = max(cosine(game.embed, top_game.embed) for top_game in user.top_3)
        * recency_decay(game.release_year)
```

### Mode 2 — Playstyle (the differentiator)

"Stretch picks that fit how you play." Ranks by trait compatibility primarily, with taste similarity as a soft filter. Starts at **80% traits / 20% taste** — aggressive on purpose, tuned back to 60/40 only if early testing shows it's too erratic. This weighting is a config value, not a code constant, so it can be A/B tested.

```python
score = cosine(game.embed, user.taste_embedding) * 0.2
      + trait_match(game.traits, user.traits) * 0.8

# trait_match is a weighted sum of:
#   - session_length compatibility
#   - achievement depth vs. completionist score
#   - stickiness fit (linear campaign vs. infinite loop)
#   - difficulty curve vs. difficulty_seeker score
```

Game traits come from catalog enrichment: HowLongToBeat for length, Steam achievement schemas for depth, Steam tags like "grinding", "relaxing", "story-rich" for stickiness and intensity signals.

### Mode 3 — Mood

"Right now, this week." Uses `recent_context` heavily. Detects the dominant pattern in the last 30 days and reinforces it — the palate-cleanse toggle discussed during brainstorming was dropped as invented complexity.

```python
score = cosine(game.embed, recent_context_centroid) * 1.0
      + session_length_match(game, recent_sessions) * 0.5
```

### Explanation traces

Every recommendation returns a structured `explanation` object built during scoring: which traits contributed, which of the user's games it's nearest to, which factors pushed it up or down, the raw scoring breakdown. **The structured "Why?" free-tier display is just a formatter over this object. The Pro prose "Why?" is the same object narrated by an LLM.** Same data, two presentations.

### Diversification

The top-20 gets a simple MMR (maximum marginal relevance) re-rank pass. Ensures breadth in the top results — 10 slight variations of the same game is a bad result set even if each scores highly.

## 6. UX Principles

The free-to-Pro conversion argument is polish. Super-clean UI isn't decoration; it's the product's biggest commercial lever. Concrete rules:

1. **Design system from day one.** shadcn/ui + Tailwind, custom theme. No generic SaaS default look. Dark gamer-y identity with character.
2. **Build the Gamer DNA card in week 1** as the polish benchmark. Everything else in the UI inherits from that bar. If the DNA card isn't screenshot-worthy enough that a friend says "cool, can I have one?", it isn't done.
3. **Micro-interactions earn their keep.** Framer Motion on profile trait bars, Why-card expansions, Taste Narrative typing animations. Cost: trivial. Payoff: perceived premium quality.
4. **Recommendation cards are the product's face.** Spend real time on the rec card component — typography hierarchy, cover screenshot, tag pills, structured "Why?", affiliate CTA. Viewed thousands of times per user.
5. **Onboarding is the conversion funnel.** Steam login → 20-second "analyzing your playstyle" reveal with real signals appearing one by one → Gamer DNA card → first recommendations. 60 seconds, end to end. That's the pitch.
6. **No ugly stage B.** Stage B launches when the polish is ready, not when the engine is. A brilliant engine in an ugly app gets a shrug. A good engine in a gorgeous app gets screenshots.

**Budget ~30–40% of stage A/B time on UI polish**, not 10%.

## 7. Free vs. Pro

| Feature | Free | Pro ($4–5/mo) |
|---|---|---|
| All 3 recommendation modes | ✅ | ✅ |
| Full player profile + traits | ✅ | ✅ |
| Structured "Why?" / "Why not?" | ✅ | ✅ |
| Affiliate links | ✅ | ✅ |
| Refreshes per day | 3 | unlimited |
| Taste Narrative (LLM-generated story) | — | ✅ |
| Prose "Why not?" (LLM-narrated) | — | ✅ |
| Taste drift tracking (3/6/12 month charts) | — | ✅ |
| Sale Radar (email on price drops) | — | ✅ |
| Curated event lists ("10 games for Summer Sale") | — | ✅ |
| Gamer DNA share card (public page) | — | ✅ |
| Multi-platform sync (stage B+) | — | ✅ |
| API access (stage B+) | — | ✅ |

**Design principle behind the split:** the whole engine is free. Pro gates compute-heavy features (LLM narration), ongoing-value features (drift tracking, Sale Radar), and convenience (unlimited refreshes, share card). Users can genuinely decide if they like the product before paying.

**Why this works:**

- Drift tracking gets more valuable the longer a user stays subscribed (6 months of history > 1) → natural retention.
- Gamer DNA share card is free marketing — every share recruits new users.
- Affiliate revenue and Pro revenue reinforce each other; they don't compete.

### Rough economics at stage B

Ballpark, not promises. 10,000 free users × 3% Pro conversion × $4.50 = **~$1,350/mo** subs. Affiliate at that scale (5% click × 2% conversion × $20 × 5% commission) = **~$100/mo**. Infra ~$80/mo. The sub revenue dominates until traffic compounds; then affiliate starts carrying real weight.

## 8. Stage A Build Order

Concrete 12-week plan. Each block has a done bar.

### Weeks 1–2: Foundation + polish benchmark
- Repo + stack scaffold (FastAPI + Next.js + Postgres + pgvector + Redis, one Docker Compose).
- Sign in with Steam.
- **Gamer DNA card component with fake data** — built in Next.js + Framer Motion, not allowed to move on until it's screenshot-worthy.

**Done when:** logging in shows the DNA card (with placeholder data) and a friend says "cool, can I have one?"

### Weeks 3–4: Ingestion + catalog seed
- Steam ingestion adapter with Redis caching.
- Catalog seeding job: top ~20k games by review count, with tags, achievement schemas, cover art.
- HowLongToBeat + review score enrichment.

**Done when:** one command pulls the full local catalog, another pulls your Steam profile in <30s (cached after).

### Weeks 5–6: Profile computation
- `PlayerProfile` module as pure Python functions.
- All traits implemented as small tested functions with fixture data.
- Game embeddings precomputed for all catalog games.
- User taste embedding computed on request.

**Done when:** running your own Steam ID through the system produces a profile that matches your self-image. **First real validation moment.** If traits feel wrong, fix signals here before moving on.

### Weeks 7–8: Recommender engine
- Candidate retrieval via pgvector kNN.
- Three mode scorers as pure functions.
- MMR diversification pass.
- Explanation trace objects.
- `POST /recommend` API.

**Done when:** all three modes return different games on your profile, and Playstyle mode surfaces at least 2 genuinely surprising picks you'd consider playing.

### Weeks 9–10: Recommendation UI + structured Why?
- Recommendation card component (spent real time on).
- Recommendation feed page with mode switcher and filter chips.
- Profile page with trait visualizations and the DNA card at the top.
- "Why not this game?" lookup.

**Done when:** you use Hyperion daily instead of opening the Steam store.

### Weeks 11–12: Polish + self-validation + ship gate
- Polish pass on all screens (animations, loading/empty/error states).
- DNA card PNG export, OpenGraph-perfect share route.
- **Two-week self-validation period.** Track: did you act on recommendations you wouldn't have otherwise found?

**Ship gate for A → B:** ≥3 acted-on recommendations you wouldn't have otherwise found. If yes, start stage B. If no, stop and rework the profile signals — or park the project. Both are honest outcomes.

### Explicitly NOT in stage A
- No Pro tier, no Stripe, no payments
- No LLM narration (stage B Pro hook)
- No Sale Radar, drift tracking, curated lists
- No multi-platform support
- No friend graph, no social features
- No public signups (just you + 2–3 friend testers)

Ruthless by design. Every cut item is a stage B feature that depends on the engine first proving it works.

## 9. Testing Strategy

Solo-dev pragmatic, not exhaustive. The goal is catching real regressions and avoiding known traps.

- **Ingestion:** One integration test against live Steam API (gated to local/secret runs) + unit tests against saved JSON fixtures. Steam API changes break the integration test loudly; day-to-day dev uses fixtures.
- **Profile:** Pure functions → unit tests. Build 4–5 fixture profiles ("marathon completionist", "short-burst grazer", "competitive FPS player", "new user with 8 games") and assert trait values fall in expected ranges. These fixtures also document what the product thinks those archetypes look like.
- **Recommender:** Two layers.
  1. *Unit:* Each scoring function tested with synthetic profiles + a tiny 50-game catalog. Assert known-good picks rank above known-bad picks.
  2. *Regression set:* A hand-curated "truth file" — 20–30 (profile, good-rec, bad-rec) triples built during self-validation. Every code change runs them. Far more useful than abstract ML metrics at solo scale.
- **Frontend:** Skip unit tests for most UI. 3–4 Playwright end-to-end tests (login, view recs, view DNA card, switch modes). Catches 80% of real regressions.
- **Performance:** None in stage A. You're the only user. Fast-for-you is fast enough.

## 10. Risks

> **Security posture note.** Security-class risks (auth forgery, data exposure, secrets leakage, supply chain, XSS/CSRF, session management) live in [`docs/SECURITY.md`](../SECURITY.md) as the living source of truth. This section lists *product* and *execution* risks only. When a product risk has a security dimension, SECURITY.md is authoritative — if a posture claim here disagrees with SECURITY.md, SECURITY.md wins and this section is updated.

1. **Steam API rate limits bite harder than expected.** 100k/day in theory, much less in practice. *Mitigation:* aggressive Redis caching, exponential backoff, daily refresh (not per-request), batch achievement fetches for top-played games only.

2. **Embeddings capture genre, not playstyle.** `sentence-transformers` on tags + descriptions may cluster by genre, missing cross-genre "long narrative RPG" similarities. *Mitigation:* during week 5–6 self-validation, inspect nearest-neighbours for games you know well. If too genre-bound, add review text to embedding input (reviews mention playstyle more than tags do). Fine-tuning is a last resort.

3. **Playstyle mode produces picks users don't trust.** 80/20 is aggressive; weird picks could look random. *Mitigation:* the structured "Why?" on every card. Convincing explanations make weird picks interesting; unconvincing ones rightly lose trust. Trust is earned through explanation, not accuracy alone.

4. **HowLongToBeat has no official API.** Scraping is fragile. *Mitigation:* `howlongtobeatpy` community library, cache everything, accept ~10% games will have missing length data. Not a blocker.

5. **Solo motivation loss during stage A.** Solo projects die here more than anywhere. *Mitigation:* the DNA card in week 2 creates something worth sharing with friends early; the week-6 self-validation creates the first "holy shit it works" moment. Both are deliberate motivation anchors.

6. **Stage B launch gets crickets.** Most do. *Mitigation:* don't treat launch day as the whole marketing plan. The DNA card share mechanic is the long-term growth engine; plan for 6 months of slow growth, not a viral moment. Pro + affiliate economics work at modest scale regardless.

## 11. Open Questions (to revisit in stage B planning)

- Exact Pro pricing: $4 vs. $5 vs. $6. Will be informed by stage A validation and early Pro waitlist sign-ups.
- LLM provider for Taste Narrative: Claude vs. GPT vs. both, TBD based on quality/cost during stage B prototyping.
- Friend graph feature — interesting but not in scope until stage B is stable.
- Aggregate insight product packaging for stage C — deferred until the consumer app has meaningful data volume.

---

**Next step:** once this spec is approved, invoke the `writing-plans` skill to produce the implementation plan for stage A weeks 1–2 (foundation + Gamer DNA card benchmark).
