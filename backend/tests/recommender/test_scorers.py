"""Unit tests for SimilarScorer and PlaystyleScorer."""

from __future__ import annotations

import numpy as np
import pytest

from hyperion.models.catalog_game import CatalogGame
from hyperion.profile.models import PlayerProfile
from hyperion.recommender.scorers import MoodScorer, PlaystyleScorer, SimilarScorer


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


class TestSimilarScorer:
    def _make_candidates(self) -> list[CatalogGame]:
        similar = _make_game(1, _embed(1.0))
        dissimilar = _make_game(2, _embed(-1.0))
        mid = _make_game(3, _embed(0.5))
        return [similar, dissimilar, mid]

    def test_similar_game_ranks_first(self) -> None:
        candidates = self._make_candidates()
        top3 = [_embed(1.0), _embed(0.9), _embed(0.95)]
        scorer = SimilarScorer(top3_embeddings=top3)
        results = scorer.score(candidates, taste_embedding=_embed(1.0))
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


class TestPlaystyleScorer:
    def test_long_game_ranks_higher_for_marathon_player(self) -> None:
        long_game = _make_game(1, _embed(0.5), avg_playtime=3600, hltb_main_hours=80.0)
        short_game = _make_game(2, _embed(0.5), avg_playtime=60, hltb_main_hours=2.0)
        from datetime import UTC, datetime

        profile = PlayerProfile.__new__(PlayerProfile)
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
        profile.recent_taste_embedding = []
        profile.recent_session_profile = ""

        scorer = PlaystyleScorer()
        results = scorer.score(
            [long_game, short_game], taste_embedding=_embed(0.5), profile=profile
        )
        ranked_ids = [r.game.app_id for r in results]
        assert ranked_ids.index(1) < ranked_ids.index(2)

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
        profile.recent_taste_embedding = []
        profile.recent_session_profile = ""

        scorer = PlaystyleScorer()
        results = scorer.score([game], taste_embedding=_embed(0.5), profile=profile)
        assert len(results[0].reasons) >= 1

    def test_idf_promotes_distinctive_tag_over_generic(self) -> None:
        """With IDF weights, a rare Strategy tag should beat a common Multiplayer
        tag as the named reason, even when Multiplayer has higher profile weight."""
        from datetime import UTC, datetime

        # Game carries BOTH tags at equal strength. User profile has Multiplayer
        # as a much stronger preference (like real-world genre_fingerprint data).
        game = _make_game(
            1,
            _embed(0.5),
            tags={"Multiplayer": 100, "Strategy": 100},
        )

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
        profile.genre_fingerprint = {"Multiplayer": 0.40, "Strategy": 0.15}
        profile.recent_taste_embedding = []
        profile.recent_session_profile = ""

        # IDF: Multiplayer common (low weight), Strategy rare (high weight).
        idf = {"Multiplayer": 0.35, "Strategy": 2.5}

        scorer = PlaystyleScorer()

        # Without IDF — Multiplayer wins (raw profile_weight × strength).
        no_idf = scorer.score([game], taste_embedding=_embed(0.5), profile=profile)
        assert any("Multiplayer" in r for r in no_idf[0].reasons)

        # With IDF — Strategy wins because 0.15 × 1.0 × 2.5 > 0.40 × 1.0 × 0.35.
        with_idf = scorer.score(
            [game], taste_embedding=_embed(0.5), profile=profile, tag_idf=idf
        )
        assert any("Strategy" in r for r in with_idf[0].reasons)
        assert not any("Multiplayer" in r for r in with_idf[0].reasons)

    def test_genre_mismatch_penalty_drops_off_genre_pick(self) -> None:
        """A shooter-signature game for a strategy-tagged user takes a 0.7 hit."""
        from datetime import UTC, datetime

        # "CoD-shaped" candidate: distinctive tags are FPS / Shooter / Zombies.
        # None overlap with the strategy-leaning user's fingerprint.
        shooter = _make_game(
            1,
            _embed(0.5),
            tags={"FPS": 100, "Shooter": 100, "Zombies": 80, "Multiplayer": 60},
        )
        # "Halo-Wars-shaped" candidate: distinctive tag IS in the user's fingerprint.
        strategy = _make_game(
            2,
            _embed(0.5),
            tags={"Strategy": 100, "RTS": 90, "Sci-fi": 70, "Multiplayer": 60},
        )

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
        profile.genre_fingerprint = {"Strategy": 0.30, "Multiplayer": 0.20}
        profile.recent_taste_embedding = []
        profile.recent_session_profile = ""

        # Tuned IDF: Multiplayer is generic → low weight, so it never wins the
        # distinctive-tag signature. Shooter/FPS and Strategy/RTS are distinctive.
        idf = {
            "FPS": 2.0,
            "Shooter": 2.0,
            "Zombies": 1.8,
            "Multiplayer": 0.4,
            "Strategy": 1.5,
            "RTS": 1.8,
            "Sci-fi": 1.4,
        }

        scorer = PlaystyleScorer()
        results = scorer.score(
            [shooter, strategy],
            taste_embedding=_embed(0.5),
            profile=profile,
            tag_idf=idf,
        )
        by_id = {r.game.app_id: r.raw_score for r in results}
        # Strategy pick must outscore shooter after penalty even with identical
        # session/achievement/taste fits.
        assert by_id[2] > by_id[1]
        # The shooter's absolute score should be measurably knocked down.
        # Without the penalty both games score near-identically; with 0.7
        # applied, the shooter should trail the strategy pick by a clear margin.
        assert by_id[2] - by_id[1] > 0.05

    def test_genre_alignment_noop_without_idf(self) -> None:
        """Without an IDF map the penalty is skipped — preserves legacy tests."""
        from datetime import UTC, datetime

        shooter = _make_game(1, _embed(0.5), tags={"FPS": 100})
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
        profile.genre_fingerprint = {"Strategy": 0.5}
        profile.recent_taste_embedding = []
        profile.recent_session_profile = ""

        # No tag_idf passed — penalty must not fire.
        scorer = PlaystyleScorer()
        res_no_idf = scorer.score(
            [shooter], taste_embedding=_embed(0.5), profile=profile
        )
        # With IDF and a mismatch, the same game should score strictly lower.
        res_idf = scorer.score(
            [shooter],
            taste_embedding=_embed(0.5),
            profile=profile,
            tag_idf={"FPS": 2.0, "Strategy": 1.5},
        )
        assert res_no_idf[0].raw_score > res_idf[0].raw_score

    def test_idf_unknown_tag_defaults_to_one(self) -> None:
        """Tags absent from the IDF map get weight 1.0 — no crashes, no surprises."""
        from datetime import UTC, datetime

        game = _make_game(1, _embed(0.5), tags={"SomeObscureTag": 50})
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
        profile.genre_fingerprint = {"SomeObscureTag": 0.3}
        profile.recent_taste_embedding = []
        profile.recent_session_profile = ""

        scorer = PlaystyleScorer()
        # IDF map doesn't contain the tag — should still produce a valid result.
        results = scorer.score(
            [game], taste_embedding=_embed(0.5), profile=profile, tag_idf={}
        )
        assert len(results) == 1
        assert any("SomeObscureTag" in r for r in results[0].reasons)


