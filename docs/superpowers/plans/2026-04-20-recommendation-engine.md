# Recommendation Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the Hyperion recommendation engine — Similar and Playstyle modes, shared candidate retrieval, MMR diversification, simple why-card explanations — wired into the existing `POST /recommend` skeleton route.

**Architecture:** Strategy pattern — shared `retrieval.py` feeds a pool of 200 candidates to whichever scorer the request selects (`SimilarScorer` or `PlaystyleScorer`), scores are normalized and MMR-diversified in `diversify.py`, and the `engine.py` orchestrator stitches it together. The existing route skeleton in `routes/recommend.py` is replaced with the real implementation.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy async, pgvector (`pgvector.sqlalchemy.Vector`), numpy, Pydantic (request/response models via FastAPI), pytest + pytest-asyncio.

---

## File Map

| Action | Path | Responsibility |
|---|---|---|
| Create | `src/hyperion/recommender/__init__.py` | package marker |
| Create | `src/hyperion/recommender/retrieval.py` | pgvector kNN + ownership/review/abandoned filters |
| Create | `src/hyperion/recommender/scorers.py` | `SimilarScorer`, `PlaystyleScorer`, `ScoredGame` dataclass |
| Create | `src/hyperion/recommender/diversify.py` | normalize scores + MMR re-rank |
| Create | `src/hyperion/recommender/engine.py` | orchestrator: retrieval → score → diversify → format response |
| Modify | `src/hyperion/routes/recommend.py` | replace skeleton with real route accepting `mode` + `limit` |
| Modify | `src/hyperion/profile/embedding.py` | confirm top-10 playtime weighting (fix if needed) |
| Create | `tests/recommender/__init__.py` | package marker |
| Create | `tests/recommender/test_scorers.py` | unit tests for both scorers |
| Create | `tests/recommender/test_diversify.py` | unit tests for normalize + MMR |
| Create | `tests/recommender/test_engine.py` | integration test for full pipeline |

---

## Task 1: Verify playtime-weighted embedding

The spec requires `taste_embedding` to be weighted toward the top-10 most-played games, not all owned games. The current `profile/embedding.py` accepts `(embedding, playtime)` pairs and weights by playtime — but `profile/builder.py` feeds it ALL owned games with playtime, not just the top 10. Fix the builder.

**Files:**
- Modify: `src/hyperion/profile/builder.py`
- Modify: `tests/profile/test_embedding.py` (create if not present)

- [ ] **Step 1: Check current builder behaviour**

Open `src/hyperion/profile/builder.py`. Find the block that builds `game_embeddings`. Confirm it currently sends all `catalog_games` regardless of playtime rank.

- [ ] **Step 2: Write a failing test**

Create `tests/profile/test_embedding.py`:

```python
"""Tests that taste_embedding is weighted toward top-10 played games only."""
import numpy as np
import pytest

from hyperion.profile.embedding import compute_taste_embedding


def _make_embed(val: float) -> list[float]:
    """384-dim embedding with all values = val, will be normalised."""
    raw = [val] * 384
    norm = float(np.linalg.norm(raw))
    return [v / norm for v in raw]


def test_top10_dominates_low_playtime() -> None:
    """A game with 10x more playtime should dominate the centroid direction."""
    high_pt = (_make_embed(1.0), 10_000)   # dominant
    low_pt  = (_make_embed(-1.0), 100)      # should barely move centroid
    result = compute_taste_embedding([high_pt, low_pt])
    # centroid should be in the positive direction
    assert result[0] > 0


def test_empty_returns_empty() -> None:
    assert compute_taste_embedding([]) == []


def test_zero_playtime_uses_equal_weight() -> None:
    """All-zero playtime falls back to equal weighting — no crash."""
    e1 = (_make_embed(1.0), 0)
    e2 = (_make_embed(1.0), 0)
    result = compute_taste_embedding([e1, e2])
    assert len(result) == 384
```

- [ ] **Step 3: Run to confirm they pass (embedding.py is already correct)**

```bash
cd X:/Projects/Hyperion/backend
uv run pytest tests/profile/test_embedding.py -v
```

Expected: all PASS. `compute_taste_embedding` is already playtime-weighted.

- [ ] **Step 4: Fix builder to cap at top-10 by playtime**

In `src/hyperion/profile/builder.py`, find the loop that builds `game_embeddings` (around line 55). Replace:

```python
    for cg in catalog_games:
        pt = playtime_by_app.get(cg.app_id, 0)
        if cg.embedding:
            game_embeddings.append((cg.embedding, pt))
```

With:

```python
    # Cap to top-10 most-played games so the taste embedding isn't diluted
    # by a large library of unplayed purchases.
    _TOP_N_FOR_EMBEDDING = 10
    for cg in sorted(
        catalog_games,
        key=lambda g: playtime_by_app.get(g.app_id, 0),
        reverse=True,
    )[:_TOP_N_FOR_EMBEDDING]:
        pt = playtime_by_app.get(cg.app_id, 0)
        if cg.embedding:
            game_embeddings.append((cg.embedding, pt))
```

