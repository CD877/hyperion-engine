# Recommendation Engine — Design Spec

**Date:** 2026-04-20
**Author:** Dennie Charles (with Claude, brainstorming session)
**Status:** Approved — ready for implementation plan

## 1. Scope

Implement the Hyperion recommendation engine for Stage A. Two modes (Similar, Playstyle), shared candidate retrieval, MMR diversification, simple human-readable explanations, and a `POST /recommend` API route.

Mood mode is explicitly deferred to a future sprint once Similar and Playstyle are validated against real profile data.

## 2. Module Structure

New `recommender/` package inside `hyperion/`:

```
hyperion/recommender/
├── __init__.py
├── retrieval.py     # shared candidate retrieval (pgvector kNN + filters)
├── scorers.py       # SimilarScorer + PlaystyleScorer
├── diversify.py     # MMR re-rank pass
└── engine.py        # orchestrator: retrieval → score → normalize → MMR → explain
```

New route added to `hyperion/routes/recommend.py`, registered on the FastAPI app.

## 3. Data Flow

Every `POST /recommend` request executes four stages in sequence:

### Stage 1 — Candidate Retrieval (`retrieval.py`)

1. Load `PlayerProfile` for the requesting user from DB. If missing or `taste_embedding` is empty, raise 404.
2. Run pgvector kNN against `catalog_games.embedding` using the profile's `taste_embedding` as the query vector, retrieve top 200 nearest neighbors.
3. Filter out:
   - Games already owned by the user (`owned_games` table)
   - Games the user has >2hrs playtime in but hasn't touched in 90+ days (abandoned filter — trust-killer if surfaced)
   - Games with fewer than 50 reviews (`positive + negative < 50`)
4. Return the filtered candidate list (may be fewer than 200; that's fine).

**Playtime-weighted centroid:** The `taste_embedding` used for kNN must be computed as a weighted average of the user's top-10 most-played games' embeddings (by `playtime_forever`), not all owned games. Confirm `profile/embedding.py` implements this weighting; if it uses all games equally, fix it as part of this sprint before wiring retrieval.

### Stage 2 — Scoring (`scorers.py`)

Each scorer implements a common interface:

```python
def score(candidates: list[CatalogGame], profile: PlayerProfile) -> list[ScoredGame]
```

where `ScoredGame = (game, raw_score: float, reasons: list[str])`.

**SimilarScorer**

Scores each candidate by the maximum cosine similarity to any of the user's top-3 most-played games' embeddings (not the profile centroid — averaging blurs strong preferences).

```
raw_score = max(cosine(candidate.embedding, top_game.embedding)
               for top_game in user.top_3_by_playtime)
```

Note: recency decay (penalizing older games) is deferred — `CatalogGame` has no `release_year` column. Add a `release_year` column to the model and re-introduce decay when catalog enrichment is extended.

Reasons (pick the strongest 2):
- `"Similar to {N}hrs in {top_game.name}"`
- `"Matches your taste in {top_tag}"` (most overlapping tag between candidate and user's genre fingerprint)

**PlaystyleScorer**

```
raw_score = cosine(candidate.embedding, profile.taste_embedding) * 0.2
          + trait_match(candidate, profile) * 0.8
```

`trait_match` is a weighted sum (weights sum to 1.0):

| Trait component | Weight | Signal |
|---|---|---|
| Session length fit | 0.35 | `avg_playtime_forever` vs. `profile.session_profile` |
| Achievement depth fit | 0.30 | achievement count / owners vs. `profile.completionist` |
| Difficulty fit | 0.20 | achievement global unlock % vs. `profile.difficulty_seeker` |
| Stickiness fit | 0.15 | HLTB main hours presence vs. `profile.stickiness` |

Reasons (pick the strongest 2):
- `"Matches your {session_profile} session style"`
- `"Achievement depth matches your completionist score"`
- `"Difficulty curve fits how you play"`

### Stage 3 — Normalize + MMR (`diversify.py`)

**Normalize:** Scale all `raw_score` values to [0, 1] using min-max normalization across the candidate list before MMR. This ensures Similar and Playstyle scores are on the same scale and MMR behaves consistently across modes.

**MMR re-rank:** Apply maximum marginal relevance to the top-20 normalized scores with λ=0.7 (relevance-weighted, light diversity push). MMR selects iteratively: pick the next candidate that maximizes `λ * relevance - (1 - λ) * max_similarity_to_already_picked`. Similarity between candidates uses their `embedding` vectors.

Return the top-N after MMR (N = request `limit`, default 10, max 20).

### Stage 4 — Response Assembly (`engine.py`)

Build the response list. Each item:

```json
{
  "app_id": 1234,
  "name": "Hollow Knight",
  "cover_url": "https://...",
  "score": 0.87,
  "reasons": [
    "Matches your marathon session style",
    "Similar to 500hrs in Dark Souls III"
  ],
  "hltb_main_hours": 25.0,
  "tags": ["Metroidvania", "Difficult", "Atmospheric"]
}
```

`score` is the normalized pre-MMR score. Kept in Stage A for debugging; can be hidden in Stage B UI.

## 4. API Route

**`POST /recommend`**

Request body (JSON):
```json
{
  "mode": "similar",   // "similar" | "playstyle"
  "limit": 10          // 1–20, default 10
}
```

Auth: session cookie (existing auth middleware — same pattern as other routes).

Response: `200 OK` with `application/json` list of recommendation objects.

Error responses:
- `404` — profile not found or taste embedding empty ("profile not computed yet")
- `422` — invalid `mode` or `limit` out of range (FastAPI validation)
- `500` — pgvector query failure or unexpected scorer error, logged via structlog with `steam_id` and `mode`

If fewer than 10 candidates survive all filters, return what's available — no error, no padding.

## 5. Testing

- **Unit — SimilarScorer:** synthetic 50-game catalog + 2 fixture profiles. Assert known-similar games rank above known-dissimilar. Assert recency decay pushes old games down.
- **Unit — PlaystyleScorer:** same catalog. Assert a "marathon completionist" profile surfaces long, achievement-heavy games over short casual ones.
- **Unit — MMR:** candidate set with 5 near-duplicate embeddings. Assert the top-5 MMR result is more diverse than the top-5 by score alone.
- **Unit — normalize:** assert output range is [0, 1] and relative order is preserved.
- **Integration — `POST /recommend`:** seeded DB, valid session. Assert 200, list of 10 items, each with non-empty `reasons`.

## 6. Explicitly Out of Scope

- Mood mode (deferred)
- LLM-narrated "Why?" (Stage B Pro feature)
- MMR lambda tuning / A-B testing infrastructure
- Multi-provider support
- Any frontend recommendation UI (separate sprint)

## 7. Done Criteria

Per the design spec W7-8 gate:

> All three modes return different games on your profile, and Playstyle mode surfaces at least 2 genuinely surprising picks you'd consider playing.

Adjusted for this sprint (two modes):

- Similar and Playstyle return meaningfully different result sets on your real profile
- Playstyle surfaces at least 1 pick you wouldn't have found via Similar
- All unit tests pass
- Integration test passes against local Docker stack