class TestInferredSessionFit:
    """Cover the new _inferred_session_fit path that replaces the bucket math."""

    def _make_profile(
        self, *, median: float, p90: float, binge: float, session_profile: str = "medium"
    ) -> PlayerProfile:
        from datetime import UTC, datetime

        p = PlayerProfile.__new__(PlayerProfile)
        p.steam_id = 1
        p.computed_at = datetime.now(UTC)
        p.taste_embedding = _embed(0.5)
        p.session_profile = session_profile
        p.completionist = 0.5
        p.difficulty_seeker = 0.5
        p.stickiness = 0.5
        p.avg_session_hours = 2.0
        p.recency_drift = 0.1
        p.genre_fingerprint = {}
        p.recent_taste_embedding = []
        p.recent_session_profile = ""
        p.inferred_total_sessions = 100
        p.inferred_median_session_hours = median
        p.inferred_p90_session_hours = p90
        p.binge_coefficient = binge
        p.achievement_velocity = 1.0
        p.weekday_distribution = [0.0] * 7
        p.hour_distribution = [0.0] * 24
        p.dominant_curve_shape = "steady"
        return p

    def test_short_session_player_prefers_short_games(self) -> None:
        """Median 30 min + low binge → 15-h game fits better than 60-h game."""
        from hyperion.recommender.scorers import _inferred_session_fit

        profile = self._make_profile(median=0.5, p90=1.0, binge=0.2)
        short_game = _make_game(1, _embed(0.5), hltb_main_hours=15.0)
        long_game = _make_game(2, _embed(0.5), hltb_main_hours=60.0)

        short_fit, _ = _inferred_session_fit(short_game, profile)
        long_fit, _ = _inferred_session_fit(long_game, profile)
        assert short_fit > long_fit

    def test_binge_player_still_gets_credit_for_long_games(self) -> None:
        """High binge coefficient + decent p90 → long game scores well."""
        from hyperion.recommender.scorers import _inferred_session_fit

        # Median 30min, p90 3h, binge=1.0 → marathon anchor = 90h
        profile = self._make_profile(median=0.5, p90=3.0, binge=1.0)
        short_game = _make_game(1, _embed(0.5), hltb_main_hours=15.0)
        marathon_game = _make_game(2, _embed(0.5), hltb_main_hours=80.0)

        short_fit, _ = _inferred_session_fit(short_game, profile)
        marathon_fit, _ = _inferred_session_fit(marathon_game, profile)
        # Both should be strong fits for a bingey player — neither should dominate crushingly.
        # The key property is neither is near-zero.
        assert short_fit > 0.5
        assert marathon_fit > 0.5

    def test_fallback_to_bucket_when_no_inferred_data(self) -> None:
        """Cold-start player (zero inferred stats) falls back to legacy bucket."""
        from hyperion.recommender.scorers import _inferred_session_fit

        profile = self._make_profile(median=0.0, p90=0.0, binge=0.0, session_profile="medium")
        game = _make_game(1, _embed(0.5), hltb_main_hours=10.0)

        fit, reason = _inferred_session_fit(game, profile)
        assert "medium" in reason  # bucket-name in reason text
        # medium bucket targets 10h, game is 10h → near-perfect
        assert fit > 0.95

    def test_reason_names_the_matched_anchor(self) -> None:
        """Short-session user sees a minute-level reason; marathon-fit user sees
        an hour-level one."""
        from hyperion.recommender.scorers import _inferred_session_fit

        profile = self._make_profile(median=0.5, p90=3.0, binge=1.0)
        marathon_game = _make_game(1, _embed(0.5), hltb_main_hours=80.0)
        _, reason = _inferred_session_fit(marathon_game, profile)
        assert "binge" in reason.lower() or "session" in reason.lower()