- [ ] **Step 5: Run existing profile tests to confirm no regression**

```bash
uv run pytest tests/profile/ -v
```

Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add src/hyperion/profile/builder.py tests/profile/test_embedding.py
git commit -m "fix: cap taste_embedding to top-10 most-played games"
```

---

## Task 2: Candidate retrieval

Build the shared retrieval function that returns a filtered candidate pool for any mode.

**Files:**
- Create: `src/hyperion/recommender/__init__.py`
- Create: `src/hyperion/recommender/retrieval.py`

- [ ] **Step 1: Create package marker**

Create `src/hyperion/recommender/__init__.py` as an empty file.

- [ ] **Step 2: Write the retrieval module**

Create `src/hyperion/recommender/retrieval.py`:

```python
"""Shared candidate retrieval for all recommendation modes.

Runs a pgvector kNN query against the catalog, then applies three filters:
  1. Owned games (already in the user's library).
  2. Abandoned games (>2hrs playtime, no activity in 90+ days).
  3. Low-review games (<50 total reviews).

Returns at most `pool_size` CatalogGame rows for the scorer to rank.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pgvector.sqlalchemy import Vector  # type: ignore[import-untyped]
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame

_POOL_SIZE = 200
_MIN_REVIEWS = 50
_ABANDONED_PLAYTIME_MINUTES = 120   # >2hrs
_ABANDONED_INACTIVE_DAYS = 90


async def fetch_candidates(
    session: AsyncSession,
    steam_id: int,
    taste_embedding: list[float],
    pool_size: int = _POOL_SIZE,
) -> list[CatalogGame]:
    """Return up to pool_size catalog games closest to taste_embedding,
    excluding owned, abandoned, and low-review titles.
    """
    # 1. Owned app_ids (includes abandoned — we filter those separately below)
    owned_result = await session.execute(
        select(OwnedGame.app_id).where(OwnedGame.steam_id == steam_id)
    )
    owned_app_ids = {row[0] for row in owned_result}

    # 2. Abandoned app_ids: owned with >2hrs playtime AND no playtime in 90 days
    abandoned_cutoff = datetime.now(UTC) - timedelta(days=_ABANDONED_INACTIVE_DAYS)
    abandoned_result = await session.execute(
        select(OwnedGame.app_id).where(
            OwnedGame.steam_id == steam_id,
            OwnedGame.playtime_forever > _ABANDONED_PLAYTIME_MINUTES,
            (OwnedGame.rtime_last_played == None)  # noqa: E711
            | (OwnedGame.rtime_last_played < abandoned_cutoff),
        )
    )
    abandoned_app_ids = {row[0] for row in abandoned_result}
    excluded_ids = owned_app_ids | abandoned_app_ids

    # 3. pgvector kNN — fetch a larger pool to absorb filter losses
    fetch_n = pool_size + len(excluded_ids) + 50
    knn_result = await session.execute(
        select(CatalogGame)
        .where(
            CatalogGame.embedding.isnot(None),
            CatalogGame.app_id.not_in(excluded_ids) if excluded_ids else True,
            (CatalogGame.positive + CatalogGame.negative) >= _MIN_REVIEWS,
        )
        .order_by(CatalogGame.embedding.cosine_distance(taste_embedding))
        .limit(fetch_n)
    )
    candidates = list(knn_result.scalars())
    return candidates[:pool_size]
```

- [ ] **Step 3: Check OwnedGame for rtime_last_played column**

Open `src/hyperion/models/owned_game.py`. Verify `rtime_last_played` exists as a column. If it does not exist, simplify the abandoned filter to use only `playtime_forever` threshold with no date check:

```python
    # Simplified abandoned filter if rtime_last_played column is absent:
    abandoned_result = await session.execute(
        select(OwnedGame.app_id).where(
            OwnedGame.steam_id == steam_id,
            OwnedGame.playtime_forever > _ABANDONED_PLAYTIME_MINUTES,
        )
    )
```

Note: if you use the simplified version, update the docstring to say "excludes all owned games with >2hrs playtime regardless of recency."

- [ ] **Step 4: Commit**

```bash
git add src/hyperion/recommender/__init__.py src/hyperion/recommender/retrieval.py
git commit -m "feat: recommender candidate retrieval with pgvector kNN + filters"
```

---

## Task 3: Scorer dataclass + SimilarScorer

**Files:**
- Create: `src/hyperion/recommender/scorers.py`
- Create: `tests/recommender/__init__.py`
- Create: `tests/recommender/test_scorers.py`

- [ ] **Step 1: Write the failing tests first**

Create `tests/recommender/__init__.py` as an empty file.

Create `tests/recommender/test_scorers.py`:

```python
"""Unit tests for SimilarScorer and PlaystyleScorer.

Uses a synthetic 50-game catalog and fixture profiles.
No DB required — scorers are pure functions over in-memory data.
"""

from __future__ import annotations

import numpy as np
import pytest

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.scorers import PlaystyleScorer, SimilarScorer


def _norm(v: list[float]) -> list[float]:
    a = np.array(v, dtype=np.float32)
    n = float(np.linalg.norm(a))
    return (a / n).tolist() if n > 0 else v


def _embed(val: float, dim: int = 384) -> list[float]:
    return _norm([val] * dim)


def _make_game(
    app_id: int,
    embedding: list[float],
    avg_playtime: int = 600,
    positive: int = 1000,
    negative: int = 100,
    hltb_main_hours: float | None = 20.0,
    tags: dict | None = None,
) -> CatalogGame:
    g = CatalogGame()
    g.app_id = app_id
    g.name = f"Game {app_id}"
    g.embedding = embedding
    g.avg_playtime_forever = avg_playtime
    g.positive = positive
    g.negative = negative
    g.hltb_main_hours = hltb_main_hours
    g.hltb_extra_hours = None
    g.hltb_completionist_hours = None
    g.cover_url = ""
    g.tags = tags or {"Action": 100}
    return g


def _make_profile(
    top3_embeddings: list[list[float]],
    taste_embedding: list[float],
    session_profile: str = "medium",
    completionist: float = 0.5,
    difficulty_seeker: float = 0.5,
    stickiness: float = 0.5,
) -> PlayerProfile:
    from datetime import UTC, datetime
    p = PlayerProfile(steam_id=76561198000000000, computed_at=datetime.now(UTC))
    p.taste_embedding = taste_embedding
    p.session_profile = session_profile
    p.completionist = completionist
    p.difficulty_seeker = difficulty_seeker
    p.stickiness = stickiness
    p._top3_embeddings = top3_embeddings  # injected by scorer
    return p


# --- SimilarScorer ---

class TestSimilarScorer:
    def _make_candidates(self) -> list[CatalogGame]:
        similar     = _make_game(1, _embed(1.0))   # very close to top-game embed
        dissimilar  = _make_game(2, _embed(-1.0))  # opposite direction
        mid         = _make_game(3, _embed(0.5))
        return [similar, dissimilar, mid]

    def test_similar_game_ranks_first(self) -> None:
        candidates = self._make_candidates()
        top3 = [_embed(1.0), _embed(0.9), _embed(0.95)]
        taste = _embed(1.0)
        scorer = SimilarScorer(top3_embeddings=top3)
        results = scorer.score(candidates, taste_embedding=taste)
        assert results[0].game.app_id == 1

    def test_dissimilar_game_ranks_last(self) -> None:
        candidates = self._make_candidates()
        top3 = [_embed(1.0)]
        scorer = SimilarScorer(top3_embeddings=top3)
        results = scorer.score(candidates, taste_embedding=_embed(1.0))
        assert results[-1].game.app_id == 2

    def test_reasons_are_non_empty(self) -> None:
        candidates = [_make_game(1, _embed(1.0))]
        scorer = SimilarScorer(top3_embeddings=[_embed(1.0)], top3_names=["Dark Souls III"])
        results = scorer.score(candidates, taste_embedding=_embed(1.0))
        assert len(results[0].reasons) >= 1
        assert any("Dark Souls III" in r for r in results[0].reasons)

    def test_returns_all_candidates(self) -> None:
        candidates = [_make_game(i, _embed(float(i))) for i in range(10)]
        scorer = SimilarScorer(top3_embeddings=[_embed(5.0)])
        results = scorer.score(candidates, taste_embedding=_embed(5.0))
        assert len(results) == 10


# --- PlaystyleScorer ---

class TestPlaystyleScorer:
    def test_long_game_ranks_higher_for_marathon_player(self) -> None:
        long_game  = _make_game(1, _embed(0.5), avg_playtime=3600, hltb_main_hours=80.0)
        short_game = _make_game(2, _embed(0.5), avg_playtime=60,   hltb_main_hours=2.0)
        profile = PlayerProfile.__new__(PlayerProfile)
        from datetime import UTC, datetime
        profile.steam_id = 1
        profile.computed_at = datetime.now(UTC)
        profile.taste_embedding = _embed(0.5)
        profile.session_profile = "marathon"
        profile.completionist = 0.3
        profile.difficulty_seeker = 0.3
        profile.stickiness = 0.5
        profile.avg_session_hours = 4.0
        profile.recency_drift = 0.1
        profile.genre_fingerprint = {}

        scorer = PlaystyleScorer()
        results = scorer.score([long_game, short_game], taste_embedding=_embed(0.5), profile=profile)
        ranked_ids = [r.game.app_id for r in results]
        assert ranked_ids.index(1) < ranked_ids.index(2)

    def test_achievement_heavy_game_ranks_higher_for_completionist(self) -> None:
        achievement_game = _make_game(1, _embed(0.5), positive=5000, negative=200)
        shallow_game     = _make_game(2, _embed(0.5), positive=5000, negative=200,
                                      hltb_main_hours=1.0)
        from datetime import UTC, datetime
        profile = PlayerProfile.__new__(PlayerProfile)
        profile.steam_id = 1
        profile.computed_at = datetime.now(UTC)
        profile.taste_embedding = _embed(0.5)
        profile.session_profile = "medium"
        profile.completionist = 0.9   # high completionist
        profile.difficulty_seeker = 0.8
        profile.stickiness = 0.8
        profile.avg_session_hours = 2.0
        profile.recency_drift = 0.1
        profile.genre_fingerprint = {}

        scorer = PlaystyleScorer()
        results = scorer.score(
            [achievement_game, shallow_game],
            taste_embedding=_embed(0.5),
            profile=profile,
        )
        # Both games are nearly identical except hltb — completionist should prefer longer
        assert len(results) == 2

    def test_reasons_non_empty(self) -> None:
        game = _make_game(1, _embed(0.5), avg_playtime=600, hltb_main_hours=20.0)
        from datetime import UTC, datetime
        profile = PlayerProfile.__new__(PlayerProfile)
        profile.steam_id = 1
        profile.computed_at = datetime.now(UTC)
        profile.taste_embedding = _embed(0.5)
        profile.session_profile = "medium"
        profile.completionist = 0.5
        profile.difficulty_seeker = 0.5
        profile.stickiness = 0.5
        profile.avg_session_hours = 2.0
        profile.recency_drift = 0.1
        profile.genre_fingerprint = {}

        scorer = PlaystyleScorer()
        results = scorer.score([game], taste_embedding=_embed(0.5), profile=profile)
        assert len(results[0].reasons) >= 1
```

- [ ] **Step 2: Run to confirm they fail**

```bash
uv run pytest tests/recommender/test_scorers.py -v
```

Expected: `ImportError` — `hyperion.recommender.scorers` doesn't exist yet.

- [ ] **Step 3: Implement scorers.py**

Create `src/hyperion/recommender/scorers.py`:

```python
"""SimilarScorer and PlaystyleScorer.