class TestTimingAffinity:
    """Cover the hour-of-day / weekday affinity nudge."""

    def _make_profile(
        self, *, weekday_dist: list[float], hour_dist: list[float]
    ) -> PlayerProfile:
        from datetime import UTC, datetime

        p = PlayerProfile.__new__(PlayerProfile)
        p.steam_id = 1
        p.computed_at = datetime.now(UTC)
        p.taste_embedding = _embed(0.5)
        p.session_profile = "medium"
        p.completionist = 0.5
        p.difficulty_seeker = 0.5
        p.stickiness = 0.5
        p.avg_session_hours = 2.0
        p.recency_drift = 0.1
        p.genre_fingerprint = {}
        p.recent_taste_embedding = []
        p.recent_session_profile = ""
        p.inferred_total_sessions = 0
        p.inferred_median_session_hours = 0.0
        p.inferred_p90_session_hours = 0.0
        p.binge_coefficient = 0.0
        p.achievement_velocity = 0.0
        p.weekday_distribution = weekday_dist
        p.hour_distribution = hour_dist
        p.dominant_curve_shape = "unknown"
        return p

    def test_peak_time_returns_one(self) -> None:
        from datetime import UTC, datetime

        from hyperion.recommender.scorers import _timing_affinity

        wd = [0.0] * 7
        wd[6] = 1.0  # all play on Sunday
        hd = [0.0] * 24
        hd[22] = 1.0  # all play at 22:00
        profile = self._make_profile(weekday_dist=wd, hour_dist=hd)
        # Sunday 22:00 UTC
        peak_time = datetime(2024, 1, 7, 22, 0, tzinfo=UTC)
        assert _timing_affinity(profile, peak_time) == pytest.approx(1.0)

    def test_off_time_hits_floor(self) -> None:
        from datetime import UTC, datetime

        from hyperion.recommender.scorers import _timing_affinity

        wd = [0.0] * 7
        wd[6] = 1.0
        hd = [0.0] * 24
        hd[22] = 1.0
        profile = self._make_profile(weekday_dist=wd, hour_dist=hd)
        # Monday 06:00 — everything zero, should floor at 0.4
        off_time = datetime(2024, 1, 1, 6, 0, tzinfo=UTC)
        assert _timing_affinity(profile, off_time) == pytest.approx(0.4)

    def test_none_now_returns_one(self) -> None:
        from hyperion.recommender.scorers import _timing_affinity

        profile = self._make_profile(weekday_dist=[], hour_dist=[])
        assert _timing_affinity(profile, None) == 1.0

    def test_empty_distributions_return_one(self) -> None:
        from datetime import UTC, datetime

        from hyperion.recommender.scorers import _timing_affinity

        profile = self._make_profile(weekday_dist=[0.0] * 7, hour_dist=[0.0] * 24)
        now = datetime(2024, 1, 7, 22, 0, tzinfo=UTC)
        assert _timing_affinity(profile, now) == 1.0