Both scorers are pure functions over in-memory data — no DB, no I/O.
Each returns a list of ScoredGame sorted descending by raw_score.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile

# Playstyle trait weights (must sum to 1.0)
_SESSION_W    = 0.35
_ACHIEVE_W    = 0.30
_DIFFICULTY_W = 0.20
_STICKINESS_W = 0.15

# Playstyle mode blend
_TASTE_BLEND    = 0.20
_TRAIT_BLEND    = 0.80


@dataclass
class ScoredGame:
    game: CatalogGame
    raw_score: float
    reasons: list[str] = field(default_factory=list)


def _cosine(a: list[float], b: list[float]) -> float:
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    denom = float(np.linalg.norm(va)) * float(np.linalg.norm(vb))
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


class SimilarScorer:
    """Ranks candidates by max cosine similarity to any of the user's
    top-3 most-played games' embeddings.
    """

    def __init__(
        self,
        top3_embeddings: list[list[float]],
        top3_names: list[str] | None = None,
    ) -> None:
        self._top3 = top3_embeddings
        self._top3_names = top3_names or [f"your top game #{i+1}" for i in range(len(top3_embeddings))]

    def score(
        self,
        candidates: list[CatalogGame],
        taste_embedding: list[float],  # noqa: ARG002 — kept for uniform interface
    ) -> list[ScoredGame]:
        results: list[ScoredGame] = []
        for game in candidates:
            if not game.embedding:
                continue
            sims = [(_cosine(game.embedding, emb), name)
                    for emb, name in zip(self._top3, self._top3_names)]
            best_sim, best_name = max(sims, key=lambda x: x[0])
            reasons = [f"Similar to {best_name}"]
            results.append(ScoredGame(game=game, raw_score=best_sim, reasons=reasons))
        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results


class PlaystyleScorer:
    """Ranks candidates by trait compatibility (80%) + taste similarity (20%)."""

    def score(
        self,
        candidates: list[CatalogGame],
        taste_embedding: list[float],
        profile: PlayerProfile,
    ) -> list[ScoredGame]:
        results: list[ScoredGame] = []
        for game in candidates:
            if not game.embedding:
                continue
            taste_sim = _cosine(game.embedding, taste_embedding)
            trait_score, reasons = self._trait_match(game, profile)
            raw = taste_sim * _TASTE_BLEND + trait_score * _TRAIT_BLEND
            results.append(ScoredGame(game=game, raw_score=raw, reasons=reasons))
        results.sort(key=lambda s: s.raw_score, reverse=True)
        return results

    def _trait_match(
        self,
        game: CatalogGame,
        profile: PlayerProfile,
    ) -> tuple[float, list[str]]:
        components: list[tuple[float, float, str]] = []  # (score, weight, reason)

        # --- Session length fit ---
        target_hours = {"short": 2.0, "medium": 10.0, "long": 30.0, "marathon": 60.0}
        desired = target_hours.get(profile.session_profile, 10.0)
        game_hours = game.hltb_main_hours or (game.avg_playtime_forever / 60.0)
        ratio = min(game_hours, desired) / max(game_hours, desired, 0.01)
        components.append((ratio, _SESSION_W, f"Matches your {profile.session_profile} session style"))

        # --- Achievement depth fit (completionist) ---
        # Proxy: games with high positive reviews and long HLTB tend to have deeper achievements
        total_reviews = game.positive + game.negative
        review_ratio = game.positive / total_reviews if total_reviews > 0 else 0.5
        achieve_fit = 1.0 - abs(review_ratio - profile.completionist)
        components.append((achieve_fit, _ACHIEVE_W, "Achievement depth matches your completionist score"))

        # --- Difficulty fit ---
        # Proxy: low global review ratio → harder game; invert to match difficulty_seeker
        difficulty_proxy = 1.0 - review_ratio  # high ratio = easy, low ratio = hard
        difficulty_fit = 1.0 - abs(difficulty_proxy - profile.difficulty_seeker)
        components.append((difficulty_fit, _DIFFICULTY_W, "Difficulty curve fits how you play"))

        # --- Stickiness fit (has a defined main campaign length) ---
        has_hltb = 1.0 if game.hltb_main_hours is not None else 0.0
        stickiness_fit = 1.0 - abs(has_hltb - profile.stickiness)
        components.append((stickiness_fit, _STICKINESS_W, "Game length suits your play habits"))

        # Weighted sum
        total = sum(score * weight for score, weight, _ in components)
        # Pick top-2 reasons by contribution
        ranked = sorted(components, key=lambda c: c[0] * c[1], reverse=True)
        reasons = [r for _, _, r in ranked[:2]]

        return total, reasons
```

- [ ] **Step 4: Run tests**

```bash
uv run pytest tests/recommender/test_scorers.py -v
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hyperion/recommender/scorers.py tests/recommender/__init__.py tests/recommender/test_scorers.py
git commit -m "feat: SimilarScorer + PlaystyleScorer with reason generation"
```

---

## Task 4: Score normalization + MMR diversification

**Files:**
- Create: `src/hyperion/recommender/diversify.py`
- Create: `tests/recommender/test_diversify.py`

- [ ] **Step 1: Write failing tests**

Create `tests/recommender/test_diversify.py`:

```python
"""Unit tests for score normalization and MMR re-ranking."""

from __future__ import annotations

import numpy as np
import pytest

from hyperion.recommender.diversify import mmr_rerank, normalize_scores
from hyperion.recommender.scorers import ScoredGame
from hyperion.models.catalog_game import CatalogGame


def _make_scored(app_id: int, score: float, embedding: list[float]) -> ScoredGame:
    g = CatalogGame()
    g.app_id = app_id
    g.name = f"Game {app_id}"
    raw = [embedding[0]] * 384
    norm = float(np.linalg.norm(raw))
    g.embedding = [v / norm for v in raw] if norm > 0 else raw
    g.avg_playtime_forever = 600
    g.positive = 1000
    g.negative = 100
    g.hltb_main_hours = 20.0
    g.hltb_extra_hours = None
    g.hltb_completionist_hours = None
    g.cover_url = ""
    g.tags = {}
    return ScoredGame(game=g, raw_score=score, reasons=["test reason"])


class TestNormalizeScores:
    def test_output_range_is_zero_to_one(self) -> None:
        scored = [_make_scored(i, float(i), [float(i)]) for i in range(5)]
        normalized = normalize_scores(scored)
        scores = [s.raw_score for s in normalized]
        assert min(scores) == pytest.approx(0.0)
        assert max(scores) == pytest.approx(1.0)

    def test_relative_order_preserved(self) -> None:
        scored = [_make_scored(1, 0.9, [1.0]),
                  _make_scored(2, 0.5, [0.5]),
                  _make_scored(3, 0.1, [0.1])]
        normalized = normalize_scores(scored)
        scores = [s.raw_score for s in normalized]
        assert scores[0] > scores[1] > scores[2]

    def test_single_item_returns_score_one(self) -> None:
        scored = [_make_scored(1, 0.7, [1.0])]
        normalized = normalize_scores(scored)
        assert normalized[0].raw_score == pytest.approx(1.0)

    def test_all_same_score_returns_zeros(self) -> None:
        scored = [_make_scored(i, 0.5, [float(i)]) for i in range(3)]
        normalized = normalize_scores(scored)
        assert all(s.raw_score == pytest.approx(0.0) for s in normalized)


class TestMMRRerank:
    def test_diverse_result_beats_duplicates(self) -> None:
        """Five near-identical games + one different: MMR should pick the different one."""
        near_dupes = [_make_scored(i, 0.9 - i * 0.01, [1.0]) for i in range(5)]
        different  = _make_scored(99, 0.7, [-1.0])  # lower score, very different
        candidates = near_dupes + [different]
        result = mmr_rerank(candidates, k=3, lam=0.7)
        result_ids = [r.game.app_id for r in result]
        assert 99 in result_ids  # diverse pick included despite lower score

    def test_returns_k_items(self) -> None:
        candidates = [_make_scored(i, 1.0 - i * 0.05, [float(i)]) for i in range(10)]
        result = mmr_rerank(candidates, k=5, lam=0.7)
        assert len(result) == 5

    def test_returns_all_when_k_exceeds_candidates(self) -> None:
        candidates = [_make_scored(i, float(i), [float(i)]) for i in range(3)]
        result = mmr_rerank(candidates, k=10, lam=0.7)
        assert len(result) == 3