class TestDroppedCurvePenalty:
    def test_dropped_player_gets_penalty_on_long_games(self) -> None:
        from datetime import UTC, datetime

        from hyperion.recommender.scorers import (
            _DROPPED_CURVE_FACTOR,
            _dropped_curve_penalty,
        )

        p = PlayerProfile.__new__(PlayerProfile)
        p.steam_id = 1
        p.computed_at = datetime.now(UTC)
        p.dominant_curve_shape = "dropped"

        long_game = _make_game(1, _embed(0.5), hltb_main_hours=80.0)
        short_game = _make_game(2, _embed(0.5), hltb_main_hours=10.0)

        assert _dropped_curve_penalty(long_game, p) == _DROPPED_CURVE_FACTOR
        assert _dropped_curve_penalty(short_game, p) == 1.0

    def test_non_dropped_player_never_penalised(self) -> None:
        from datetime import UTC, datetime

        from hyperion.recommender.scorers import _dropped_curve_penalty

        for curve in ("steady", "rushed", "back-loaded", "unknown"):
            p = PlayerProfile.__new__(PlayerProfile)
            p.steam_id = 1
            p.computed_at = datetime.now(UTC)
            p.dominant_curve_shape = curve
            long_game = _make_game(1, _embed(0.5), hltb_main_hours=80.0)
            assert _dropped_curve_penalty(long_game, p) == 1.0