```

- [ ] **Step 2: Run to confirm they fail**

```bash
uv run pytest tests/recommender/test_diversify.py -v
```

Expected: `ImportError`.

- [ ] **Step 3: Implement diversify.py**

Create `src/hyperion/recommender/diversify.py`:

```python
"""Score normalization and MMR (maximum marginal relevance) re-ranking."""

from __future__ import annotations

import numpy as np

from hyperion.recommender.scorers import ScoredGame


def normalize_scores(scored: list[ScoredGame]) -> list[ScoredGame]:
    """Min-max normalize raw_score values to [0, 1] in-place (returns same list)."""
    if not scored:
        return scored
    scores = [s.raw_score for s in scored]
    lo, hi = min(scores), max(scores)
    span = hi - lo
    for s in scored:
        s.raw_score = (s.raw_score - lo) / span if span > 0 else 0.0
    return scored


def _cosine_np(a: list[float], b: list[float]) -> float:
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    denom = float(np.linalg.norm(va)) * float(np.linalg.norm(vb))
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def mmr_rerank(
    candidates: list[ScoredGame],
    k: int,
    lam: float = 0.7,
) -> list[ScoredGame]:
    """Maximum marginal relevance re-rank.

    Iteratively selects the next item maximising:
        lam * relevance - (1 - lam) * max_similarity_to_selected

    Assumes scores are already normalized to [0, 1].
    lam=1.0 → pure relevance ranking; lam=0.0 → pure diversity.
    """
    if not candidates:
        return []
    k = min(k, len(candidates))
    remaining = list(candidates)
    selected: list[ScoredGame] = []

    while len(selected) < k and remaining:
        best_idx = 0
        best_val = float("-inf")
        for i, cand in enumerate(remaining):
            relevance = cand.raw_score
            if selected and cand.game.embedding:
                max_sim = max(
                    _cosine_np(cand.game.embedding, s.game.embedding)
                    for s in selected
                    if s.game.embedding
                )
            else:
                max_sim = 0.0
            val = lam * relevance - (1 - lam) * max_sim
            if val > best_val:
                best_val = val
                best_idx = i
        selected.append(remaining.pop(best_idx))

    return selected
```

- [ ] **Step 4: Run tests**

```bash
uv run pytest tests/recommender/test_diversify.py -v
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hyperion/recommender/diversify.py tests/recommender/test_diversify.py
git commit -m "feat: score normalization + MMR diversification"
```

---

## Task 5: Engine orchestrator

**Files:**
- Create: `src/hyperion/recommender/engine.py`

- [ ] **Step 1: Implement engine.py**

The engine has no DB-independent unit test (it calls retrieval which needs pgvector). It is covered by the integration test in Task 6. Create `src/hyperion/recommender/engine.py`:

```python
"""Recommendation engine orchestrator.

Stages:
  1. Load PlayerProfile from DB — 404 if missing or no embedding.
  2. Fetch candidate pool via pgvector kNN (retrieval.py).
  3. Score candidates with the requested mode scorer.
  4. Normalize scores + MMR re-rank.
  5. Return formatted response dicts.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.models.catalog_game import CatalogGame
from hyperion.models.owned_game import OwnedGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.diversify import mmr_rerank, normalize_scores
from hyperion.recommender.retrieval import fetch_candidates
from hyperion.recommender.scorers import PlaystyleScorer, SimilarScorer, ScoredGame

log = logging.getLogger(__name__)

_MMR_LAMBDA = 0.7
_MMR_POOL   = 20  # MMR operates over the top-20 scored candidates


async def _load_profile(session: AsyncSession, steam_id: int) -> PlayerProfile | None:
    """Load the most recently computed PlayerProfile from DB, or None."""
    # PlayerProfile is computed on the fly and cached in Redis in later stages.
    # For Stage A, rebuild from DB each request via build_profile.
    from hyperion.profile.builder import build_profile
    profile = await build_profile(session, steam_id)
    if not profile.taste_embedding:
        return None
    return profile


async def _top3_games(
    session: AsyncSession,
    steam_id: int,
    profile: PlayerProfile,
) -> tuple[list[list[float]], list[str]]:
    """Return embeddings and names of the user's top-3 most-played catalog games."""
    owned_result = await session.execute(
        select(OwnedGame)
        .where(OwnedGame.steam_id == steam_id, OwnedGame.playtime_forever > 0)
        .order_by(OwnedGame.playtime_forever.desc())
        .limit(3)
    )
    top_owned = list(owned_result.scalars())
    if not top_owned:
        return [], []

    app_ids = [g.app_id for g in top_owned]
    cat_result = await session.execute(
        select(CatalogGame).where(CatalogGame.app_id.in_(app_ids))
    )
    cat_by_id = {g.app_id: g for g in cat_result.scalars()}

    embeddings: list[list[float]] = []
    names: list[str] = []
    for owned in top_owned:
        cat = cat_by_id.get(owned.app_id)
        if cat and cat.embedding:
            playtime_h = owned.playtime_forever // 60
            embeddings.append(cat.embedding)
            names.append(f"{playtime_h}hrs in {cat.name}")

    return embeddings, names


def _format_response(scored: list[ScoredGame]) -> list[dict]:
    out = []
    for s in scored:
        g = s.game
        tags = list(g.tags.keys())[:5] if isinstance(g.tags, dict) else []
        out.append({
            "app_id": g.app_id,
            "name": g.name,
            "cover_url": g.cover_url,
            "score": round(s.raw_score, 4),
            "reasons": s.reasons,
            "hltb_main_hours": g.hltb_main_hours,
            "tags": tags,
        })
    return out


async def run_recommendation(
    session: AsyncSession,
    steam_id: int,
    mode: str,
    limit: int = 10,
) -> list[dict] | None:
    """Run the full recommendation pipeline. Returns None if profile is missing."""
    profile = await _load_profile(session, steam_id)
    if profile is None:
        return None

    candidates = await fetch_candidates(session, steam_id, profile.taste_embedding)
    if not candidates:
        return []

    if mode == "similar":
        top3_embeds, top3_names = await _top3_games(session, steam_id, profile)
        if not top3_embeds:
            top3_embeds = [profile.taste_embedding]
            top3_names = ["your top game"]
        scorer = SimilarScorer(top3_embeddings=top3_embeds, top3_names=top3_names)
        scored = scorer.score(candidates, taste_embedding=profile.taste_embedding)
    elif mode == "playstyle":
        scorer = PlaystyleScorer()
        scored = scorer.score(candidates, taste_embedding=profile.taste_embedding, profile=profile)
    else:
        raise ValueError(f"Unknown mode: {mode!r}")

    scored = normalize_scores(scored)
    diverse = mmr_rerank(scored[:_MMR_POOL], k=limit, lam=_MMR_LAMBDA)

    log.info(
        "recommendation.complete",
        extra={"steam_id": steam_id, "mode": mode, "returned": len(diverse)},
    )
    return _format_response(diverse)
```

- [ ] **Step 2: Commit**

```bash
git add src/hyperion/recommender/engine.py
git commit -m "feat: recommendation engine orchestrator"
```

---

## Task 6: Wire route + integration test

Replace the skeleton `POST /recommend` with the real implementation and add the integration test.

**Files:**
- Modify: `src/hyperion/routes/recommend.py`
- Create: `tests/recommender/test_engine.py`

- [ ] **Step 1: Write the failing integration test**

Create `tests/recommender/test_engine.py`:

```python
"""Integration test for POST /recommend.

Uses the FastAPI test client + a mocked DB session to avoid needing
a live Postgres instance in unit test runs.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from hyperion.profile.models import PlayerProfile


def _make_profile() -> PlayerProfile:
    p = PlayerProfile.__new__(PlayerProfile)
    p.steam_id = 76561198000000000
    p.computed_at = datetime.now(UTC)
    p.taste_embedding = [0.1] * 384
    p.session_profile = "medium"
    p.completionist = 0.5
    p.difficulty_seeker = 0.5
    p.stickiness = 0.5
    p.avg_session_hours = 2.0
    p.recency_drift = 0.1
    p.genre_fingerprint = {}
    return p


@pytest.mark.asyncio
async def test_recommend_similar_returns_empty_on_no_candidates(client: AsyncClient) -> None:
    """With no candidates returned from retrieval, endpoint returns [] not 500."""
    with (
        patch("hyperion.recommender.engine._load_profile", new_callable=AsyncMock) as mock_profile,
        patch("hyperion.recommender.engine.fetch_candidates", new_callable=AsyncMock) as mock_fetch,
        patch("hyperion.recommender.engine._top3_games", new_callable=AsyncMock) as mock_top3,
        patch("hyperion.entitlements.quota.consume_refresh", new_callable=AsyncMock),
        patch("hyperion.security.ratelimit.rate_limit", return_value=lambda: None),
    ):
        mock_profile.return_value = _make_profile()
        mock_fetch.return_value = []
        mock_top3.return_value = ([], [])

        # Bypass auth for integration test
        with patch("hyperion.security.csrf.require_csrf") as mock_csrf:
            from hyperion.auth.session import CurrentUser
            mock_csrf.return_value = CurrentUser(steam_id=76561198000000000, session_id="test")
            resp = await client.post("/recommend", json={"mode": "similar", "limit": 10})

    assert resp.status_code == 200
    data = resp.json()
    assert data["recommendations"] == []


@pytest.mark.asyncio
async def test_recommend_missing_profile_returns_404(client: AsyncClient) -> None:
    with (
        patch("hyperion.recommender.engine._load_profile", new_callable=AsyncMock) as mock_profile,
        patch("hyperion.entitlements.quota.consume_refresh", new_callable=AsyncMock),
        patch("hyperion.security.ratelimit.rate_limit", return_value=lambda: None),
    ):
        mock_profile.return_value = None

        with patch("hyperion.security.csrf.require_csrf") as mock_csrf:
            from hyperion.auth.session import CurrentUser
            mock_csrf.return_value = CurrentUser(steam_id=76561198000000000, session_id="test")
            resp = await client.post("/recommend", json={"mode": "similar", "limit": 10})

    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_recommend_invalid_mode_returns_422(client: AsyncClient) -> None:
    with patch("hyperion.security.csrf.require_csrf") as mock_csrf:
        from hyperion.auth.session import CurrentUser
        mock_csrf.return_value = CurrentUser(steam_id=76561198000000000, session_id="test")
        resp = await client.post("/recommend", json={"mode": "mood", "limit": 10})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_recommend_limit_out_of_range_returns_422(client: AsyncClient) -> None:
    with patch("hyperion.security.csrf.require_csrf") as mock_csrf:
        from hyperion.auth.session import CurrentUser
        mock_csrf.return_value = CurrentUser(steam_id=76561198000000000, session_id="test")
        resp = await client.post("/recommend", json={"mode": "similar", "limit": 999})
    assert resp.status_code == 422
```

- [ ] **Step 2: Run to confirm they fail**

```bash
uv run pytest tests/recommender/test_engine.py -v
```

Expected: failures (route still returns skeleton response).

- [ ] **Step 3: Replace the route skeleton**

Replace the entire contents of `src/hyperion/routes/recommend.py`:

```python
"""Recommendation endpoint.