def _mood_profile(
    *,
    recent_embedding: list[float] | None,
    recent_session: str = "",
    lifetime_embedding: list[float] | None = None,
    lifetime_session: str = "medium",
) -> PlayerProfile:
    from datetime import UTC, datetime

    p = PlayerProfile.__new__(PlayerProfile)
    p.steam_id = 1
    p.computed_at = datetime.now(UTC)
    p.taste_embedding = lifetime_embedding if lifetime_embedding is not None else _embed(0.5)
    p.session_profile = lifetime_session
    p.completionist = 0.5
    p.difficulty_seeker = 0.5
    p.stickiness = 0.5
    p.avg_session_hours = 2.0
    p.recency_drift = 0.1
    p.genre_fingerprint = {}
    p.recent_taste_embedding = recent_embedding if recent_embedding is not None else []
    p.recent_session_profile = recent_session
    p.inferred_total_sessions = 0
    p.inferred_median_session_hours = 0.0
    p.inferred_p90_session_hours = 0.0
    p.binge_coefficient = 0.0
    p.achievement_velocity = 0.0
    p.weekday_distribution = [0.0] * 7
    p.hour_distribution = [0.0] * 24
    p.dominant_curve_shape = "unknown"
    return p


class TestMoodScorer:
    def test_recent_anchor_wins_over_lifetime_when_present(self) -> None:
        """When the recent embedding is set, scoring ranks against it, not taste."""
        # Lifetime taste points one way, recent context the other.
        lifetime = _embed(-1.0)
        recent = _embed(1.0)
        matches_recent = _make_game(1, _embed(1.0))
        matches_lifetime = _make_game(2, _embed(-1.0))

        profile = _mood_profile(
            recent_embedding=recent,
            recent_session="medium",
            lifetime_embedding=lifetime,
        )
        results = MoodScorer().score([matches_recent, matches_lifetime], profile=profile)
        assert results[0].game.app_id == 1

    def test_falls_back_to_lifetime_when_no_recent_activity(self) -> None:
        """Empty recent_taste_embedding → scorer uses lifetime taste_embedding."""
        matches_lifetime = _make_game(1, _embed(1.0))
        mismatch = _make_game(2, _embed(-1.0))

        profile = _mood_profile(
            recent_embedding=[],  # no recent activity
            lifetime_embedding=_embed(1.0),
        )
        results = MoodScorer().score([matches_lifetime, mismatch], profile=profile)
        assert results[0].game.app_id == 1

    def test_returns_empty_when_no_taste_signal_at_all(self) -> None:
        """No recent AND no lifetime taste → nothing to anchor on, return []."""
        profile = _mood_profile(recent_embedding=[], lifetime_embedding=[])
        results = MoodScorer().score([_make_game(1, _embed(0.5))], profile=profile)
        assert results == []

    def test_reason_cites_recent_vs_lifetime(self) -> None:
        """Primary reason names whether the pick matches recent vs. lifetime taste."""
        recent_profile = _mood_profile(recent_embedding=_embed(0.5), recent_session="medium")
        lifetime_profile = _mood_profile(recent_embedding=[], lifetime_embedding=_embed(0.5))
        game = _make_game(1, _embed(0.5))

        recent_reasons = MoodScorer().score([game], profile=recent_profile)[0].reasons
        lifetime_reasons = MoodScorer().score([game], profile=lifetime_profile)[0].reasons

        assert any("lately" in r.lower() for r in recent_reasons)
        assert any("overall taste" in r.lower() for r in lifetime_reasons)

    def test_session_length_boosts_matching_games(self) -> None:
        """Games whose length matches the recent session profile rank higher."""
        # Both match the recent embedding equally; only session length differs.
        short_game = _make_game(1, _embed(1.0), hltb_main_hours=2.0, avg_playtime=120)
        long_game = _make_game(2, _embed(1.0), hltb_main_hours=60.0, avg_playtime=3600)

        profile = _mood_profile(
            recent_embedding=_embed(1.0),
            recent_session="short",
        )
        results = MoodScorer().score([short_game, long_game], profile=profile)
        ranked = [r.game.app_id for r in results]
        assert ranked.index(1) < ranked.index(2)