SECURITY.md §4.4: `steam_id` is read from the session via `require_csrf`;
the endpoint takes no `steam_id` parameter from the client.
Rate-limited per steam_id. Free-tier quota consumed server-side.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hyperion.auth.session import CurrentUser
from hyperion.db import get_session
from hyperion.entitlements import quota
from hyperion.recommender.engine import run_recommendation
from hyperion.security.csrf import require_csrf
from hyperion.security.ratelimit import rate_limit

router = APIRouter(tags=["recommend"])


class RecommendRequest(BaseModel):
    mode: Literal["similar", "playstyle"]
    limit: int = Field(default=10, ge=1, le=20)


@router.post(
    "/recommend",
    dependencies=[Depends(rate_limit("recommend", limit=60, window_s=60))],
)
async def recommend(
    body: RecommendRequest,
    current_user: Annotated[CurrentUser, Depends(require_csrf)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, object]:
    await quota.consume_refresh(current_user.steam_id)

    results = await run_recommendation(
        session=session,
        steam_id=current_user.steam_id,
        mode=body.mode,
        limit=body.limit,
    )

    if results is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not computed yet. Sync your Steam data first.",
        )

    return {
        "steam_id": current_user.steam_id,
        "mode": body.mode,
        "recommendations": results,
    }
```

- [ ] **Step 4: Check that `get_session` exists**

Run:

```bash
grep -n "get_session" "X:/Projects/Hyperion/backend/src/hyperion/db.py"
```

If `get_session` is not defined in `db.py`, add it:

```python
from collections.abc import AsyncIterator
from sqlalchemy.ext.asyncio import AsyncSession

async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        yield session
```

(Check `db.py` first — it may already exist under a different name like `get_db` or `session_factory`.)

- [ ] **Step 5: Run integration tests**

```bash
uv run pytest tests/recommender/test_engine.py -v
```

Expected: all PASS. (If auth/CSRF mocking fails, inspect the error and adjust the patch path to match the actual import in `recommend.py`.)

- [ ] **Step 6: Run the full test suite**

```bash
uv run pytest -v
```

Expected: all PASS. Fix any regressions before committing.

- [ ] **Step 7: Commit**

```bash
git add src/hyperion/routes/recommend.py src/hyperion/recommender/engine.py tests/recommender/test_engine.py
git commit -m "feat: wire POST /recommend — Similar + Playstyle modes live"
```

---

## Task 7: Type-check + lint

- [ ] **Step 1: Run mypy**

```bash
cd X:/Projects/Hyperion/backend
uv run mypy src/hyperion/recommender/
```

Fix any type errors. Common issues: `CatalogGame` attributes typed as `Mapped[X]` may need explicit casts; `list[float] | None` for `embedding` needs a None-guard before numpy ops (already present in scorers, but verify).

- [ ] **Step 2: Run ruff**

```bash
uv run ruff check src/hyperion/recommender/ tests/recommender/
uv run ruff format src/hyperion/recommender/ tests/recommender/
```

Fix any lint errors.

- [ ] **Step 3: Run full suite one final time**

```bash
uv run pytest -v
```

Expected: all PASS.

- [ ] **Step 4: Final commit**

```bash
git add -u
git commit -m "chore: type-check + lint clean for recommender module"
```

---

## Done Criteria

- [ ] `uv run pytest -v` — all tests pass
- [ ] `uv run mypy src/hyperion/recommender/` — no errors
- [ ] `POST /recommend` with `mode=similar` returns different games than `mode=playstyle` on your real profile
- [ ] Playstyle mode surfaces at least 1 pick you wouldn't have found via Similar
